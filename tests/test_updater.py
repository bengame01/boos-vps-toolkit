import contextlib
import hashlib
import importlib.util
import io
import pathlib
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
P=pathlib.Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("updater",P/"updater.py")
u=importlib.util.module_from_spec(spec);spec.loader.exec_module(u)
def manifest(root):
 files=[p for p in root.rglob("*") if p.is_file() and ".git" not in p.relative_to(root).parts and p.name!="SHA256SUMS"]
 # Include nested manifest, if present.
 files += [p for p in root.rglob("SHA256SUMS") if p.parent!=root and ".git" not in p.relative_to(root).parts]
 (root/"SHA256SUMS").write_text("".join(hashlib.sha256(p.read_bytes()).hexdigest()+"  ./"+p.relative_to(root).as_posix()+"\n" for p in sorted(files)))
class Checks(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory(); self.repo=pathlib.Path(self.t.name)/"repo"; self.repo.mkdir()
  for name in ("toolkit-menu","boos","lib/bridge.sh","lib/module-install.sh","preview.sh","install.sh"):
   f=self.repo/name;f.parent.mkdir(parents=True,exist_ok=True);f.write_text("#!/bin/bash\ntrue\n")
  (self.repo/"VERSION").write_text("1.0.0-dev.3\n")
  manifest(self.repo)
 def tearDown(self):self.t.cleanup()
 def test_verify(self):u.verify(self.repo)
 def test_feature_requires_module(self):
  (self.repo/"VERSION").write_text("1.0.0-dev.5\n");manifest(self.repo)
  with self.assertRaises(u.UpdateError):u.verify(self.repo)
 def test_feature_checks_module_syntax(self):
  (self.repo/"VERSION").write_text("1.0.0-dev.5\n")
  p=self.repo/"modules/anti-cc/manager.py";p.parent.mkdir(parents=True);p.write_text("def broken(\n");manifest(self.repo)
  with self.assertRaises(u.UpdateError):u.verify(self.repo)
  p.write_text("print(1)\n");manifest(self.repo);u.verify(self.repo)
 def test_monitor_required(self):
  (self.repo/"VERSION").write_text("1.0.0-dev.6\n")
  mod=self.repo/"modules/anti-cc";mod.mkdir(parents=True);(mod/"manager.py").write_text("print(1)\n");manifest(self.repo)
  with self.assertRaises(u.UpdateError):u.verify(self.repo)
  (mod/"monitor.py").write_text("def broken(\n");manifest(self.repo)
  with self.assertRaises(u.UpdateError):u.verify(self.repo)
  (mod/"monitor.py").write_text("print(1)\n");manifest(self.repo);u.verify(self.repo)
 def test_bad_hash(self):
  (self.repo/"boos").write_text("changed")
  with self.assertRaises(u.UpdateError):u.verify(self.repo)
 def test_unlisted(self):
  (self.repo/"extra").write_text("extra")
  with self.assertRaises(u.UpdateError):u.verify(self.repo)
 def test_symlink(self):
  (self.repo/"link").symlink_to("/etc/passwd")
  with self.assertRaises(u.UpdateError):u.verify(self.repo)
 def test_version(self):
  self.assertEqual(u.version(self.repo),(1,0,0,3))
  (self.repo/"VERSION").write_text("1.0.0")
  with self.assertRaises(u.UpdateError):u.version(self.repo)
 def git(self,*args):
  return subprocess.check_output(["git","-C",str(self.repo),*args],stderr=subprocess.DEVNULL,text=True).strip()
 def test_atomic_local_update_and_reject_older(self):
  self.git("init","-q");self.git("config","user.name","BOOS test");self.git("config","user.email","boos-test@example.invalid")
  self.git("add",".");self.git("commit","-qm","base");old=self.git("rev-parse","HEAD")
  cache=self.repo/".git"/"boos-test-cache";cache.mkdir()
  base=cache/"base";base.mkdir()
  with patch.object(u,"BASE",self.repo):
   u.archive(old,base);u.verify(base)
   (self.repo/"VERSION").write_text("1.0.0-dev.4\n");manifest(self.repo)
   self.git("add",".");self.git("commit","-qm","next");new=self.git("rev-parse","HEAD")
   actual=u.git
   def fake(*args,**kwargs):
    if args[0]=="fetch":return ""
    if args==("rev-parse","FETCH_HEAD"):return new
    return actual(*args,**kwargs)
   with patch.object(u,"git",fake):
    with contextlib.redirect_stderr(io.StringIO()): result=u.update(cache,base,old)
   self.assertEqual(result,cache/new)
   self.assertEqual((cache/"CURRENT").read_text().strip(),new)
   self.assertEqual(u.version(base),(1,0,0,3));self.assertEqual(u.version(result),(1,0,0,4))
   self.assertEqual(u.cached(cache),(new,result))
   # New descendant but a lower version must be rejected, leaving pointer unchanged.
   (self.repo/"VERSION").write_text("1.0.0-dev.2\n");manifest(self.repo);self.git("add",".");self.git("commit","-qm","old version");lower=self.git("rev-parse","HEAD")
   def fake2(*args,**kwargs):
    if args[0]=="fetch":return ""
    if args==("rev-parse","FETCH_HEAD"):return lower
    return actual(*args,**kwargs)
   with patch.object(u,"git",fake2):
    with self.assertRaises(u.UpdateError):u.update(cache,result,new)
   self.assertEqual((cache/"CURRENT").read_text().strip(),new)
if __name__=="__main__":unittest.main()
