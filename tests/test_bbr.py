import importlib.util
from pathlib import Path
import os
import tempfile
import unittest
from unittest.mock import patch
P=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("bbr",P/"lib/bbr.py")
b=importlib.util.module_from_spec(spec);spec.loader.exec_module(b)
class Fake:
 def __init__(self):
  self.val=["cubic","fq_codel"];self.alg=["cubic","bbr"];self.mods={"tcp_bbr","sch_fq"};self.calls=[];self.fail=None;self.load_ok=True
 def read(self):return self.val.copy()
 def available(self):return self.alg
 def write(self,k,v):
  self.calls.append((k,v))
  if self.fail==(k,v):raise OSError("fake failure")
  self.val[b.KEYS.index(k)]=v
 def load(self):
  self.calls.append("load")
  if self.load_ok:self.alg.append("bbr")
 def loaded(self):return self.mods
 def qdiscs(self):return "fq_codel current NIC"
class Tests(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.root=Path(self.t.name)
  for d in ("var/lib","etc/sysctl.d","etc/modules-load.d","usr/lib/sysctl.d","usr/lib/modules-load.d","run/sysctl.d"):(self.root/d).mkdir(parents=True)
  self.h=Fake();self.m=b.Manager(self.root,self.h,os.getuid(),lambda p,o:None)
 def tearDown(self):self.t.cleanup()
 def test_runtime_and_rollback(self):
  self.assertEqual(self.m.apply(),"applied");self.assertEqual(self.h.val,b.TARGET)
  self.assertEqual(self.h.calls,[(b.KEYS[1],"fq"),(b.KEYS[0],"bbr")])
  self.assertFalse((self.root/b.CONF).exists())
  self.assertTrue(self.m.rollback());self.assertEqual(self.h.val,["cubic","fq_codel"]);self.assertFalse(self.m.journal.exists())
 def test_already_enabled_no_writes(self):
  self.h.val=b.TARGET.copy();self.assertEqual(self.m.apply(),"already")
  self.assertEqual(self.h.calls,[]);self.assertFalse(self.m.journal.exists())
 def test_permanent_files_and_rollback(self):
  self.assertEqual(self.m.apply(True),"applied")
  self.assertIn("net.core.default_qdisc = fq",(self.root/b.CONF).read_text())
  self.assertIn("tcp_bbr",(self.root/b.MODULES).read_text())
  self.assertEqual((self.root/b.CONF).stat().st_mode&0o777,0o644)
  self.assertTrue(self.m.rollback());self.assertFalse((self.root/b.CONF).exists());self.assertFalse((self.root/b.MODULES).exists())
 def test_promote_keeps_original(self):
  self.m.apply();self.m.apply(True);self.assertEqual(self.m.read_journal()["old"],["cubic","fq_codel"])
  self.assertTrue(self.m.rollback());self.assertEqual(self.h.val,["cubic","fq_codel"])
 def test_conflict_no_writes(self):
  p=self.root/"etc/sysctl.d/60-custom.conf";p.write_text("net.core.default_qdisc = cake\n")
  with self.assertRaises(b.Refusal):self.m.apply(True)
  self.assertEqual(self.h.calls,[]);self.assertEqual(p.read_text(),"net.core.default_qdisc = cake\n")
 def test_matching_config_no_duplicate(self):
  p=self.root/"etc/sysctl.d/60-custom.conf";p.write_text("net.core.default_qdisc = fq\nnet.ipv4.tcp_congestion_control = bbr\n")
  self.h.mods=set();self.m.apply(True);self.assertFalse((self.root/b.CONF).exists());self.assertFalse((self.root/b.MODULES).exists())
  self.m.rollback();self.assertTrue(p.exists())
 def test_transient_matching_not_counted_as_boot_setting(self):
  (self.root/"run/sysctl.d/a.conf").write_text("net.core.default_qdisc = fq\n")
  self.m.apply(True);self.assertIn("net.core.default_qdisc = fq",(self.root/b.CONF).read_text())
 def test_glob_conflict(self):
  (self.root/"etc/sysctl.d/a.conf").write_text("net.core.* = fq\n")
  with self.assertRaises(b.Refusal):self.m.apply(True)
  self.assertEqual(self.h.calls,[])
 def test_existing_module_config_not_duplicated(self):
  p=self.root/"etc/modules-load.d/a.conf";p.write_text("tcp_bbr\nsch_fq\n")
  self.m.apply(True);self.assertFalse((self.root/b.MODULES).exists())
 def test_module_load_explicit(self):
  self.h.alg=["cubic"];self.m.apply();self.assertEqual(self.h.calls[0],"load")
 def test_unavailable_module_never_changes_runtime(self):
  self.h.alg=["cubic"];self.h.load_ok=False
  with self.assertRaises(b.Refusal):self.m.apply()
  self.assertEqual(self.h.calls,["load"]);self.assertEqual(self.h.val,["cubic","fq_codel"])
 def test_partial_runtime_failure_restored(self):
  self.h.fail=(b.KEYS[0],"bbr")
  with self.assertRaises(OSError):self.m.apply()
  self.assertEqual(self.h.val,["cubic","fq_codel"]);self.assertFalse(self.m.journal.exists())
 def test_persistent_file_collision_no_writes(self):
  p=self.root/b.CONF;p.symlink_to("/missing")
  with self.assertRaises(OSError):self.m.apply(True)
  self.assertEqual(self.h.calls,[]);self.assertTrue(p.is_symlink())
 def test_changed_file_blocks_rollback(self):
  self.m.apply(True);p=self.root/b.CONF;p.write_text("custom")
  with self.assertRaises(b.Refusal):self.m.rollback()
  self.assertEqual(p.read_text(),"custom");self.assertEqual(self.h.val,b.TARGET)
 def test_external_runtime_change_blocks_rollback(self):
  self.m.apply();self.h.val[0]="reno"
  with self.assertRaises(b.Refusal):self.m.rollback()
  self.assertEqual(self.h.val[0],"reno")
 def test_pending_can_recover(self):
  self.m.apply(True);j=self.m.read_journal();j["phase"]="pending";self.m.save(j)
  (self.root/b.CONF).unlink();self.assertTrue(self.m.rollback());self.assertFalse((self.root/b.MODULES).exists())
 def test_repeat_permanent_no_duplicate(self):
  self.m.apply(True);calls=self.h.calls.copy()
  self.assertEqual(self.m.apply(True),"already");self.assertEqual(self.h.calls,calls)
 def test_legacy_snapshot_blocks(self):
  p=self.root/"var/lib/boos-toolkit/runtime-bbr.previous";p.parent.mkdir();p.write_text("cubic fq_codel")
  with self.assertRaises(b.Refusal):self.m.apply()
  self.assertEqual(self.h.calls,[]);self.assertTrue(p.exists())
 def test_noninteractive_block(self):
  with patch.object(b.sys,"argv",["bbr.py"]),patch.object(b.os,"geteuid",return_value=0),patch.object(b.sys.stdin,"isatty",return_value=False),patch.object(b,"Manager") as m:
   self.assertEqual(b.menu(),2);m.assert_not_called()
if __name__=="__main__":unittest.main()
