import importlib.util
import pathlib
import tempfile
import unittest
P=pathlib.Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("installer",P/"lib/install-local.py")
i=importlib.util.module_from_spec(spec);spec.loader.exec_module(i)
class Tests(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.root=pathlib.Path(self.t.name);self.stage=self.root/"stage";self.stage.mkdir()
  for d in ("opt","usr/local/bin","etc/profile.d"):(self.root/d).mkdir(parents=True)
  (self.stage/"boos").write_text("test")
  self.orig=self.root/"usr/local/bin/boos";self.orig.write_text("original-socat")
 def tearDown(self):self.t.cleanup()
 def install(self):i.publish(self.stage,self.root,lambda p:None)
 def test_preserve_original(self):
  self.install();self.assertEqual(self.orig.read_text(),"original-socat")
  self.assertTrue((self.root/"opt/boos-vps-toolkit/boos").is_file())
  self.assertIn("--installed",(self.root/"usr/local/bin/boos-toolkit").read_text())
  self.assertIn("export -n -f boos",(self.root/"etc/profile.d/boos-toolkit.sh").read_text())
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
if __name__=="__main__":unittest.main()
