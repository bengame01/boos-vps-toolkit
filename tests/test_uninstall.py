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
 def remove(self,verify=lambda p:None,verify_legacy=i.verify_legacy):return u.uninstall(self.root,lambda p:None,os.getuid(),verify,verify_legacy)
 def journal(self,phase):
  p=self.state/"transaction.json";p.write_text(json.dumps({"phase":phase}));p.chmod(0o600);return p
 def test_removes_only_toolkit_without_backup(self):
  j=self.journal("confirmed");old=j.read_bytes()
  kept,skipped=self.remove()
  self.assertFalse(self.base.exists());self.assertFalse(self.launcher.exists());self.assertFalse(self.profile.exists());self.assertFalse(self.shim.exists())
  self.assertEqual(kept,[]);self.assertEqual(skipped,[])
  self.assertEqual(list((self.root/"opt").iterdir()),[])
  self.assertEqual({p:p.read_bytes() for p in self.files},self.baseline)
  self.assertEqual(j.read_bytes(),old)
 def test_pending_bbr_blocks(self):
  state=self.root/"var/lib/boos-toolkit-bbr";state.mkdir(mode=0o700)
  j=state/"transaction.json";j.write_text('{"phase":"pending"}');j.chmod(0o600)
  with self.assertRaises(ValueError):self.remove()
  self.assertTrue(self.base.exists());self.assertTrue(j.exists())
 def test_applied_bbr_preserved(self):
  state=self.root/"var/lib/boos-toolkit-bbr";state.mkdir(mode=0o700)
  j=state/"transaction.json";j.write_text('{"phase":"applied"}');j.chmod(0o600)
  self.remove();self.assertEqual(json.loads(j.read_text())["phase"],"applied")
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
  kept,skipped=self.remove()
  self.assertEqual(self.shim.read_text(),"custom");self.assertIn(str(self.shim),kept)
 def test_dangling_sbin_symlink_preserved(self):
  self.shim.unlink();self.shim.symlink_to("/missing")
  kept,skipped=self.remove()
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
 def test_unknown_previous_migration_backup_preserved(self):
  old=self.root/"opt/boos-vps-toolkit.pre-stable";old.mkdir();(old/"sentinel").write_text("old")
  kept,skipped=self.remove();self.assertEqual((old/"sentinel").read_text(),"old");self.assertIn(str(old),skipped)
 def test_verified_previous_migration_backup_purged(self):
  old=self.root/"opt/boos-vps-toolkit.pre-stable";old.mkdir();(old/"sentinel").write_text("old")
  kept,skipped=self.remove(verify_legacy=lambda p,owner:None)
  self.assertFalse(old.exists());self.assertEqual(skipped,[])
 def previous_removed(self):
  old=self.root/"opt/boos-vps-toolkit.removed-abcdefgh"
  old.mkdir(mode=0o700);(old/"checkout").mkdir();(old/"checkout/boos").write_text("old")
  (old/"entrypoints").mkdir(mode=0o700)
  rows=[]
  for n,(p,body,mode) in enumerate(i.entrypoints(self.root)):
   b=old/"entrypoints"/str(n);b.write_text(body);b.chmod(0o600)
   rows.append({"path":str(p.relative_to(self.root)),"mode":mode,"backup":str(n)})
  m=old/"entrypoints.json";m.write_text(json.dumps(rows));m.chmod(0o600)
  return old
 def test_verified_previous_removed_backup_purged(self):
  old=self.previous_removed();kept,skipped=self.remove()
  self.assertFalse(old.exists());self.assertEqual(skipped,[])
 def test_unknown_previous_removed_backup_preserved(self):
  old=self.previous_removed();(old/"extra").write_text("unrelated")
  kept,skipped=self.remove();self.assertIn(str(old),skipped);self.assertEqual((old/"extra").read_text(),"unrelated")
 def test_backup_symlink_never_followed(self):
  external=self.root/"external";external.mkdir();(external/"sentinel").write_text("keep")
  old=self.root/"opt/boos-vps-toolkit.removed-abcdefgh";old.symlink_to(external)
  kept,skipped=self.remove();self.assertIn(str(old),skipped);self.assertEqual((external/"sentinel").read_text(),"keep")
 def test_mounted_directory_blocks_before_delete(self):
  with patch.object(u,"mount_paths",return_value=[self.base/".git"]):
   with self.assertRaises(ValueError):self.remove()
  self.assertTrue(self.base.exists());self.assertTrue(self.launcher.exists())
 def test_git_symlink_does_not_delete_external(self):
  ext=self.root/"external";ext.mkdir();(ext/"sentinel").write_text("keep")
  (self.base/".git/external").symlink_to(ext)
  self.remove();self.assertEqual((ext/"sentinel").read_text(),"keep")
 def test_delete_failure_does_not_claim_success_or_restore_partial_checkout(self):
  with patch.object(u.shutil,"rmtree",side_effect=OSError("fixture failure")):
   with self.assertRaisesRegex(ValueError,"剷除未完成"):self.remove()
  self.assertFalse(self.base.exists());self.assertFalse(self.launcher.exists())
  self.assertEqual(len(list((self.root/"opt").glob(".boos-toolkit-purge-*"))),1)
  self.assertEqual({p:p.read_bytes() for p in self.files},self.baseline)
if __name__=="__main__":unittest.main()
