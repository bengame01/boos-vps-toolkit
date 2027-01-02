#!/usr/bin/env python3
"""Root-only in-place program upgrade. Never opens the DDNS configuration."""
import contextlib
import fcntl
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile

REPO = "bengame01/boos-ddns-manager"
OPT = Path("/opt/boos-ddns-manager")
BIN = Path("/usr/local/bin/boos-ddns")
UNITS = Path("/etc/systemd/system")
LOCK = Path("/run/lock/boos-ddns-manager.lock")
MAX_SIZE = 2 * 1024 * 1024
PROGRAM_FILES = ("ddns.py", "upgrade.py", "boos-ddns.sh", "VERSION")
UNIT_FILES = ("boos-ddns-manager.service", "boos-ddns-manager.timer")
VERSION_RE = re.compile(r"(0|[1-9]\d{0,5})\.(0|[1-9]\d{0,5})\.(0|[1-9]\d{0,5})(?:-dev\.(0|[1-9]\d{0,5}))?")
SHA_RE = re.compile(r"[0-9a-f]{40}")


class UpgradeError(Exception):
    pass


def version_key(version):
    match = VERSION_RE.fullmatch(version.strip())
    if not match:
        raise UpgradeError("版本格式無效")
    a, b, c, dev = match.groups()
    return int(a), int(b), int(c), int(dev is None), int(dev or 0)


def channel_for(version):
    version_key(version)
    return "develop" if "-dev." in version else "main"


def get_https(host, path):
    """Fixed GitHub endpoints, verified TLS, no redirects, no credentials."""
    if host not in ("api.github.com", "raw.githubusercontent.com"):
        raise UpgradeError("來源不符")
    conn = http.client.HTTPSConnection(host, timeout=5)
    try:
        conn.request("GET", path, headers={"User-Agent": "BOOS-DDNS-Manager", "Accept": "application/json" if host == "api.github.com" else "text/plain"})
        response = conn.getresponse()
        if response.status != 200:
            raise UpgradeError(f"版本伺服器 HTTP {response.status}")
        data = response.read(MAX_SIZE + 1)
        if len(data) > MAX_SIZE:
            raise UpgradeError("下載檔案過大")
        return data
    except (OSError, http.client.HTTPException):
        raise UpgradeError("GitHub 連線失敗") from None
    finally:
        conn.close()


def github_candidate(version, get=get_https):
    """Read a single commit; compare VERSION before downloading any program."""
    channel = channel_for(version)
    ref = json.loads(get("api.github.com", f"/repos/{REPO}/git/ref/heads/{channel}"))
    commit = ref["object"]["sha"]
    if ref.get("ref") != "refs/heads/" + channel or ref["object"].get("type") != "commit" or not SHA_RE.fullmatch(commit):
        raise UpgradeError("分支資訊無效")
    tree = json.loads(get("api.github.com", f"/repos/{REPO}/git/trees/{commit}?recursive=1"))
    if tree.get("truncated") or not isinstance(tree.get("tree"), list):
        raise UpgradeError("版本清單不完整")
    blobs = {x["path"]: x for x in tree["tree"] if x.get("type") == "blob" and x.get("mode") in ("100644", "100755")}

    def fetch(path):
        entry = blobs.get(path, {})
        sha = entry.get("sha", "")
        size = entry.get("size", -1)
        if not SHA_RE.fullmatch(sha) or not isinstance(size, int) or not 0 <= size <= MAX_SIZE:
            raise UpgradeError("版本檔案清單不符：" + path)
        data = get("raw.githubusercontent.com", f"/{REPO}/{commit}/{path}")
        actual = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
        if len(data) != size or actual != sha:
            raise UpgradeError("檔案完整性核對失敗：" + path)
        return data

    # main may not yet have a release; leave this installation unchanged.
    if "VERSION" not in blobs:
        return None
    version_data = fetch("VERSION")
    remote = version_data.decode("ascii").strip()
    if version_key(remote) <= version_key(version):
        return None
    # Never switch from the stable branch to a developer build.
    if channel == "main" and channel_for(remote) != "main":
        raise UpgradeError("正式分支不可安裝測試版本")
    candidate = {"VERSION": version_data}
    for path in PROGRAM_FILES:
        if path != "VERSION":
            candidate[path] = fetch(path)
    for path in UNIT_FILES:
        candidate["systemd/" + path] = fetch("systemd/" + path)
    validate_candidate(candidate)
    return candidate


def validate_candidate(candidate):
    required = set(PROGRAM_FILES) | {"systemd/" + u for u in UNIT_FILES}
    if set(candidate) != required or any(not isinstance(b, bytes) or len(b) > MAX_SIZE for b in candidate.values()):
        raise UpgradeError("更新套件不完整")
    version_key(candidate["VERSION"].decode("ascii").strip())
    for name in ("ddns.py", "upgrade.py"):
        try:
            compile(candidate[name], name, "exec")
        except (SyntaxError, ValueError):
            raise UpgradeError("Python 語法檢查失敗：" + name) from None
    try:
        check = subprocess.run(["bash", "-n"], input=candidate["boos-ddns.sh"],
                               capture_output=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        raise UpgradeError("Bash 語法檢查失敗") from None
    if check.returncode:
        raise UpgradeError("Bash 語法檢查失敗")


def local_candidate(directory):
    paths = list(PROGRAM_FILES) + ["systemd/" + u for u in UNIT_FILES]
    candidate = {}
    for path in paths:
        f = directory / path
        if f.is_symlink() or not f.is_file() or f.stat().st_size > MAX_SIZE:
            raise UpgradeError("本地套件檔案不安全：" + path)
        candidate[path] = f.read_bytes()
    validate_candidate(candidate)
    return candidate


def trusted_dir(path):
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
        raise UpgradeError("安裝目錄權限不安全：" + str(path))


def read_installed(path, allow_missing=False):
    try:
        info = path.lstat()
    except FileNotFoundError:
        if allow_missing:
            return None
        raise UpgradeError("安裝檔案不存在：" + str(path)) from None
    if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022 or info.st_size > MAX_SIZE:
        raise UpgradeError("安裝檔案權限不安全：" + str(path))
    return path.read_bytes(), stat.S_IMODE(info.st_mode)


@contextlib.contextmanager
def locked():
    fd = os.open(LOCK, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o077:
            raise UpgradeError("更新鎖權限不安全")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise UpgradeError("DDNS 正在執行，稍後開啟時再檢查") from None
        yield
    finally:
        os.close(fd)


def atomic_write(path, content, mode):
    fd, temp = tempfile.mkstemp(prefix=".boos-update-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(content)
            os.fchmod(f.fileno(), mode)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp, path)
    finally:
        if os.path.lexists(temp):
            os.unlink(temp)


def install_candidate(candidate, *, opt=OPT, bin_path=BIN, units=UNITS,
                      read=read_installed, directory_check=trusted_dir,
                      writer=atomic_write):
    """Lock is acquired by caller. No DNS config or systemd operations."""
    validate_candidate(candidate)
    for path in (opt, bin_path.parent, units):
        directory_check(path)
    current = read(opt / "VERSION")[0].decode("ascii").strip()
    target = candidate["VERSION"].decode("ascii").strip()
    if version_key(target) <= version_key(current):
        return False
    if channel_for(current) == "main" and channel_for(target) != "main":
        raise UpgradeError("禁止正式版轉為測試版")
    for name in UNIT_FILES:
        existing = read(units / name)[0]
        if existing != candidate["systemd/" + name]:
            raise UpgradeError("systemd 規格有變，需人工遷移；保留原服務")
    # Refuse a replaced or customized launcher. Never overwrite arbitrary boos.
    old_launcher = read(opt / "boos-ddns.sh")[0]
    if read(bin_path)[0] != old_launcher:
        raise UpgradeError("管理指令已被修改；保留現有檔案")
    replacements = [
        (opt / "ddns.py", candidate["ddns.py"], 0o644),
        (opt / "upgrade.py", candidate["upgrade.py"], 0o644),
        (opt / "boos-ddns.sh", candidate["boos-ddns.sh"], 0o755),
        (bin_path, candidate["boos-ddns.sh"], 0o755),
        (opt / "VERSION", candidate["VERSION"], 0o644),
    ]
    before = {path: read(path, allow_missing=path == opt / "upgrade.py") for path, _, _ in replacements}
    changed = []
    try:
        for path, content, mode in replacements:
            changed.append(path)
            writer(path, content, mode)
    except (OSError, UpgradeError):
        rollback_failure = False
        for path in reversed(changed):
            try:
                previous = before[path]
                if previous is None:
                    if path.exists():
                        path.unlink()
                else:
                    atomic_write(path, *previous)
            except OSError:
                rollback_failure = True
        if rollback_failure:
            raise UpgradeError("部分程式檔復原失敗，請人工檢查") from None
        raise UpgradeError("升級失敗，已還原原程式版本") from None
    return True


def main():
    if os.geteuid() != 0:
        print("非 root：略過程式版本自動升級。")
        return 0
    if len(sys.argv) > 2 or (len(sys.argv) == 2 and sys.argv[1] != "--local"):
        print("Usage: python3 upgrade.py [--local]")
        return 1
    try:
        trusted_dir(OPT)
        version = read_installed(OPT / "VERSION")[0].decode("ascii").strip()
        print("檢查程式版本：v" + version, flush=True)
        if len(sys.argv) == 2:
            candidate = local_candidate(Path(__file__).resolve().parent)
        else:
            candidate = github_candidate(version)
        if candidate is None:
            print("已是目前版本，繼續進入管理介面。")
            return 0
        with locked():
            changed = install_candidate(candidate)
        if changed:
            print("程式版本已升級至 v" + candidate["VERSION"].decode("ascii").strip() + "；原有 Token、設定及 Timer 保留。")
            # The caller re-execs the new launcher; no service restart.
            return 10
        print("已是目前版本，繼續進入管理介面。")
        return 0
    except (UpgradeError, OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        print("自動升級未完成：" + (str(exc) if isinstance(exc, UpgradeError) else "版本或安裝資料異常") + "；保留現有版本，繼續進入介面。")
        return 1


if __name__ == "__main__":
    sys.exit(main())
