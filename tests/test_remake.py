import importlib.util
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / 'skills/reel-remaker/scripts/remake.py'
spec = importlib.util.spec_from_file_location('remake', SCRIPT)
r = importlib.util.module_from_spec(spec); spec.loader.exec_module(r)

class Helpers(unittest.TestCase):
    def test_url(self):
        self.assertEqual(r.canonical_url('https://www.instagram.com/reel/Ab_9-xy/?igsh=tracking'), 'https://www.instagram.com/reel/Ab_9-xy/')
        for url in ('https://evil.example/reel/x/', 'https://www.instagram.com.evil.example/reel/x/', 'http://instagram.com/reel/x/', 'https://instagram.com/someone/'):
            with self.subTest(url=url), self.assertRaises(ValueError): r.canonical_url(url)

    def test_quote_validation(self):
        self.assertEqual(r.quote_amount({'cost': {'credits_exact': .125, 'credits': 1}}), .125)
        for q in ({}, {'credits':True}, {'credits':-1}, {'credits':'10'}, {'credits':float('nan')}):
            with self.subTest(q=q), self.assertRaises(ValueError): r.quote_amount(q)

    def test_request_validation(self):
        for flags in (['--prompt','x','--count','2'], ['--prompt','x','--wait','true'], ['--prompt','--help'], ['--prompt'], ['--model','x']):
            with self.subTest(flags=flags), self.assertRaises(ValueError): r.validate_request({'model':'wan3_0','flags':flags})

    def test_profile_must_be_dedicated(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'profile'; p.mkdir(); (p/'existing').touch()
            with self.assertRaises(ValueError): r.init_profile(p)
            self.assertTrue(Path(r.init_profile(Path(d)/'new')['profile'],'.reel-remaker-profile').is_file())

    def test_submit_quote_budget_resume(self):
        with tempfile.TemporaryDirectory() as d:
            job=Path(d); req=job/'request.json'
            r.write_json(req, {'model':'wan3_0','flags':['--prompt','x','--duration','5']})
            calls=[]
            def fake(op, model, flags):
                calls.append((op,model,flags)); return {'credits':3} if op=='cost' else {'id':'job-1'}
            with patch.object(r,'hf_call',side_effect=fake):
                self.assertEqual(r.submit(job,req,'image1',5,True)['status'],'quoted')
                self.assertFalse((job/'generation-state.json').exists())
                self.assertEqual(r.submit(job,req,'image1',5)['result']['id'],'job-1')
                self.assertEqual(r.submit(job,req,'image1',5)['result']['id'],'job-1')
                with self.assertRaisesRegex(RuntimeError,'exceeds'): r.submit(job,req,'video1',5)
            self.assertEqual([x[0] for x in calls],['cost','cost','create','cost'])
            self.assertEqual(calls[1][1:],calls[2][1:])

    def test_uncertain_submission_blocks_new_spend(self):
        with tempfile.TemporaryDirectory() as d:
            job=Path(d); req=job/'request.json'
            r.write_json(req, {'model':'wan3_0','flags':['--prompt','x']})
            with patch.object(r,'hf_call',side_effect=[{'credits':1},TimeoutError('unknown')]) as mock:
                with self.assertRaises(TimeoutError): r.submit(job,req,'image1',10)
                self.assertEqual(r.submit(job,req,'image1',10)['status'],'submitting')
                with self.assertRaisesRegex(RuntimeError,'unknown'): r.submit(job,req,'image2',10)
                self.assertEqual(mock.call_count,2)

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'ffmpeg unavailable')
    def test_local_video(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); video=root/'test.mp4'
            subprocess.run(['ffmpeg','-y','-v','error','-f','lavfi','-i','color=c=blue:s=180x320:r=15','-t','2','-c:v','mpeg4',str(video)],check=True)
            job=root/'job'; self.assertEqual(r.acquire(str(video),job)['method'],'local')
            self.assertEqual(r.acquire(str(video),job)['method'],'cached')
            info=r.analyze(job/'source.mp4',job/'analysis')
            self.assertEqual(info['duration'],2); self.assertFalse(info['audio'])
            self.assertTrue(Path(info['opening']).is_file()); self.assertTrue(Path(info['hook']).is_file())
            self.assertEqual(r.read_json(job/'analysis/transcript.json')['status'],'no_audio')

if __name__=='__main__': unittest.main()
