import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
P=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("ssh_root",P/"lib/ssh-root.py")
s=importlib.util.module_from_spec(spec);spec.loader.exec_module(s)
C=("192.0.2.1",12345,"192.0.2.2",22)
N=("192.0.2.1",12346,"192.0.2.2",22)
class SSH(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.key_tmp=tempfile.TemporaryDirectory()
  cls.key=Path(cls.key_tmp.name)/"key"
  subprocess.run(["ssh-keygen","-q","-t","ed25519","-N","","-f",str(cls.key)],check=True)
  cls.public=cls.key.with_suffix(".pub").read_text()
  cls.ident=s.key_identity(cls.public)
 @classmethod
 def tearDownClass(cls):cls.key_tmp.cleanup()
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
  for d in ("root","etc/ssh/sshd_config.d","var/lib"):(self.root/d).mkdir(parents=True)
  (self.root/"etc/ssh/sshd_config").write_text("Include /etc/ssh/sshd_config.d/*.conf\n")
  self.commands=[];self.policy="no";self.fail_arm=False;self.fail_reload=False;self.drop_no_effect=False
  self.m=s.Manager(self.root,self.runner,os.getuid())
 def tearDown(self):self.tmp.cleanup()
 def runner(self,args):
  self.commands.append(args)
  if args[0].endswith("systemd-run"):
   if self.fail_arm:raise s.Refusal("timer unavailable")
   return ""
  if "is-active" in args:return "active\n"
  if "show" in args:return "{ argv[]=/usr/sbin/sshd -D ; }"
  if "reload" in args:
   if self.fail_reload:self.fail_reload=False;raise s.Refusal("reload failed")
   return ""
  if "-T" in args:
   policy="prohibit-password" if self.m.drop.exists() and not self.drop_no_effect else self.policy
   return f"permitrootlogin {policy}\npubkeyauthentication yes\nauthenticationmethods any\nauthorizedkeysfile .ssh/authorized_keys .ssh/authorized_keys2\nauthorizedkeyscommand none\ntrustedusercakeys none\nhostbasedauthentication no\ngssapiauthentication no\n"
  return ""
 def put_old(self,contents):
  self.m.keys.parent.mkdir(mode=0o700,exist_ok=True);self.m.keys.write_bytes(contents);self.m.keys.chmod(0o600)
 def test_real_keygen_and_restricted_source_rejected(self):
  self.assertIsNotNone(self.ident)
  self.assertIsNone(s.key_identity('command="false" '+self.public))
  self.assertIsNone(s.key_identity("ssh-ed25519 AAAA test"))
  self.assertIn("SHA256:",s.run(["ssh-keygen","-l","-E","sha256","-f",str(self.key.with_suffix(".pub"))]))
 def test_enable_and_expire(self):
  self.m.apply(self.ident,C)
  self.assertTrue(self.m.drop.exists());self.assertTrue(self.m.keys.exists())
  self.assertIn(self.ident[1].encode(),self.m.keys.read_bytes())
  self.assertEqual(self.m.read_journal()["phase"],"pending")
  self.assertTrue(any("--on-active=5min" in x for x in self.commands))
  self.assertTrue(self.m.rollback(expire=True))
  self.assertFalse(self.m.keys.exists());self.assertFalse(self.m.drop.exists())
  self.assertEqual(self.m.read_journal()["phase"],"rolled_back")
 def test_existing_policy_preserves_old_key_and_no_reload(self):
  self.policy="prohibit-password";self.put_old(b"# existing\n")
  self.m.apply(self.ident,C)
  self.assertTrue(self.m.keys.read_bytes().startswith(b"# existing\n"))
  self.assertFalse(self.m.drop.exists())
  self.assertFalse(any("reload" in c for c in self.commands))
  with self.assertRaises(s.Refusal):self.m.confirm(C)
  self.m.confirm(N);self.assertEqual(self.m.read_journal()["phase"],"confirmed")
  self.assertFalse(self.m.rollback(expire=True))
  self.assertTrue(self.m.rollback());self.assertEqual(self.m.keys.read_bytes(),b"# existing\n")
 def test_timer_failure_stops_before_writes(self):
  self.fail_arm=True
  with self.assertRaises(s.Refusal):self.m.apply(self.ident,C)
  self.assertFalse(self.m.keys.exists());self.assertFalse(self.m.drop.exists())
 def test_invalid_drop_in_rolls_back(self):
  self.drop_no_effect=True
  with self.assertRaises(s.Refusal):self.m.apply(self.ident,C)
  self.assertFalse(self.m.keys.exists());self.assertFalse(self.m.drop.exists())
  self.assertEqual(self.m.read_journal()["phase"],"rolled_back")
 def test_reload_failure_restores(self):
  self.fail_reload=True
  with self.assertRaises(s.Refusal):self.m.apply(self.ident,C)
  self.assertFalse(self.m.keys.exists());self.assertFalse(self.m.drop.exists())
 def test_external_change_not_overwritten(self):
  self.policy="prohibit-password";self.m.apply(self.ident,C)
  self.m.keys.write_bytes(b"# other administrator\n")
  with self.assertRaises(s.Refusal):self.m.rollback(expire=True)
  self.assertEqual(self.m.keys.read_bytes(),b"# other administrator\n")
 def test_disabled_root_existing_keys_blocked(self):
  self.put_old(self.public.encode())
  with self.assertRaises(s.Refusal):self.m.apply(self.ident,C)
  self.assertEqual(self.m.keys.read_bytes(),self.public.encode());self.assertFalse(self.m.drop.exists())
 def test_duplicate_restricted_root_key_not_bypassed(self):
  self.policy="prohibit-password";self.put_old(('command="false" '+self.public).encode())
  with self.assertRaises(s.Refusal):self.m.apply(self.ident,C)
  self.assertTrue(self.m.keys.read_bytes().startswith(b'command="false"'))
 def test_password_enabled_policy_refused(self):
  self.policy="yes"
  with self.assertRaises(s.Refusal):self.m.apply(self.ident,C)
  self.assertFalse(self.m.keys.exists())
 def test_symlink_target_refused(self):
  self.m.keys.parent.mkdir();other=self.root/"other";other.write_text("keep")
  self.m.keys.symlink_to(other)
  with self.assertRaises((s.Refusal,OSError)):self.m.apply(self.ident,C)
  self.assertEqual(other.read_text(),"keep")
 def test_unknown_connection_refused(self):
  for x in ("","not-ip 12 192.0.2.2 22","192.0.2.1 0 192.0.2.2 22","192.0.2.1 12 192.0.2.2 99999"):
   with self.assertRaises(s.Refusal):s.connection(x)
  self.assertEqual(s.connection("192.0.2.1 12345 192.0.2.2 22"),C)
 def test_second_transaction_blocked(self):
  self.m.apply(self.ident,C)
  with self.assertRaises(s.Refusal):self.m.apply(self.ident,C)
 def test_other_root_key_file_blocks_enable(self):
  self.m.keys.parent.mkdir()
  other=self.m.keys.parent/"authorized_keys2";other.write_text(self.public);other.chmod(0o600)
  with self.assertRaises(s.Refusal):self.m.apply(self.ident,C)
  self.assertFalse(self.m.drop.exists())
if __name__=="__main__":unittest.main()
