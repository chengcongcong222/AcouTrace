import copy
import gzip
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from run_study import CFG, EXE, ROOT, DST, collect, preflight, digest


@unittest.skipUnless(EXE.exists(),'build the native runner first')
class DirectedStudy(unittest.TestCase):
    def test_bad_composition_is_not_an_implicit_base_run(self):
        p,descs=preflight()
        with tempfile.TemporaryDirectory() as td:
            f=Path(td)/'bad.json'
            for key,value in [('binding',[0,1]),('seed',42),('awgn_psd_db',0),('fc_hz',6000),('fs_hz',160),
                              ('valid_until_ns',1000),('source','public_sea_trial')]:
                f.write_text(json.dumps({**p,key:value}))
                with self.assertRaises(ValueError):
                    preflight(f)
            f.write_text(json.dumps({**p,'assets':{**p['assets'],'estimate':'0'*64}}))
            with self.assertRaises(ValueError):
                preflight(f)
            arr=Path(td)/'input.arr'
            arr.write_bytes(gzip.decompress((ROOT/p['geometry_asset']).read_bytes()))
            for patch,desc in [({},'-'),({'guard_ns':500000000},descs['estimate'])]:
                f.write_text(json.dumps({**p,**patch}))
                r=subprocess.run([EXE,f,arr,'mixed','estimate',desc],capture_output=True)
                self.assertNotEqual(r.returncode,0)
                self.assertFalse(r.stdout)

    def test_replay_existing_archive(self):
        p,_=preflight()
        import csv
        with (DST/'summary.csv').open() as f:
            summary=list(csv.DictReader(f))
        self.assertEqual(len(summary),6)
        for case in summary:
            path=DST/(case['scenario']+'-'+case['variant']+'.json')
            self.assertEqual(digest(path),case['sha256'])
            data=json.loads(path.read_text())
            rows=collect(data,p)
            self.assertEqual(len(rows),int(case['attempts']))
            corrupted=copy.deepcopy(data)
            corrupted['receivers'][0]['arrival_ns']+=1
            with self.assertRaises(AssertionError):
                collect(corrupted,p)
            for solution in data['fusion']:
                self.assertGreaterEqual(len({n for n,_ in solution['observations']}),5)
                self.assertEqual(solution['output_ns'],data['commit_ns'])
                self.assertEqual(solution['observations'],[[r['sender'],1] for r in rows if r['disposition']==3])


class IndependentAudit(unittest.TestCase):
    def test_wrong_position_and_source_are_detected(self):
        from audit_reuse import fusion
        p=json.loads(CFG.read_text())
        data=json.loads((DST/'mixed-estimate.json').read_text())
        solution=data['fusion'][0]
        self.assertLess(fusion(p,data,solution)['solver_distance_m'],1e-9)
        with self.assertRaises(ValueError):
            fusion(p,data,{**solution,'x_m':solution['x_m']+.001})
        with self.assertRaises(ValueError):
            fusion(p,data,{**solution,'observations':[[1,1]]*5})
