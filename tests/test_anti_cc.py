import importlib.util
import pathlib
import tempfile
import unittest
from unittest.mock import patch
import subprocess
import os

P = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("anti_cc", P / "modules/anti-cc/manager.py")
a = importlib.util.module_from_spec(spec)
spec.loader.exec_module(a)

class TestConfig(unittest.TestCase):
    def config(self, **kw):
        return dict(a.DEFAULT, **kw)

    def test_default_level_zero(self):
        c = a.validate(a.DEFAULT)
        self.assertEqual(c["level"], 0)
        self.assertEqual(c["ports"], [])
        self.assertNotIn(" drop", a.render(c))

    def test_level_zero_with_blocklist(self):
        s = a.render(self.config(ports=[25445], blocked=["192.0.2.1", "2001:db8::1"]))
        self.assertNotIn(" drop", s)
        self.assertIn("counter", s)
        self.assertIn("jump protected", s)
        self.assertNotIn("meter4", s)

    def test_levels_dual_stack(self):
        for level, (rate, burst) in a.LEVELS.items():
            if level == 0: continue
            s = a.render(self.config(level=level, ports=[25445]))
            self.assertIn("meta nfproto ipv4 update @meter4", s)
            self.assertIn("meta nfproto ipv6 update @meter6", s)
            self.assertEqual(s.count(f"over {rate}/second burst {burst} packets"), 2)
            self.assertEqual(s.count("size 4096"), 2)

    def test_disabled(self):
        s = a.render(self.config(level=4, ports=[25445], blocked=["192.0.2.1"], enabled=False))
        self.assertNotIn(" drop", s)
        self.assertNotIn("jump protected", s)

    def test_scope_and_order(self):
        s = a.render(self.config(level=2, ports=[25445], whitelist=["192.0.2.0/24", "2001:db8::/64"], blocked=["192.0.2.1"]))
        self.assertIn("table inet boos_anti_cc_lab", s)
        self.assertIn("policy accept", s)
        self.assertIn('iifname "lo" return', s)
        self.assertIn("ct state established,related return", s)
        self.assertIn("tcp dport { 25445 } tcp flags & (fin|syn|rst|ack) == syn jump protected", s)
        self.assertLess(s.index("saddr @allow4"), s.index("saddr @deny4"))
        self.assertLess(s.index("saddr @allow6"), s.index("update @meter6"))
        self.assertNotIn("flush ruleset", s)

    def test_reject_malformed(self):
        for kw in ({"level":5}, {"level":True}, {"ports":[22]}, {"ports":[38443]}, {"ports":[0]}, {"ports":[65536]}, {"ports":["80; drop"]}, {"enabled":1}, {"whitelist":["0.0.0.0/0"]}, {"whitelist":["::/0"]}, {"blocked":["192.0.2.0/24"]}, {"whitelist":["1.2.3.4;drop"]}):
            with self.subTest(kw=kw):
                with self.assertRaises(ValueError): a.validate(self.config(**kw))

    def test_normalize(self):
        c = a.validate(self.config(ports=[25445, 25445], whitelist=["2001:0db8::1", "192.0.2.7/24"]))
        self.assertEqual(c["ports"], [25445])
        self.assertEqual(c["whitelist"], ["192.0.2.0/24", "2001:db8::1/128"])

    def test_discovery(self):
        data = """LISTEN 0 128 0.0.0.0:25445 0.0.0.0:* users:(("socat",pid=1,fd=3))
LISTEN 0 128 [::]:25445 [::]:* users:(("socat",pid=2,fd=3))
LISTEN 0 128 [::]:25446 [::]:* users:(("socat",pid=3,fd=3))
LISTEN 0 128 0.0.0.0:25446 0.0.0.0:* users:(("sshd",pid=4,fd=3))
LISTEN 0 128 0.0.0.0:25447 0.0.0.0:*
LISTEN 0 128 0.0.0.0:22 0.0.0.0:* users:(("socat",pid=5,fd=3))
LISTEN 0 128 0.0.0.0:38443 0.0.0.0:* users:(("socat",pid=6,fd=3))
"""
        self.assertEqual(a.discover(data), [25445])

    def test_no_port_state(self):
        self.assertNotIn("drop", a.render(self.config(level=4, ports=[])))

class TestState(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = pathlib.Path(self.temp.name) / "state"
    def tearDown(self):
        self.temp.cleanup()

    def test_read_does_not_create(self):
        self.assertEqual(a.load_state(self.path)["config"], a.DEFAULT)
        self.assertFalse(self.path.exists())

    def test_save_backup_restore(self):
        a.change(self.path, lambda c: dict(c, level=2, ports=[25445]))
        self.assertEqual(a.load_state(self.path)["config"]["level"], 2)
        a.change(self.path, lambda c: dict(c, level=4))
        self.assertEqual(a.change(self.path, rollback=True)["level"], 2)
        self.assertEqual(a.change(self.path, rollback=True)["level"], 0)

    def test_manual_backup(self):
        a.change(self.path, lambda c:c)
        self.assertEqual(len(a.load_state(self.path)["history"]), 1)

    def test_invalid_update_keeps_previous(self):
        a.change(self.path, lambda c: dict(c, level=2))
        before = (self.path / "state.json").read_bytes()
        with self.assertRaises(ValueError): a.change(self.path, lambda c: dict(c, level=7))
        self.assertEqual(before, (self.path / "state.json").read_bytes())

    def test_atomic_write_failure(self):
        a.change(self.path, lambda c: dict(c, level=2))
        before = (self.path / "state.json").read_bytes()
        with patch.object(a.os, "replace", side_effect=OSError("fixture")):
            with self.assertRaises(OSError): a.change(self.path, lambda c: dict(c, level=4))
        self.assertEqual(before, (self.path / "state.json").read_bytes())
        self.assertEqual(list(self.path.glob(".state-*")), [])

    def test_private_permissions(self):
        a.change(self.path, lambda c:c)
        self.assertEqual((self.path / "state.json").stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o700)

    def test_symlink_blocked(self):
        self.path.symlink_to(self.temp.name, target_is_directory=True)
        with self.assertRaises(ValueError): a.load_state(self.path)

    def test_file_symlink_blocked(self):
        self.path.mkdir(mode=0o700)
        (self.path / "state.json").symlink_to("/etc/passwd")
        with self.assertRaises(OSError): a.load_state(self.path)

    def test_history_cap(self):
        for _ in range(23): a.change(self.path, lambda c:c)
        self.assertEqual(len(a.load_state(self.path)["history"]), a.MAX_HISTORY)

    def test_bad_state_fail_closed(self):
        self.path.mkdir(mode=0o700)
        f=self.path/"state.json"
        f.write_text("{}"); f.chmod(0o600)
        with self.assertRaises(ValueError): a.load_state(self.path)

class TestLab(unittest.TestCase):
    def test_missing_nft(self):
        with patch.object(a.shutil,"which",return_value=None), patch.object(a.subprocess,"run") as run:
            with self.assertRaises(ValueError): a.lab_check(a.DEFAULT)
            run.assert_not_called()

    def test_only_new_namespace_check(self):
        with patch.object(a.shutil,"which",return_value="/fixture/tool"), patch.object(a.subprocess,"run") as run:
            a.lab_check(a.DEFAULT)
            cmd=run.call_args.args[0]
            self.assertEqual(cmd[:4], ["unshare", "--net", "--", "/bin/sh"])
            self.assertIn("nft -c", cmd[-1])
            self.assertEqual(run.call_count, 1)

    def test_failure_no_fallback(self):
        with patch.object(a.shutil,"which",return_value="/fixture/tool"), patch.object(a.subprocess,"run",side_effect=subprocess.CalledProcessError(1, "unshare")) as run:
            with self.assertRaises(subprocess.CalledProcessError): a.lab_check(a.DEFAULT)
            self.assertEqual(run.call_count, 1)

if __name__=="__main__":
    unittest.main()
