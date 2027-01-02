import pathlib
import sys
import tempfile
import unittest
from unittest.mock import patch

P=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(P/"modules/anti-cc"))
import monitor as m

def sample(t,c=0,d=0,cpu=(100,50),memory=(512,50),missing=()):
    return {"t":t,"counters":{"SyncookiesSent":c,"ListenDrops":d},"cpu":cpu,"memory":memory,"missing":list(missing)}

class Tests(unittest.TestCase):
    def test_parse_pairs(self):
        s="TcpExt: SyncookiesSent ListenDrops\nTcpExt: 12 4\n"
        self.assertEqual(m.parse_pairs(s,"TcpExt:",m.FIELDS),{"SyncookiesSent":12,"ListenDrops":4})
    def test_missing_malformed(self):
        self.assertEqual(m.parse_pairs("TcpExt: SyncookiesSent\nTcpExt: x\n","TcpExt:",m.FIELDS),{})
    def test_cpu(self):
        self.assertEqual(m.parse_cpu("cpu  1 2 3 4 5 6 7 8 99 99"),(36,9))
    def test_mem(self):
        self.assertEqual(m.parse_mem("MemTotal: 1024000 kB\nMemAvailable: 512000 kB"),(500,50))
    def test_three_consecutive(self):
        r=m.Review()
        for i in range(3):
            a=sample(i*10,i*100,i*20,(100+i*100,50+i*50))
            b=sample((i+1)*10,(i+1)*100,(i+1)*20,(200+i*100,100+i*50))
            x=r.evaluate(a,b)
            self.assertEqual(x["status"],"REVIEW" if i==2 else "OBSERVE")
            self.assertEqual(x["effective_level"],"UNCHANGED")
    def test_missing_not_normal(self):
        a=sample(0,0,0); b=sample(10,100,20,(200,100)); b["counters"].pop("ListenDrops")
        self.assertEqual(m.Review().evaluate(a,b)["status"],"INSUFFICIENT_DATA")
    def test_reset(self):
        self.assertEqual(m.Review().evaluate(sample(0,100,10),sample(10,1,1,(200,100)))["status"],"INSUFFICIENT_DATA")
    def test_resource_pressure_resets_streak(self):
        r=m.Review(); r.streak=2
        x=r.evaluate(sample(0),sample(10,100,20,(200,100),(100,9)))
        self.assertEqual(x["status"],"RESOURCE_PRESSURE"); self.assertEqual(r.streak,0)
    def test_cpu_pressure(self):
        x=m.Review().evaluate(sample(0),sample(10,100,20,(200,55)))
        self.assertEqual(x["status"],"RESOURCE_PRESSURE")
    def test_normal_resets_streak(self):
        r=m.Review(); r.streak=2
        self.assertEqual(r.evaluate(sample(0),sample(10,0,0,(200,100)))["status"],"NORMAL_SAMPLE")
        self.assertEqual(r.streak,0)
    def test_zero_elapsed(self):
        self.assertEqual(m.Review().evaluate(sample(0),sample(0,100,20,(200,100)))["status"],"INSUFFICIENT_DATA")
    def test_snapshot_fixture_missing(self):
        with tempfile.TemporaryDirectory() as d:
            x=m.snapshot(pathlib.Path(d),lambda:0)
            self.assertEqual(x["counters"],{}); self.assertIn("cpu",x["missing"])
    def test_log_permissions_and_rotation(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)/"logs"
            with patch.object(m,"CAP",50),m.Log(p) as log:
                for i in range(6): log.append({"x":"01234567890123456789"})
            self.assertEqual((p/"events.jsonl").stat().st_mode&0o777,0o600)
            self.assertLessEqual((p/"events.jsonl").stat().st_size,50)
            self.assertLessEqual((p/"events.1.jsonl").stat().st_size,50)
    def test_symlink_log_refused(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)/"logs"; p.mkdir(mode=0o700)
            (p/"events.jsonl").symlink_to("/etc/passwd")
            with m.Log(p) as log:
                with self.assertRaises(OSError):log.append({"a":1})
    def test_concurrent_lock(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)/"logs"
            with m.Log(p):
                with self.assertRaises(BlockingIOError):
                    with m.Log(p):pass
    def test_hardlink_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)/"logs"; p.mkdir(mode=0o700)
            f=p/"other"; f.write_text("x"); f.chmod(0o600)
            (p/"events.jsonl").hardlink_to(f)
            with m.Log(p) as log:
                with self.assertRaises(ValueError):log.append({"a":1})
            self.assertEqual(f.read_text(),"x")

if __name__=="__main__": unittest.main()
