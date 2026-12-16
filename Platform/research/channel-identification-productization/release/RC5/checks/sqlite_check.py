from pathlib import Path
import json,hashlib,os,sqlite3,sys,tarfile
def sha(b):return hashlib.sha256(b).hexdigest()
root=Path(os.environ['RETAINED_DATA'])
file=root/'workspace/run-history.sqlite3'
out=Path(os.environ['E'])
label=sys.argv[1]
mode=label=='online'
reference=json.loads((out/'before-history.json').read_bytes())['rows']
if mode:
 source=Path((Path(os.environ['P'])/'dest').read_text().strip())
 with tarfile.open(source/'stable.tar.gz','r|gz') as archive:
  payload=next(archive.extractfile(m).read() for m in archive if m.name==str(file).lstrip('/'))
 assert sha(payload)==(out/'original-db.sha256').read_text().strip()
 db=sqlite3.connect(':memory:')
 db.deserialize(payload)
else:
 assert all(not Path(str(file)+suffix).exists() for suffix in ['-wal','-journal'])
 payload=file.read_bytes()
 db=sqlite3.connect(f'file:{file}?mode=ro&immutable=1',uri=True)
with db:
 assert db.execute("pragma integrity_check").fetchall()==[('ok',)]
 schema=db.execute("select type,name,tbl_name,sql from sqlite_master order by type,name").fetchall()
 tables=[t[1]for t in schema if t[0]=='table']
 assert set(tables)=={'runs','counters','deleted_groups'},tables
 detail={}
 for table in tables:
  h=hashlib.sha256()
  cnt=0
  for row in db.execute(f'SELECT * FROM {table} ORDER BY 1'):
   if table=='runs':
    rid,body,digest=row
    assert sha(body.encode())==digest==reference[rid]['archive'],rid
   h.update(json.dumps(row,ensure_ascii=False,separators=(',',':')).encode()+b'\n')
   cnt+=1
  detail[table]={'rows':cnt,'all_columns_sha256':h.hexdigest()}
 assert detail['runs']['rows']==len(reference)
 rec=dict(integrity='ok',schema_sha256=sha(json.dumps(schema).encode()),user_version=db.execute('pragma user_version').fetchone()[0],tables=detail)
 if not mode:
  assert rec==json.loads((out/'db-online.json').read_bytes())['logical'],rec
 report=dict(physical_sha256=sha(payload),bytes=len(payload),logical=rec)
 print(label,'database integrity ok',report['physical_sha256'],{k:r['rows']for k,r in detail.items()})
 (out/('db-'+label+'.json')).write_text(json.dumps(report,indent=2)+'\n')
