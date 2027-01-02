import importlib.util
import pathlib
import hashlib
import os
import subprocess
from unittest.mock import patch
import tempfile
import unittest
P=pathlib.Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("installer",P/"lib/install-local.py")
i=importlib.util.module_from_spec(spec);spec.loader.exec_module(i)
class Tests(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.root=pathlib.Path(self.t.name);self.stage=self.root/"stage";self.stage.mkdir()
  for d in ("opt","usr/local/bin","usr/local/sbin","etc/profile.d"):(self.root/d).mkdir(parents=True)
  (self.stage/"boos").write_text("test")
  self.orig=self.root/"usr/local/bin/boos";self.orig.write_text("original-socat")
 def tearDown(self):self.t.cleanup()
 def install(self):i.publish(self.stage,self.root,lambda p:None)
 def test_preserve_original(self):
  self.install();self.assertEqual(self.orig.read_text(),"original-socat")
  self.assertTrue((self.root/"opt/boos-vps-toolkit/boos").is_file())
  self.assertIn("--installed",(self.root/"usr/local/bin/boos-toolkit").read_text())
  self.assertIn("export -n -f boos",(self.root/"etc/profile.d/boos-toolkit.sh").read_text())
 def repair(self):
  return i.repair_entry(self.root,lambda p:None,os.getuid())
 def test_fresh_root_executable_same_shell(self):
  self.orig.unlink();self.install()
  env={**os.environ,"PATH":str(self.root/"usr/local/sbin")+":"+str(self.root/"usr/local/bin")+":/usr/bin:/bin"}
  shell=subprocess.Popen(["/bin/bash","--noprofile","--norc","-c","if command -v boos; then exit 4; fi; echo ready; read -r x; command -v boos"],env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
  try:
   self.assertEqual(shell.stdout.readline().strip(),"ready")
   self.assertEqual(self.repair(),"created")
   out,_=shell.communicate("go\n",timeout=5)
   self.assertEqual(shell.returncode,0)
   self.assertEqual(out.strip(),str(self.root/"usr/local/sbin/boos"))
  finally:
   if shell.poll() is None:shell.kill();shell.communicate()
  entry=self.root/"usr/local/sbin/boos"
  self.assertEqual(entry.read_text(),i.ROOT_COMMAND)
  self.assertEqual(entry.stat().st_mode&0o777,0o755)
  self.assertFalse(self.orig.exists())
  self.assertEqual(self.repair(),"ready")
 def test_known_socat_preserved(self):
  original=(P/"lib/socat-launcher.reference").read_bytes()
  self.orig.write_bytes(original);self.orig.chmod(0o755);self.install()
  self.assertEqual(self.repair(),"created")
  self.assertEqual(self.orig.read_bytes(),original)
 def test_unknown_bin_not_shadowed(self):
  self.install()
  self.assertEqual(self.repair(),"conflict")
  self.assertFalse((self.root/"usr/local/sbin/boos").exists())
  self.assertEqual(self.orig.read_text(),"original-socat")
 def test_custom_sbin_preserved(self):
  self.orig.unlink();self.install()
  p=self.root/"usr/local/sbin/boos";p.write_text("custom")
  self.assertEqual(self.repair(),"conflict");self.assertEqual(p.read_text(),"custom")
 def test_sbin_symlink_preserved(self):
  self.orig.unlink();self.install()
  p=self.root/"usr/local/sbin/boos";p.symlink_to("/missing")
  self.assertEqual(self.repair(),"conflict");self.assertTrue(p.is_symlink())
 def test_repair_refuses_modified_toolkit_entry(self):
  self.orig.unlink();self.install()
  (self.root/"etc/profile.d/boos-toolkit.sh").write_text("custom")
  with self.assertRaises(ValueError):self.repair()
  self.assertFalse((self.root/"usr/local/sbin/boos").exists())
 def test_other_system_boos_not_shadowed(self):
  self.orig.unlink();self.install()
  p=self.root/"usr/bin/boos";p.parent.mkdir();p.write_text("other")
  self.assertEqual(self.repair(),"conflict");self.assertEqual(p.read_text(),"other")
 def test_existing_launcher_block(self):
  p=self.root/"usr/local/bin/boos-toolkit";p.write_text("existing")
  with self.assertRaises(FileExistsError):self.install()
  self.assertEqual(p.read_text(),"existing");self.assertFalse((self.root/"opt/boos-vps-toolkit").exists())
 def test_dangling_link_block(self):
  p=self.root/"etc/profile.d/boos-toolkit.sh";p.symlink_to("/missing")
  with self.assertRaises(FileExistsError):self.install()
  self.assertTrue(p.is_symlink())
 def test_existing_directory_block(self):
  p=self.root/"opt/boos-vps-toolkit";p.mkdir()
  with self.assertRaises(FileExistsError):self.install()
 def test_secure_parent_failure(self):
  def reject(p):raise ValueError("unsafe parent")
  with self.assertRaises(ValueError):i.publish(self.stage,self.root,reject)
  self.assertFalse((self.root/"opt/boos-vps-toolkit").exists())
 def test_migrate_atomic_and_preserve(self):
  self.install()
  new=self.root/"new";new.mkdir();(new/"boos").write_text("RC1")
  backup=i.migrate(new,self.root,lambda p:None,lambda p:None)
  self.assertEqual((backup/"boos").read_text(),"test")
  self.assertEqual((self.root/"opt/boos-vps-toolkit/boos").read_text(),"RC1")
  self.assertEqual(self.orig.read_text(),"original-socat")
  i.restore_legacy(self.root,lambda p:None,lambda p:None)
  self.assertEqual((self.root/"opt/boos-vps-toolkit/boos").read_text(),"test")
  self.assertEqual((backup/"boos").read_text(),"RC1")
 def test_migrate_refuses_unknown_entrypoint(self):
  self.install()
  (self.root/"usr/local/bin/boos-toolkit").write_text("custom")
  new=self.root/"new";new.mkdir()
  with self.assertRaises(ValueError):i.migrate(new,self.root,lambda p:None,lambda p:None)
  self.assertTrue(new.exists())
 def test_migrate_refuses_failed_verification(self):
  self.install()
  new=self.root/"new";new.mkdir()
  def reject(p):raise ValueError("bad manifest")
  with self.assertRaises(ValueError):i.migrate(new,self.root,lambda p:None,reject)
  self.assertEqual((self.root/"opt/boos-vps-toolkit/boos").read_text(),"test")
 def test_legacy_manifest_verification(self):
  (self.stage/"VERSION").write_text("1.0.0-rc.5\n")
  paths=[self.stage/"boos",self.stage/"VERSION"]
  m=self.stage/"SHA256SUMS";m.write_text("".join(hashlib.sha256(p.read_bytes()).hexdigest()+"  ./"+p.name+"\n" for p in paths))
  known={hashlib.sha256(m.read_bytes()).hexdigest():"1.0.0-rc.5"}
  with patch.object(i,"LEGACY_MANIFESTS",known):
   i.verify_legacy(self.stage,owner=os.getuid())
   (self.stage/"boos").write_text("changed")
   with self.assertRaises(ValueError):i.verify_legacy(self.stage,owner=os.getuid())
 def test_unknown_legacy_manifest_rejected(self):
  (self.stage/"SHA256SUMS").write_text("unknown")
  with self.assertRaises(ValueError):i.verify_legacy(self.stage,owner=os.getuid())
if __name__=="__main__":unittest.main()
