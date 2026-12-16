"""Download the one CC BY 4.0 Green file, no mirrors. One resumable sparse output."""
import concurrent.futures
import http.client
import time
import urllib.request
import urllib.error
from inventory import RAW, GREEN, SIZE, MD5, digest

STEP=16*1024*1024
name=RAW/'green.mat'
tmp=RAW/'green.mat.part'
progress=RAW/'green.parts'


def part(start):
    end=min(start+STEP,SIZE)-1
    data=bytearray()
    for attempt in range(5):
        position=start+len(data)
        request=urllib.request.Request(GREEN,headers={'Range':f'bytes={position}-{end}'})
        try:
            with urllib.request.urlopen(request,timeout=120) as response:
                if response.status!=206 or response.headers.get('Content-Range')!=f'bytes {position}-{end}/{SIZE}':
                    raise ValueError('Range not supported by official host')
                while len(data)<end-start+1:
                    chunk=response.read(min(1024*1024,end-start+1-len(data)))
                    if not chunk:
                        raise ConnectionError('Short block')
                    data.extend(chunk)
            break
        except (OSError,http.client.HTTPException) as err:
            if isinstance(err,urllib.error.HTTPError) and err.code not in (429,500,502,503,504):
                raise
            if attempt==4:
                raise
            wait=5*(2**attempt)
            if isinstance(err,urllib.error.HTTPError) and err.code==429:
                wait=max(60,wait,int(err.headers.get('Retry-After','60')))
            print('retry',start+len(data),type(err).__name__,wait,flush=True)
            time.sleep(wait)
    if len(data)!=end-start+1:
        raise ValueError('Incomplete range')
    with tmp.open('r+b') as out:
        out.seek(start)
        out.write(data)
    return start


def fetch():
    RAW.mkdir(exist_ok=True)
    if name.exists():
        if name.stat().st_size!=SIZE or digest(name,'md5')!=MD5:
            raise ValueError('Unexpected existing copy')
        return
    if progress.exists() and not tmp.exists():
        raise ValueError('Missing partial file')
    done={int(i) for i in progress.read_text().split()} if progress.exists() else set()
    tmp.touch(exist_ok=True)
    starts=[s for s in range(0,SIZE,STEP) if s not in done]
    # Verify range semantics once before starting a bounded set of parallel reads.
    if starts:
        first=part(starts.pop(0))
        with progress.open('a') as log:
            print(first,file=log,flush=True)
            with concurrent.futures.ThreadPoolExecutor(3) as pool:
                pending={pool.submit(part,s) for s in starts}
                error=None
                try:
                    for job in concurrent.futures.as_completed(pending):
                        if job.cancelled():
                            continue
                        try:
                            start=job.result()
                        except Exception as err:
                            error=err
                            for other in pending:
                                other.cancel()
                            continue
                        print(start,file=log,flush=True)
                        print('verified range',start,flush=True)
                    if error:
                        raise error
                finally:
                    for job in pending:
                        job.cancel()
    if tmp.stat().st_size!=SIZE or digest(tmp,'md5')!=MD5:
        raise ValueError('Green failed official MD5 or size')
    tmp.rename(name)
    progress.unlink(missing_ok=True)
    print('Green verified',SIZE,MD5,digest(name))


if __name__=='__main__':
    fetch()
