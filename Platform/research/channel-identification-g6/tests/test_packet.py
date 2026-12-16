import gzip
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import audit
from common import ROOT,OUT,P,static_replay
from plot_base import read
from green import probe,vhash


class Packet(unittest.TestCase):
    def test_independent_reconstruction(self):
        estimates=np.frombuffer(gzip.decompress((OUT/'green/estimates.c128le.gz').read_bytes()),dtype='<c16')
        self.assertEqual(estimates.size,18*3600)
        signal=probe(P['holdout_samples'],-P['holdout_hz'])
        rows=read('green/metrics.csv')
        self.assertEqual(len(rows),18)
        for h,r in zip(estimates.reshape(18,3600),rows):
            self.assertEqual(vhash(static_replay(signal,h)),r['prediction_sha256'])

    def test_offline_accounting(self):
        # Verify source, decisions and every published table without touching saved outputs.
        src=OUT/'matrix'
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)
            (d/'raw').symlink_to(src/'raw',target_is_directory=True)
            with patch.object(audit,'D',d):
                audit.main()
            for file in list(d.glob('*.csv'))+[d/'verified.json']:
                self.assertEqual(file.read_bytes(),(src/file.name).read_bytes())

    def test_browser_and_restart(self):
        d=OUT/'platform'
        meta=json.loads((d/'identity.json').read_text())
        original=audit.unpack(d/(meta['browser']+'.json.gz'))
        repeated=audit.unpack(d/(meta['replay']+'.json.gz'))
        self.assertEqual(original[1],repeated[1])
        self.assertEqual(original[2]['rx_decisions'],repeated[2]['rx_decisions'])
        self.assertEqual([r['trace'] for r in original[0]['events']],[r['trace'] for r in repeated[0]['events']])
        self.assertEqual(len(json.loads((d/'negative.json').read_text())),22)
        log=json.loads((OUT/'matrix/browser.json').read_text())
        self.assertEqual(log['errors'],[])
        by_id={r['run_id']:r for r in read('matrix/summary.csv')}
        for r in log['log']:
            stats=by_id[r['run']]
            text=r['text']
            if r['tab']=='波形通信':
                self.assertIn(f"{stats['errors']} bit\n已比较比特\n{stats['compared']} bit",text)
                self.assertIn(f"{stats['crc_pass']} 通过 / {int(stats['attempts'])-int(stats['crc_pass'])} 失败",text)
            else:
                event=next(s for s in read('matrix/fusion.csv') if s['run_id']==r['run'])
                self.assertIn(f"融合结果 {stats['fusions']}",text)
                self.assertIn(f"有效方位维数\n{event['points']} 条",text)
                self.assertIn(f"融合窗口时长\n{float(event['window_s']):g} s",text)
            with Image.open(OUT/'matrix'/r['image']) as im:
                self.assertEqual(im.size,(1760,1100))

    def test_print(self):
        for name in ('green-replay','window-sync','matrix','accumulation'):
            svg=ROOT/'figures'/(name+'.svg')
            self.assertTrue(svg.exists())
            with Image.open(svg.with_suffix('.png')) as image:
                self.assertIn(image.width,(5952,5953))
                self.assertTrue(all(abs(v-900)<.01 for v in image.info['dpi']))
