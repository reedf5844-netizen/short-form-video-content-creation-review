"""Integration tests using synthetic local video. Run with python3 -m unittest discover -s tests."""
import copy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'scripts' if HERE.name=='tests' else HERE))
import audit
import gate


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'ffmpeg and ffprobe required')
class AuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.root=Path(cls.tmp.name)
        video=cls.root/'test.mp4'
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i',
                        'testsrc2=size=320x240:rate=24:duration=6',
                        '-f','lavfi','-i','sine=frequency=440:duration=6',
                        '-shortest',str(video)],check=True)
        cls.folder=cls.root/'evidence'
        cls.m=audit.scan(video,cls.folder)
        audit.sample(cls.folder,[0.1,0.3,1.0,3.0,5.0])
        cls.policy=audit.read(audit.DEFAULT_POLICY)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def ledger(self,stage='opening'):
        d=gate.new('test-v1',stage,'general')
        d.update(source=self.m['source'],source_sha256=self.m['sha256'],
                 duration=self.m['duration'],constraints='Synthetic test fixture',
                 policy_sha256=audit.policy_hash(self.policy),
                 detector_review={f['id']:dict(decision='false_positive',reason='Fixture',reviewer='test')
                                  for f in self.m['flags']})
        for k,r in d['checks'].items():
            r.update(status='PASS',at='0.1 s',fact='Synthetic fixture',
                     reason='Test assertion',reviewer='test',time_s=0.1,
                     evidence_ids=['sample-00001'])
            if k in audit.TEMPORAL:r['evidence_ids']=['sample-00001','sample-00002']
            if k in ('H01','H02','H03'):r['window']=[0,0.4]
            if k=='M04':r['factors']={x:'Fixture' for x in r['factors']}
            if k=='A02':r.update(joint=1,total=2)
        if stage=='film':
            d.update(events=[dict(span=[0,6],beat=3,evidence='Fixture',payoff='Fixture',
                                  next='Fixture',strength='Fixture',change='Fixture',
                                  motion='Fixture',sound='Fixture',
                                  evidence_ids=['sample-00001','sample-00004'])],
                     transitions=[],no_transition_reason='Continuous fixture')
        return d

    def test_pass(self):
        result,code=audit.audit(self.ledger(),self.folder,self.policy)
        self.assertEqual((result['status'],code),('PASS',0))

    def test_film(self):
        self.assertEqual(audit.audit(self.ledger('film'),self.folder,self.policy)[1],0)

    def test_missing_evidence(self):
        d=self.ledger();d['checks']['S01']['evidence_ids']=[]
        with self.assertRaisesRegex(ValueError,'evidence'):audit.audit(d,self.folder,self.policy)

    def test_wrong_time(self):
        d=self.ledger();d['checks']['S01']['time_s']=3
        with self.assertRaisesRegex(ValueError,'time_s'):audit.audit(d,self.folder,self.policy)

    def test_no_overlap(self):
        d=self.ledger();d['checks']['H02']['window']=[0.45,0.8]
        self.assertEqual(audit.audit(d,self.folder,self.policy)[1],2)

    def test_failed_gate(self):
        d=self.ledger();d['checks']['S01']['status']='FAIL'
        self.assertEqual(audit.audit(d,self.folder,self.policy)[1],2)

    def test_pending(self):
        d=self.ledger();d['checks']['S01']['status']='PENDING'
        self.assertEqual(audit.audit(d,self.folder,self.policy)[1],4)

    def test_policy_binding(self):
        p=dict(self.policy,require_audio=True)
        with self.assertRaisesRegex(ValueError,'Policy changed'):audit.audit(self.ledger(),self.folder,p)

    def test_aspect_limit(self):
        p=dict(self.policy,aspect_ratio=[16,9]);d=self.ledger()
        d['policy_sha256']=audit.policy_hash(p)
        with self.assertRaisesRegex(ValueError,'Aspect ratio'):audit.audit(d,self.folder,p)

    def test_source_mismatch(self):
        d=self.ledger();d['source_sha256']='wrong'
        with self.assertRaisesRegex(ValueError,'hash mismatch'):audit.audit(d,self.folder,self.policy)

    def test_transition_bracket(self):
        d=self.ledger('film')
        d['transitions']=[dict(t=1,before='a',carrier='b',after='c',sound='d',
                               evidence_ids=['sample-00001','sample-00002','sample-00003'])]
        with self.assertRaisesRegex(ValueError,'bracket'):audit.audit(d,self.folder,self.policy)

    def test_detector_issue(self):
        d=self.ledger()
        # Exercise a detector candidate with a real black/frozen interval.
        video=self.root/'black.mp4'
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i',
                        'color=black:size=320x240:rate=24:duration=1',
                        '-f','lavfi','-i','testsrc2=size=320x240:rate=24:duration=5',
                        '-filter_complex','[0:v][1:v]concat=n=2:v=1:a=0',
                        str(video)],check=True)
        folder=self.root/'black-evidence'
        m=audit.scan(video,folder)
        audit.sample(folder,[0.1,0.3])
        self.assertTrue(m['flags'])
        d=self.ledger();d['source_sha256']=m['sha256']
        d['detector_review']={f['id']:dict(decision='intentional',reason='Fixture',reviewer='test')
                              for f in m['flags']}
        d['detector_review'][m['flags'][0]['id']]['decision']='issue'
        self.assertEqual(audit.audit(d,folder,self.policy)[1],2)


if __name__=='__main__':unittest.main()
