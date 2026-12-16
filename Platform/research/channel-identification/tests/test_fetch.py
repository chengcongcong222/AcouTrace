"""Offline HTTP fixtures exercise resume and rejection without retrieving any dataset."""
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import fetch_green as fetch


def response(data, start, stop, size):
    stream = io.BytesIO(data)
    stream.status = 206
    stream.headers = {'Content-Range': f'bytes {start}-{stop}/{size}'}
    return stream


class Download(unittest.TestCase):
    def test_short_read_resumes_only_the_missing_suffix(self):
        with tempfile.TemporaryDirectory() as td, patch.object(fetch.time, 'sleep'):
            output = Path(td)/'test.part'
            output.write_bytes(b'abc')
            replies = [response(b'de',3,6,7), response(b'fg',5,6,7)]
            with patch.multiple(fetch, SIZE=7, STEP=4, tmp=output), \
                 patch.object(fetch.urllib.request, 'urlopen', side_effect=replies) as connection:
                fetch.part(3)
                self.assertEqual([c.args[0].headers['Range'] for c in connection.call_args_list],
                                 ['bytes=3-6','bytes=5-6'])
                self.assertEqual(output.read_bytes(), b'abcdefg')

    def test_wrong_range_does_not_touch_cache(self):
        with tempfile.TemporaryDirectory() as td:
            output = Path(td)/'test.part'
            with patch.multiple(fetch, SIZE=7, STEP=4, tmp=output), \
                 patch.object(fetch.urllib.request,'urlopen',return_value=response(b'abc',0,2,7)):
                with self.assertRaises(ValueError):
                    fetch.part(3)
                self.assertFalse(output.exists())
