import unittest, tempfile, json, copy
from pathlib import Path
from audit_godot_live import audit, sha, PROTOCOL, HASHES, KINDS

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.run=Path(self.tmp.name)
        self.rows=[]
        for k in KINDS:
            for layout in (0,2):
                names=['pre_bag','pre_shop','post_shop','inspect_bag']
                frames=[dict(frame=n,png_sha256='a'*64,bytes=100,capture_us=t,encode_end_us=t+10) for n,t in zip(names,[100,200,400,500])]
                self.rows.append(dict(session_id=f'{len(self.rows):032x}',kind=k,layout=layout,context=20,actual=True,dispatch_count=1,action=2,start_us=0,dispatch_us=300,end_us=1000,http_us=800,engine_ns=500000,frames=frames,bag_queries=1,shop_queries=0,prebag_reads=1,observation_cost=.06,requests=5))
    def save(self):
        (self.run/'sessions.jsonl').write_text(''.join(json.dumps(z)+'\n' for z in self.rows),encoding='utf-8')
        (self.run/'report.json').write_text(json.dumps(dict(protocol=PROTOCOL,**HASHES,sessions=8,sessions_sha256=sha(self.run/'sessions.jsonl'))),encoding='utf-8')
        (self.run/'COMPLETE').write_text(PROTOCOL+'\n',encoding='utf-8')
    def test_valid(self):
        self.save();self.assertEqual(audit(self.run)['frames'],32)
    def test_hash(self):
        self.save();(self.run/'sessions.jsonl').write_text('tamper');self.assertRaises(ValueError,audit,self.run)
    def test_dispatch(self):
        self.rows[0]['dispatch_count']=2;self.save();self.assertRaises(ValueError,audit,self.run)
    def test_query(self):
        self.rows[0]['bag_queries']=0;self.save();self.assertRaises(ValueError,audit,self.run)
    def test_order(self):
        self.rows[0]['frames'][0]['frame']='pre_shop';self.save();self.assertRaises(ValueError,audit,self.run)
    def test_chronology(self):
        self.rows[0]['dispatch_us']=150;self.save();self.assertRaises(ValueError,audit,self.run)
    def test_repeat(self):
        self.rows[1]['session_id']=self.rows[0]['session_id'];self.save();self.assertRaises(ValueError,audit,self.run)
    def test_timing(self):
        self.rows[0]['http_us']=99999;self.save();self.assertRaises(ValueError,audit,self.run)
    def test_cost(self):
        self.rows[0]['observation_cost']=.03;self.save();self.assertRaises(ValueError,audit,self.run)

if __name__=='__main__':unittest.main(verbosity=2)
