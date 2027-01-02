"""No actual root or systemd operations."""
import fcntl,importlib.util,os,pathlib,tempfile,unittest
from unittest.mock import Mock
ROOT=pathlib.Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("socat_upgrade",ROOT/"lib/socat-upgrade.py")
u=importlib.util.module_from_spec(spec);spec.loader.exec_module(u)
class Lock(unittest.TestCase):
    def test_lock_blocks_concurrent_manager(self):
        with tempfile.TemporaryDirectory() as d:
            lock=pathlib.Path(d)/"lock"
            with lock.open("wb") as f:
                os.chmod(lock,0o600);fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
                mock=Mock()
                with self.assertRaises(BlockingIOError):u.run_locked(ROOT,lock,os.geteuid(),mock)
                mock.assert_not_called()
    def test_lock_is_held_during_installer(self):
        with tempfile.TemporaryDirectory() as d:
            lock=pathlib.Path(d)/"lock"
            def check(args):
                with lock.open("rb") as f:
                    with self.assertRaises(BlockingIOError):fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
                return Mock(returncode=0)
            self.assertEqual(u.run_locked(ROOT,lock,os.geteuid(),check),0)
    def test_symlink_refused(self):
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d);(root/"target").touch();(root/"lock").symlink_to(root/"target");mock=Mock()
            with self.assertRaises(OSError):u.run_locked(ROOT,root/"lock",os.geteuid(),mock)
            mock.assert_not_called()
if __name__=="__main__":unittest.main()
