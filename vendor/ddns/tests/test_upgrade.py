import hashlib
import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import upgrade

ROOT = pathlib.Path(__file__).resolve().parents[1]


def candidate():
    return upgrade.local_candidate(ROOT)


class FakeGitHub:
    def __init__(self, files, branch="develop", tamper=None):
        self.files = files
        self.branch = branch
        self.tamper = tamper
        self.sha = "1" * 40
        self.raw_requests = []

    def __call__(self, host, path):
        if host == "api.github.com":
            if "/git/ref/heads/" in path:
                self.branch = path.rsplit("/", 1)[1]
                return json.dumps({"ref":"refs/heads/" + self.branch, "object":{"type":"commit","sha":self.sha}}).encode()
            tree = []
            for name, data in self.files.items():
                sha = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
                tree.append(dict(path=name, type="blob", mode="100644", size=len(data), sha=sha))
            return json.dumps({"truncated":False, "tree":tree}).encode()
        assert host == "raw.githubusercontent.com"
        name = path.split("/" + self.sha + "/",1)[1]
        self.raw_requests.append(name)
        return self.files[name] + (b"X" if name == self.tamper else b"")


class TestUpgrade(unittest.TestCase):
    def test_versions_ordered(self):
        self.assertLess(upgrade.version_key("1.0.0-dev.2"), upgrade.version_key("1.0.0-dev.10"))
        self.assertLess(upgrade.version_key("1.0.0-dev.10"), upgrade.version_key("1.0.0"))
        with self.assertRaises(upgrade.UpgradeError):
            upgrade.version_key("latest")

    def test_equal_only_fetches_version(self):
        fake=FakeGitHub(candidate())
        self.assertIsNone(upgrade.github_candidate("1.0.0-dev.2", fake))
        self.assertEqual(fake.raw_requests, ["VERSION"])

    def test_older_not_installed(self):
        fake=FakeGitHub(candidate())
        self.assertIsNone(upgrade.github_candidate("1.0.0-dev.3", fake))

    def test_missing_release_version_continues(self):
        fake=FakeGitHub({})
        self.assertIsNone(upgrade.github_candidate("1.0.0", fake))
        self.assertEqual(fake.branch,"main")

    def test_new_version_downloaded_exact_commit(self):
        files=candidate()
        fake=FakeGitHub(files)
        self.assertEqual(upgrade.github_candidate("1.0.0-dev.1",fake),files)

    def test_tampered_blob_rejected(self):
        with self.assertRaises(upgrade.UpgradeError):
            upgrade.github_candidate("1.0.0-dev.1",FakeGitHub(candidate(),tamper="ddns.py"))

    def test_stable_never_uses_develop(self):
        files=candidate()
        files["VERSION"]=b"2.0.0-dev.1\n"
        fake=FakeGitHub(files)
        with self.assertRaises(upgrade.UpgradeError):
            upgrade.github_candidate("1.0.0",fake)
        self.assertEqual(fake.branch,"main")

    def layout(self, root):
        opt=root/"opt"; units=root/"units"; bin_path=root/"bin"; opt.mkdir(); units.mkdir()
        for name in ("ddns.py","boos-ddns.sh","VERSION"):
            (opt/name).write_bytes(b"old" if name!="VERSION" else b"1.0.0-dev.1\n")
        bin_path.write_bytes(b"old")
        for name in upgrade.UNIT_FILES:
            (units/name).write_bytes((ROOT/"systemd"/name).read_bytes())
        config=root/"config.json"; config.write_bytes(b"PRIVATE_TEST_CONFIG")
        return opt,units,bin_path,config

    @staticmethod
    def _read(path,allow_missing=False):
        if allow_missing and not path.exists():
            return None
        return path.read_bytes(), 0o644

    def install(self, root, vary=None, writer=upgrade.atomic_write):
        opt,units,bin_path,config=self.layout(root)
        if vary:
            vary(opt,units,bin_path)
        return upgrade.install_candidate(candidate(),opt=opt,bin_path=bin_path,units=units,
                                         read=self._read,directory_check=lambda _:None,writer=writer)

    def test_upgrade_preserves_config_and_units(self):
        with tempfile.TemporaryDirectory() as t:
            root=pathlib.Path(t)
            self.assertTrue(self.install(root))
            self.assertEqual((root/"opt"/"VERSION").read_bytes(),b"1.0.0-dev.2\n")
            self.assertEqual((root/"config.json").read_bytes(),b"PRIVATE_TEST_CONFIG")
            for unit in upgrade.UNIT_FILES:
                self.assertEqual((root/"units"/unit).read_bytes(),(ROOT/"systemd"/unit).read_bytes())

    def test_custom_launcher_blocks_upgrade(self):
        with tempfile.TemporaryDirectory() as t:
            root=pathlib.Path(t)
            with self.assertRaises(upgrade.UpgradeError):
                self.install(root,lambda _,__,bin_path:bin_path.write_bytes(b"custom"))
            self.assertEqual((root/"bin").read_bytes(),b"custom")
            self.assertEqual((root/"opt"/"VERSION").read_bytes(),b"1.0.0-dev.1\n")

    def test_unit_change_blocks_upgrade(self):
        with tempfile.TemporaryDirectory() as t:
            root=pathlib.Path(t)
            with self.assertRaises(upgrade.UpgradeError):
                self.install(root,lambda _,units,__:(units/upgrade.UNIT_FILES[0]).write_bytes(b"custom"))
            self.assertEqual((root/"opt"/"VERSION").read_bytes(),b"1.0.0-dev.1\n")

    def test_write_error_rolls_back(self):
        with tempfile.TemporaryDirectory() as t:
            root=pathlib.Path(t)
            def fail(path,content,mode):
                if path.name=="boos-ddns.sh":
                    raise OSError("simulated")
                upgrade.atomic_write(path,content,mode)
            with self.assertRaises(upgrade.UpgradeError):
                self.install(root,writer=fail)
            self.assertEqual((root/"opt"/"ddns.py").read_bytes(),b"old")
            self.assertFalse((root/"opt"/"upgrade.py").exists())
            self.assertEqual((root/"opt"/"VERSION").read_bytes(),b"1.0.0-dev.1\n")
            self.assertEqual((root/"config.json").read_bytes(),b"PRIVATE_TEST_CONFIG")


if __name__ == "__main__":
    unittest.main()
