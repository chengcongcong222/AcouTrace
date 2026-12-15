import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from publish import ROOT, publish


@unittest.skipUnless((ROOT/'.local/build/check_fir').exists(),'bash scripts/build.sh first')
class Assets(unittest.TestCase):
    def test_never_replace_existing_version(self):
        with tempfile.TemporaryDirectory() as d:
            row=publish('estimate',Path(d))
            self.assertEqual(row,publish('estimate',Path(d)))
            path=Path(d)/row['asset']/'1'
            for file,field,value in [('external.json','center_frequency_hz',6000),
                ('external.json','cir_origin_delay_ns',0),
                ('provenance.json','reference_plane','end_to_end'),
                ('provenance.json','gain_mode','normalized'),
                ('provenance.json','validity_ns',[0,1])]:
                p=path/file
                original=p.read_bytes()
                p.write_text(json.dumps({**json.loads(original),field:value}))
                with self.assertRaises(ValueError):
                    publish('estimate',Path(d))
                self.assertEqual(json.loads(p.read_bytes())[field],value)
                p.write_bytes(original)
            (path/'taps.c128le').write_bytes(b'x')
            with self.assertRaises(ValueError):
                publish('estimate',Path(d))
