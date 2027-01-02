import contextlib,io,importlib.util,pathlib,sys,unittest
from unittest.mock import patch
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import net06
spec=importlib.util.spec_from_file_location("base06",ROOT/"boos-network.py")
base=importlib.util.module_from_spec(spec);spec.loader.exec_module(base)
class Net06(unittest.TestCase):
    def inv(self,q,devs=None):
        s=dict.fromkeys(base.KEYS);s.update({base.KEYS[0]:"reno cubic",base.KEYS[1]:"cubic",base.KEYS[2]:"fq_codel",base.KEYS[3]:"0"})
        return {"sysctl":s,"default_route_devices":devs or {"4":["ens5"],"6":[]},"qdiscs":q}
    def test_mq_protect(self):
        inv=self.inv(["qdisc mq 0: dev ens5 root","qdisc fq_codel 0: dev ens5 parent :1","qdisc fq_codel 0: dev ens5 parent :2"])
        t=net06.topology(inv)
        self.assertFalse(t["safe_simple_default_paths"])
        self.assertEqual(t["interfaces"][0]["roots"],["mq"])
        self.assertNotIn(base.KEYS[2],base.plan(inv,"CMCC")["candidate"])
    def test_noqueue_protect(self):
        self.assertFalse(net06.topology(self.inv(["qdisc noqueue 0: dev ens5 root"]))["safe_simple_default_paths"])
    def test_missing_qdisc_protect(self):
        self.assertNotIn(base.KEYS[2],base.plan(self.inv(None),"CTCC")["candidate"])
    def test_missing_route_family_protect(self):
        self.assertFalse(net06.topology(self.inv(["qdisc fq_codel 0: dev ens5 root"],{"4":["ens5"],"6":None}))["safe_simple_default_paths"])
    def test_two_devices_protect(self):
        self.assertFalse(net06.topology(self.inv(["qdisc fq_codel 0: dev ens5 root"],{"4":["ens5"],"6":["eth0"]}))["safe_simple_default_paths"])
    def test_ipv4_simple(self):
        inv=self.inv(["qdisc fq_codel 0: dev ens5 root","qdisc noqueue 0: dev docker0 root"])
        self.assertTrue(net06.topology(inv)["safe_simple_default_paths"])
        self.assertEqual(base.plan(inv,"CUCC")["candidate"][base.KEYS[2]],"fq")
    def test_ipv6_simple(self):
        self.assertTrue(net06.topology(self.inv(["qdisc fq_codel 0: dev ens5 root"],{"4":[],"6":["ens5"]}))["safe_simple_default_paths"])
    def test_already_fq(self):
        inv=self.inv(["qdisc fq 8001: dev ens5 root"])
        self.assertTrue(net06.already(inv)["fq_actual_default_interface"])
        self.assertNotIn(base.KEYS[2],base.plan(inv,"CBN")["candidate"])
    def test_skip_optimized(self):
        inv=self.inv(["qdisc fq 8001: dev ens5 root"])
        inv["sysctl"].update({base.KEYS[0]:"reno cubic bbr",base.KEYS[1]:"bbr",base.KEYS[2]:"fq",base.KEYS[3]:"1"})
        self.assertEqual(base.plan(inv,"CMCC")["candidate"],{})
    def test_route_parse(self):
        self.assertEqual(net06.route_devices({"ok":True,"stdout":"default via 192.0.2.1 dev ens5 proto dhcp"}),["ens5"])
        self.assertEqual(net06.route_devices({"ok":True,"stdout":""}),[])
        self.assertIsNone(net06.route_devices({"ok":False}))
        self.assertIsNone(net06.route_devices({"ok":True,"stdout":"default nexthop via 192.0.2.1 dev ens5"}))
    def test_complex_root(self):
        self.assertFalse(net06.topology(self.inv(["qdisc htb 1: dev ens5 root","qdisc fq 2: dev ens5 parent 1:1"]))["safe_simple_default_paths"])
    def test_modules(self):
        def run(a,**k):return {"ok":True,"stdout":"/lib/modules/6.8/kernel/"+a[-1]+".ko.zst"}
        r=net06.module_status(run,lambda n:n=="veth")
        self.assertEqual(r["modules"]["tcp_bbr"],"module-file-present")
        self.assertEqual(r["modules"]["veth"],"observed-in-sysfs")
        self.assertFalse(r["load_attempted"])
    def test_module_unknown(self):
        r=net06.module_status(lambda *a,**k:{"ok":False},lambda n:False)
        self.assertTrue(all(x=="unknown-or-unavailable" for x in r["modules"].values()))
    def test_summary_control_escape(self):
        self.assertNotIn("\x1b",net06.safe_text("\x1b[31m"))
    def test_old_snapshot(self):
        self.assertEqual(base.validate_snapshot({"version":"1.0.0-dev.5","before":{},"candidate":{}})["version"],"1.0.0-dev.5")
    def test_baseline_match_drift_identity(self):
        import copy
        initial={"kind":"observed","dut":"AWS-HK","iface":"ens5","kernel":"6.8","boot":"a"*64,"state":{"sysctl":{"x":"0"},"mtu":1500,"qdisc":[]}}
        fresh=copy.deepcopy(initial)
        with patch.object(net06.net03,"check_capture",side_effect=lambda x:x),patch.object(net06.net03,"capture",return_value=fresh):
            self.assertEqual(net06.baseline_check(initial,base)["status"],"MATCH")
            fresh["state"]["mtu"]=1400
            self.assertEqual(net06.baseline_check(initial,base)["changed"],["mtu"])
            fresh["boot"]="b"*64
            self.assertEqual(net06.baseline_check(initial,base)["status"],"IDENTITY_MISMATCH")
if __name__=="__main__":unittest.main()
