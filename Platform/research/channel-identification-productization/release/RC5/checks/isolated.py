"""Exercise approved UI automation with only test destinations and paths redirected."""
import os,sys,runpy,json,urllib.request
from pathlib import Path
from urllib.parse import urlparse
import subprocess
root=Path(os.environ['F'])
tests=root/os.environ['R']/'tests'
scratch=Path(os.environ['L5'])
front='http://127.0.0.1:18676'
back='http://127.0.0.1:18675'
shots=Path(os.environ['SHOTS'])
info=json.load(urllib.request.urlopen(back+'/system/info'))
assert info['build']['source_revision']==os.environ['RC'] and info['release_id']=='ACOUTRACE-RC5-978D802'
assert Path(os.environ['G6_HOME']) == Path(os.environ['BX'])/'data'
path=Path(os.environ['BX'])/'state/pids/backend.pid'
assert ('PLATFORM_AUTHORING_WORKSPACE='+os.environ['G6_HOME']+'/workspace\0') in Path('/proc',path.read_text().strip(),'environ').read_text()
assert (Path(os.environ['G6_HOME'])/'.channel-rc').is_file()
(shots/'system.json').write_text(json.dumps(info,ensure_ascii=False,indent=2)+'\n')
sys.path.insert(0,str(tests))
import lab
lab.C.api.base_url=back
assert lab.C.api.base_url.port==18675
for test in sys.argv[1:]:
 print('RUN',test,flush=True)
 if test in ('resources','assembly','reopen'):
  script=(tests/(test+'.cjs')).read_text().replace('127.0.0.1:18673','127.0.0.1:18676')
  script=script.replace('__dirname',json.dumps(str(tests)))
  script=script.replace('fetch(host + "/system/info")','fetch("http://127.0.0.1:18675/system/info")').replace('"channel-rc-isolated"', '"ACOUTRACE-RC5-978D802"')
  obj='page' if test=='reopen' else 'p'
  route=r"""
  await PAGE.context().route('**/*', async route => {
    const u = new URL(route.request().url());
    if (u.origin === 'http://127.0.0.1:18676') return route.continue();
    if (u.origin !== 'http://127.0.0.1:8012') return route.abort();
    u.port = '18675';
    const response=await route.fetch({url:u.href, maxRedirects:0,timeout:60000});
    return route.fulfill({response});
  });
  """.replace('PAGE',obj)
  mark=obj+'.setDefaultTimeout('
  assert script.count(mark)==1
  script=script.replace(mark,route+'\n  '+mark)
  if test=="reopen":script=script.replace("assert.deepEqual(results.errors, []);","await page.context().unrouteAll({behavior:'wait'}); assert.deepEqual(results.errors, []);")
  target=scratch/(test+'.cjs')
  target.write_text(script)
  subprocess.run(['node',target],check=True)
 elif test=='archive':
  runpy.run_path(str(root/os.environ['T']/'checks/archive.py'),run_name='__main__')
 elif test in ('ui_setup','history','check_archive'):
  sys.argv=['check_archive.py','--capture'] if test=='check_archive' else [test+'.py']
  runpy.run_path(str(tests/(test+'.py')),run_name='__main__')
 else: raise ValueError(test)
