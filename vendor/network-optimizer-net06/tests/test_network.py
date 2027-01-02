import importlib.util, pathlib, tempfile, unittest, hashlib, socket, threading, subprocess, sys
from unittest.mock import patch
P=pathlib.Path(__file__).resolve().parents[1]/"boos-network.py"
sys.path.insert(0,str(P.parent))
spec=importlib.util.spec_from_file_location("net",P); n=importlib.util.module_from_spec(spec);spec.loader.exec_module(n)

class Net(unittest.TestCase):
    def test_four_profiles(self):
        for a,c in [(56040,"CMCC"),(9929,"CUCC"),(4809,"CTCC"),(146788,"CBN")]:
            self.assertEqual(n.classify([a])["profile"],c)
    def test_ambiguous(self):
        for a in [[9808,146788],[9808,42],[],[42]]:
            self.assertEqual(n.classify(a)["profile"],"UNKNOWN")
    def test_prefix(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)/"table";p.write_text("192.0.2.0/24 9808\n192.0.2.128/25 146788\n2001:db8::/32 4837\n")
            self.assertEqual(n.from_prefix("192.0.2.130",p)["profile"],"CBN")
            self.assertEqual(n.from_prefix("2001:db8::1",p)["profile"],"CUCC")
            self.assertEqual(n.from_prefix("203.0.113.1",p)["profile"],"UNKNOWN")
    def test_prefix_equal(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)/"table";p.write_text("192.0.2.0/24 9808\n192.0.2.0/24 146788\n")
            self.assertEqual(n.from_prefix("192.0.2.1",p)["profile"],"UNKNOWN")
    def test_plan(self):
        s=dict.fromkeys(n.KEYS);s.update({n.KEYS[0]:"reno cubic bbr",n.KEYS[1]:"cubic",n.KEYS[2]:"fq_codel",n.KEYS[3]:"0"})
        p=n.plan({"sysctl":s,"default_route_devices":{"4":["eth0"],"6":[]},"qdiscs":["qdisc fq_codel 0: dev eth0 root refcnt 2"]},"CMCC");self.assertEqual(len(p["candidate"]),3)
        self.assertFalse(p["apply_supported"])
        b=n.snapshot(p);self.assertEqual(n.rollback_preview(b,b["candidate"])["restore"],b["before"])
        self.assertEqual(n.rollback_preview(b,s)["restore"],{})
    def test_no_bbr(self):
        s=dict.fromkeys(n.KEYS);s.update({n.KEYS[0]:"reno cubic",n.KEYS[1]:"cubic"})
        self.assertEqual(n.plan({"sysctl":s},"CBN")["candidate"],{})
    def test_unsafe_snapshot(self):
        with self.assertRaises(ValueError):n.validate_snapshot({"version":n.VERSION,"before":{"net.ipv4.ip_forward":"0"},"candidate":{"net.ipv4.ip_forward":"1"}})
    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)/"snapshot";n.write_new(p,{"x":1})
            self.assertEqual(p.stat().st_mode&0o777,0o600)
            with self.assertRaises(FileExistsError):n.write_new(p,{})
    def test_recommendation(self):
        def row(f,ms,s=5):return {"family":f,"median_ms":ms,"attempts":5,"success":s}
        self.assertEqual(n.recommendation([row(4,20),row(6,70)])["preferred"],4)
        self.assertEqual(n.recommendation([row(4,70),row(6,20)])["preferred"],6)
        self.assertIsNone(n.recommendation([row(4,20),row(6,22)])["preferred"])
        self.assertIsNone(n.recommendation([row(4,20,4)])["preferred"])
    def test_missing_dns(self):
        with patch.object(n,"addresses",side_effect=socket.gaierror()):
            self.assertEqual(n.probe("invalid",80,6,3)["attempts"],0)
    def test_loopback_v4(self):
        self.loopback(4)
    def test_loopback_v6(self):
        self.loopback(6)
    def loopback(self,f):
        af=socket.AF_INET if f==4 else socket.AF_INET6
        host="127.0.0.1" if f==4 else "::1"
        try:s=socket.socket(af);s.bind((host,0))
        except OSError:self.skipTest("loopback unavailable")
        with s:
            s.listen(5);s.settimeout(4)
            def accept():
                for _ in range(3):
                    try:
                        conn,_=s.accept();conn.close()
                    except OSError: return
            t=threading.Thread(target=accept);t.start()
            r=n.probe(host,s.getsockname()[1],f,3);t.join()
            self.assertEqual(r["success"],3)
    def test_speed_parser_and_flags(self):
        with patch.object(n,"addresses",return_value=[("::1",5201,0,0)]),patch.object(n,"run",return_value={"ok":True,"stdout":'{"end":{"sum_received":{"bits_per_second":9000000}}}'}) as run:
            r=n.speed("localhost",5201,6,True);self.assertEqual(r["receiver_mbps"],9)
            self.assertIn("-6",run.call_args.args[0]);self.assertIn("-R",run.call_args.args[0])
            self.assertIn("10M",run.call_args.args[0])
    def test_speed_missing_dependency(self):
        with patch.object(n,"addresses",return_value=[("127.0.0.1",5201)]),patch.object(n,"run",return_value={"ok":False,"stdout":"","error":"FileNotFoundError"}):
            self.assertEqual(n.speed("localhost",5201,4)["state"],"unavailable / failed")
    def test_update(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d);v=p/"VERSION";v.write_text("1.0.0-dev.7\n");(p/"SHA256SUMS").write_text(hashlib.sha256(v.read_bytes()).hexdigest()+"  VERSION\n")
            self.assertTrue(n.update_preview(d)["newer"]);self.assertFalse(n.update_preview(d)["installed"])
            v.write_text("1.0.0-dev.8")
            with self.assertRaises(ValueError): n.update_preview(d)
    def test_manifest_unsafe(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d);(p/"SHA256SUMS").write_text("0"*64+"  ../VERSION\n")
            with self.assertRaises(ValueError):n.update_preview(d)
    def test_no_authorization(self):
        r=subprocess.run([sys.executable,str(P),"probe","localhost","--port","80"],capture_output=True)
        self.assertEqual(r.returncode,2)
    def test_runtime_inventory(self):
        x=n.inventory();self.assertEqual(set(x["default_route_counts"]),{"4","6"})
if __name__=="__main__":unittest.main(verbosity=2)
