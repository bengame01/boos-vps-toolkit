import contextlib,io,importlib.util,json,pathlib,subprocess,sys,tempfile,unittest
from unittest.mock import patch
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import net05
spec=importlib.util.spec_from_file_location("base05",ROOT/"boos-network.py")
base=importlib.util.module_from_spec(spec);spec.loader.exec_module(base)
class NET05(unittest.TestCase):
    def inv(self,current,available):return {"sysctl":{net05.CC:current,net05.KEY:available}}
    def test_bbr_present_not_registered(self):
        result=net05.bbr_status(self.inv("cubic","reno cubic"),lambda *a,**k:{"ok":True,"stdout":"/lib/modules/6.8/kernel/net/ipv4/tcp_bbr.ko.zst"})
        self.assertEqual(result["status"],"module-present-not-registered")
        self.assertFalse(result["module_load_attempted"])
    def test_bbr_registered(self):
        r=net05.bbr_status(self.inv("cubic","reno cubic bbr"),lambda *a,**k:self.fail("unexpected command"))
        self.assertEqual(r["status"],"registered-not-selected")
    def test_bbr_active(self):
        r=net05.bbr_status(self.inv("bbr","reno bbr"),lambda *a,**k:self.fail("unexpected command"))
        self.assertEqual(r["status"],"active")
    def test_unknown_module(self):
        r=net05.bbr_status(self.inv("cubic","reno cubic"),lambda *a,**k:{"ok":False})
        self.assertEqual(r["status"],"unknown-or-unavailable")
    def test_invalid_modinfo(self):
        self.assertEqual(net05.bbr_status(self.inv("cubic","reno cubic"),lambda *a,**k:{"ok":True,"stdout":"foo"})["status"],"unknown-or-unavailable")
    def test_lab_plan(self):
        p=net05.lab_plan("bbr",None);self.assertEqual(p["candidate"],"bbr");self.assertEqual(p["host_writes"],0)
    def test_buffer_candidate(self):
        self.assertEqual(net05.desired("tcp-wmem","4096 16384 1048576"),"4096 16384 1048576")
        with self.assertRaises(ValueError):net05.desired("tcp-wmem","4096 16384 67108864")
    def test_mtu_candidate(self):
        self.assertEqual(net05.desired("link-mtu","1400"),"1400")
        for v in ["1501","1279","1400; reboot"]:
            with self.assertRaises(ValueError):net05.desired("link-mtu",v)
    def test_require_authorized(self):
        with self.assertRaises(ValueError):net05.run_lab("bbr",None,False)
    def test_root_refused(self):
        with patch.object(net05.os,"geteuid",return_value=0),patch.object(net05.subprocess,"run") as r:
            with self.assertRaises(ValueError):net05.run_lab("bbr",None,True)
            r.assert_not_called()
    def test_same_netns_blocked(self):
        with patch.object(net05,"namespace_id",return_value="net:[42]"),patch.object(net05,"cmd") as c:
            r=net05.child("net:[42]","bbr",None)
            self.assertEqual(r["status"],"BLOCKED");c.assert_not_called()
    def test_nonpristine_blocked(self):
        with patch.object(net05,"namespace_id",return_value="net:[43]"),patch.object(net05,"mapped_nonroot",return_value=True),patch.object(net05,"cmd",return_value='[{"ifname":"lo"},{"ifname":"eth0"}]'),patch.object(net05,"syswrite") as w:
            r=net05.child("net:[42]","bbr",None)
            self.assertEqual(r["status"],"BLOCKED");w.assert_not_called()
    def test_unregistered_no_write(self):
        with patch.object(net05,"guard"),patch.object(net05,"sysread",return_value="reno cubic"),patch.object(net05,"syswrite") as w:
            r=net05.child("net:[42]","bbr",None);self.assertEqual(r["status"],"BLOCKED");w.assert_not_called()
    def test_transaction_normal(self):
        state=["cubic"];writes=[]
        def write(v): writes.append(v);state[0]=v
        r=net05.transact(lambda:state[0],write,"bbr")
        self.assertEqual(r["status"],"PASS");self.assertEqual(writes,["bbr","cubic"]);self.assertTrue(r["restored"])
    def test_transaction_failed_write_after_change(self):
        state=["cubic"]
        def write(v):
            state[0]=v
            if v=="bbr":raise OSError("post-write error")
        r=net05.transact(lambda:state[0],write,"bbr")
        self.assertEqual(r["status"],"FAIL");self.assertTrue(r["restored"])
    def test_transaction_conflict(self):
        state=["cubic"]
        def write(v):state[0]="third-party"
        r=net05.transact(lambda:state[0],write,"bbr")
        self.assertEqual(r["status"],"FAIL");self.assertFalse(r["restored"]);self.assertEqual(r["write_attempts"],1)
    def test_transaction_rollback_failure(self):
        state=["cubic"]
        def write(v):
            if v=="cubic":raise OSError("restore error")
            state[0]=v
        r=net05.transact(lambda:state[0],write,"bbr")
        self.assertEqual(r["status"],"FAIL");self.assertFalse(r["restored"])
    def test_transaction_no_contrast(self):
        r=net05.transact(lambda:"bbr",lambda v:self.fail("write"),"bbr")
        self.assertEqual(r["status"],"SKIP_NO_CONTRAST")
    def test_no_host_fallback(self):
        with patch.object(net05.os,"geteuid",return_value=1000),patch.object(net05.shutil,"which",return_value="/usr/bin/tool"),patch.object(net05,"namespace_id",return_value="net:[42]"),patch.object(net05.subprocess,"run",side_effect=OSError("denied")) as r:
            result=net05.run_lab("bbr",None,True)
            self.assertEqual(result["status"],"BLOCKED");self.assertEqual(r.call_count,1)
    def test_bad_pin_refuses(self):
        with tempfile.TemporaryDirectory() as d:
            (pathlib.Path(d)/"SHA256SUMS").write_text("x")
            with self.assertRaises(ValueError):net05.pinned_update(d,"0"*64,base)
    def test_old_snapshot(self):
        self.assertEqual(base.validate_snapshot({"version":"1.0.0-dev.4","before":{},"candidate":{}})["version"],"1.0.0-dev.4")
if __name__=="__main__":unittest.main()
