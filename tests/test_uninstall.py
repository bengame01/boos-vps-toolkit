import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

P=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("removal",P/"lib/uninstall.py")
u=importlib.util.module_from_spec(spec);spec.loader.exec_module(u)
i=u.installer
class Tests(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.root=Path(self.t.name)
  for d in ("opt","usr/local/bin","usr/local/sbin","etc/profile.d","etc/boos-ddns-manager","etc/bens-socat-dual","var/lib","root/.ssh"):
   (self.root/d).mkdir(parents=True)
  stage=self.root/"stage";stage.mkdir();(stage/".git").mkdir();(stage/"boos").write_text("toolkit")
  i.publish(stage,self.root,lambda p:None)
  self.base=self.root/"opt/boos-vps-toolkit"
  self.orig=self.root/"usr/local/bin/boos"
  self.orig.write_bytes((P/"lib/socat-launcher.reference").read_bytes());self.orig.chmod(0o755)
  self.assertEqual(i.repair_entry(self.root,lambda p:None,os.getuid()),"created")
  self.shim=self.root/"usr/local/sbin/boos"
  self.launcher=self.root/"usr/local/bin/boos-toolkit"
  self.profile=self.root/"etc/profile.d/boos-toolkit.sh"
  self.state=self.root/"var/lib/boos-toolkit-ssh-root"
  self.state.mkdir(mode=0o700)
  self.files=[self.orig,self.root/"etc/boos-ddns-manager/config.json",self.root/"etc/bens-socat-dual/relay-ids.v1",self.root/"root/.ssh/authorized_keys"]
  for p in self.files[1:]:p.write_text("sentinel")
  self.baseline={p:p.read_bytes() for p in self.files}
 def tearDown(self):self.t.cleanup()
 def remove(self,verify=lambda p:None):return u.uninstall(self.root,lambda p:None,os.getuid(),verify)
 def journal(self,phase):
  p=self.state/"transaction.json";p.write_text(json.dumps({"phase":phase}));p.chmod(0o600);return p
 def test_removes_only_toolkit_and_keeps_private_backup(self):
  j=self.journal("confirmed");old=j.read_bytes()
  backup,kept=self.remove()
  self.assertFalse(self.base.exists());self.assertFalse(self.launcher.exists());self.assertFalse(self.profile.exists());self.assertFalse(self.shim.exists())
  self.assertEqual(kept,[]);self.assertEqual(backup.stat().st_mode&0o777,0o700)
  self.assertEqual((backup/"checkout/boos").read_text(),"toolkit")
  self.assertEqual(len(json.loads((backup/"entrypoints.json").read_text())),3)
  self.assertEqual({p:p.read_bytes() for p in self.files},self.baseline)
  self.assertEqual(j.read_bytes(),old)
 def test_pending_ssh_blocks(self):
  self.journal("pending")
  with self.assertRaises(ValueError):self.remove()
  self.assertTrue(self.base.exists());self.assertTrue(self.launcher.exists())
 def test_unknown_ssh_phase_blocks(self):
  self.journal("unknown")
  with self.assertRaises(ValueError):self.remove()
  self.assertTrue(self.base.exists())
 def test_modified_profile_blocks(self):
  self.profile.write_text("custom")
  with self.assertRaises(ValueError):self.remove()
  self.assertEqual(self.profile.read_text(),"custom");self.assertTrue(self.base.exists())
 def test_unknown_sbin_preserved(self):
  self.shim.write_text("custom")
  backup,kept=self.remove()
  self.assertEqual(self.shim.read_text(),"custom");self.assertIn(str(self.shim),kept)
 def test_dangling_sbin_symlink_preserved(self):
  self.shim.unlink();self.shim.symlink_to("/missing")
  backup,kept=self.remove()
  self.assertTrue(self.shim.is_symlink());self.assertIn(str(self.shim),kept)
 def test_corrupt_checkout_blocks(self):
  def reject(p):raise ValueError("bad checksum")
  with self.assertRaises(ValueError):self.remove(reject)
  self.assertTrue(self.base.exists());self.assertTrue(self.launcher.exists())
 def test_locked_update_blocks(self):
  cache=self.base/".git/boos-toolkit-cache";cache.mkdir()
  with u.locked(cache/"lock",os.getuid()):
   with self.assertRaises(BlockingIOError):self.remove()
  self.assertTrue(self.base.exists())
 def test_error_restores_checkout_and_removed_entries(self):
  actual=Path.unlink
  def fail(p,*args,**kwargs):
   if p==self.profile:raise OSError("fixture failure")
   return actual(p,*args,**kwargs)
  with patch.object(Path,"unlink",fail):
   with self.assertRaises(OSError):self.remove()
  self.assertTrue(self.base.exists());self.assertTrue(self.launcher.exists());self.assertTrue(self.profile.exists())
 def test_decline_never_uninstalls(self):
  with patch.object(u.sys,"argv",["uninstall.py"]),patch.object(u.os,"geteuid",return_value=0),patch.object(u.sys.stdin,"isatty",return_value=True),patch.object(u.sys.stdout,"isatty",return_value=True),patch("builtins.input",return_value="0"),patch.object(u,"uninstall") as remove:
   self.assertEqual(u.main(),4);remove.assert_not_called()
 def test_noninteractive_never_uninstalls(self):
  with patch.object(u.sys,"argv",["uninstall.py"]),patch.object(u.os,"geteuid",return_value=0),patch.object(u.sys.stdin,"isatty",return_value=False),patch.object(u,"uninstall") as remove:
   self.assertEqual(u.main(),2);remove.assert_not_called()
 def test_previous_migration_backup_preserved(self):
  old=self.root/"opt/boos-vps-toolkit.pre-stable";old.mkdir();(old/"sentinel").write_text("old")
  self.remove();self.assertEqual((old/"sentinel").read_text(),"old")
if __name__=="__main__":unittest.main()
