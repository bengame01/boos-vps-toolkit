import os
import pathlib
import pty
import subprocess
import tempfile
import unittest

MENU = pathlib.Path(__file__).resolve().parents[1] / "boos-ddns.sh"


class MenuStartupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        fake = pathlib.Path(self.tmp.name) / "python3"
        fake.write_text('#!/bin/sh\ncase "$1" in */upgrade.py) printf "MOCK upgrade\\n"; exit "${MOCK_UPGRADE_EXIT:-0}";; *) printf "MOCK %s\\n" "$2";; esac\n')
        fake.chmod(0o755)
        cat = pathlib.Path(self.tmp.name) / "cat"
        cat.write_text('#!/bin/sh\nprintf "1.0.0-dev.2\\n"\n')
        cat.chmod(0o755)
        self.env = dict(os.environ, PATH=self.tmp.name + ":" + os.environ["PATH"])

    def interactive(self, keys, fail=False):
        env = dict(self.env, MOCK_UPGRADE_EXIT="1" if fail else "0")
        master, slave = pty.openpty()
        try:
            proc = subprocess.Popen(["bash", str(MENU)], stdin=slave, stdout=slave,
                                    stderr=slave, env=env)
        finally:
            os.close(slave)
        try:
            os.write(master, keys)
            proc.wait(timeout=5)
            data = b""
            while True:
                try:
                    data += os.read(master, 8192)
                except OSError:
                    break
            self.assertEqual(proc.returncode, 0)
            return data.decode(errors="replace")
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            os.close(master)

    def test_open_checks_software_version_not_dns(self):
        output = self.interactive(b"0\n")
        self.assertEqual(output.count("MOCK upgrade"), 1)
        self.assertNotIn("MOCK update", output)
        self.assertLess(output.index("MOCK upgrade"), output.index("1. 新增域名"))

    def test_manual_dns_update_is_immediate(self):
        output = self.interactive(b"5\n0\n")
        self.assertEqual(output.count("MOCK upgrade"), 1)
        self.assertEqual(output.count("MOCK update"), 1)
        self.assertNotIn("輸入 yes 立即更新", output)

    def test_upgrade_error_does_not_close_menu(self):
        output = self.interactive(b"0\n", fail=True)
        self.assertIn("1. 新增域名", output)

    def test_cli_status_and_timer_do_not_trigger_upgrade(self):
        for command in ("status", "update"):
            result = subprocess.run(["bash", str(MENU), command], env=self.env,
                                    capture_output=True, text=True, check=True)
            self.assertIn("MOCK " + command, result.stdout)
            self.assertNotIn("MOCK upgrade", result.stdout)

    def test_noninteractive_no_args_does_not_trigger_upgrade(self):
        result = subprocess.run(["bash", str(MENU)], env=self.env, input="",
                                capture_output=True, text=True, check=True)
        self.assertIn("MOCK --help", result.stdout)
        self.assertNotIn("MOCK upgrade", result.stdout)


if __name__ == "__main__":
    unittest.main()
