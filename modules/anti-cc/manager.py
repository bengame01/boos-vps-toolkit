#!/usr/bin/env python3
"""BOOS ANTI-CC development preview: no host firewall mutations."""
import argparse
import copy
import fcntl
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile

VERSION = "1.0.0-dev.2"
TABLE = "boos_anti_cc_lab"
# Per source IP + destination port SYN packets, not HTTP requests.
LEVELS = {0: (0, 0), 1: (120, 240), 2: (60, 120), 3: (30, 60), 4: (15, 30)}
DEFAULT = {"level": 0, "ports": [], "whitelist": [], "blocked": [], "enabled": True}
PROTECTED = {22, 38443}  # default SSH and Socat pairing port; other admin ports must be excluded manually
MAX_HISTORY = 20
MAX_STATE = 1024 * 1024
DEFAULT_DIR = Path.home() / ".local/state/boos-anti-cc-dev"


def validate(raw):
    if type(raw) is not dict or set(raw) != set(DEFAULT):
        raise ValueError("配置欄位不正確")
    if type(raw["level"]) is not int or raw["level"] not in LEVELS or type(raw["enabled"]) is not bool:
        raise ValueError("防護等級或開關無效")
    ports = raw["ports"]
    if type(ports) is not list or len(ports) > 256 or any(type(p) is not int or p < 1 or p > 65535 or p in PROTECTED for p in ports):
        raise ValueError("端口無效、超過上限或屬保留管理端口")
    result = dict(level=raw["level"], enabled=raw["enabled"], ports=sorted(set(ports)))
    for key in ("whitelist", "blocked"):
        items = raw[key]
        if type(items) is not list or len(items) > 256 or any(type(x) is not str or "%" in x for x in items):
            raise ValueError("IP/CIDR 名單無效")
        nets = [ipaddress.ip_network(x, strict=False) for x in items]
        if any(n.prefixlen == 0 for n in nets):
            raise ValueError("禁止全網段 /0")
        if key == "blocked" and any(n.prefixlen != n.max_prefixlen for n in nets):
            raise ValueError("手動封鎖只接受單一 IP")
        result[key] = sorted(set(str(n) for n in nets))
    return result


def discover(output):
    """Only listeners whose owning process is unambiguously socat; exclude shared and admin ports."""
    owners = {}
    for line in output.splitlines():
        cols = line.split()
        if len(cols) < 4 or cols[0] != "LISTEN":
            continue
        # ss -H -ltnp: State Recv-Q Send-Q Local Peer Process
        m = re.search(r":([0-9]+)$", cols[3])
        if not m:
            continue
        port = int(m.group(1))
        names = set(re.findall(r'\("([^"]+)",pid=', line))
        owners.setdefault(port, set()).update(names or {"unknown"})
    return sorted(p for p, names in owners.items() if names == {"socat"} and p not in PROTECTED and 1 <= p <= 65535)


def read_listeners():
    try:
        proc = subprocess.run(["ss", "-H", "-ltnp"], capture_output=True, text=True, timeout=5, check=True)
        return discover(proc.stdout), "只識別 ss 已核實的 Socat TCP 監聽；缺權限可能漏報"
    except (OSError, subprocess.SubprocessError):
        return [], "ss 不可用；未能識別端口"


def render(raw):
    c = validate(raw)
    lines = [f"table inet {TABLE} {{"]
    for family, kind in ((4, "ipv4_addr"), (6, "ipv6_addr")):
        for key, label in (("whitelist", "allow"), ("blocked", "deny")):
            entries = [str(n) for n in ipaddress.collapse_addresses(ipaddress.ip_network(n) for n in c[key] if ipaddress.ip_network(n).version == family)]
            if entries:
                lines.append(f"  set {label}{family} {{ type {kind}; flags interval; elements = {{ {', '.join(entries)} }}; }}")
        if c["enabled"] and c["level"] > 0 and c["ports"]:
            lines.append(f"  set meter{family} {{ type {kind} . inet_service; flags dynamic,timeout; timeout 60s; size 4096; }}")
    lines.extend(["  chain input {", "    type filter hook input priority 10; policy accept;"])
    if c["enabled"] and c["ports"]:
        ports = "{ " + ", ".join(map(str, c["ports"])) + " }"
        lines.extend(["    iifname \"lo\" return", "    ct state established,related return",
                      f"    tcp dport {ports} tcp flags & (fin|syn|rst|ack) == syn jump protected",
                      "  }", "  chain protected {", "    counter comment \"BOOS observed TCP SYN\""])
        for family, expr in ((4, "ip"), (6, "ip6")):
            if any(ipaddress.ip_network(x).version == family for x in c["whitelist"]):
                lines.append(f"    {expr} saddr @allow{family} counter return")
        if c["level"] > 0:
            rate, burst = LEVELS[c["level"]]
            for family, expr in ((4, "ip"), (6, "ip6")):
                if any(ipaddress.ip_network(x).version == family for x in c["blocked"]):
                    lines.append(f"    {expr} saddr @deny{family} counter drop")
                lines.append(f"    meta nfproto ipv{family} update @meter{family} {{ {expr} saddr . tcp dport limit rate over {rate}/second burst {burst} packets }} counter drop")
    lines += ["  }", "}"]
    return "\n".join(lines) + "\n"


def secure_dir(path, create=False):
    path = path.absolute()
    if ".." in path.parts:
        raise ValueError("配置路徑禁止 ..")
    # Do not follow symlinks or use arbitrary shared state. Sticky parent (e.g. /tmp)
    # is allowed for isolated tests; the leaf must always be private.
    for p in reversed([path, *path.parents]):
        if not p.exists() and not p.is_symlink():
            if not create:
                return False
            p.mkdir(mode=0o700)
        st = p.lstat()
        if not stat.S_ISDIR(st.st_mode):
            raise ValueError("不安全配置路徑")
        if p == path:
            if st.st_uid != os.geteuid() or st.st_mode & 0o077:
                raise ValueError("配置目錄必須屬於當前用戶且權限 0700")
        elif st.st_uid not in (0, os.geteuid()) or (st.st_mode & 0o022 and not st.st_mode & stat.S_ISVTX):
            raise ValueError("不安全的上級目錄")
    return True


def load_state(path):
    if not secure_dir(path):
        return {"config": copy.deepcopy(DEFAULT), "history": []}
    f = path / "state.json"
    if not f.exists() and not f.is_symlink():
        return {"config": copy.deepcopy(DEFAULT), "history": []}
    fd = os.open(f, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "r") as stream:
        st = os.fstat(stream.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_uid != os.geteuid() or st.st_mode & 0o077 or st.st_size > MAX_STATE:
            raise ValueError("配置檔案權限或大小不安全")
        data = json.load(stream)
    if type(data) is not dict or set(data) != {"config", "history"} or type(data["history"]) is not list or len(data["history"]) > MAX_HISTORY:
        raise ValueError("備份資料格式不正確")
    return {"config": validate(data["config"]), "history": [validate(x) for x in data["history"]]}


def change(path, transform=None, rollback=False):
    secure_dir(path, create=True)
    fd = os.open(path / "lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    with os.fdopen(fd, "r+") as lock:
        st = os.fstat(lock.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_uid != os.geteuid() or st.st_mode & 0o077:
            raise ValueError("不安全鎖檔")
        fcntl.flock(lock, fcntl.LOCK_EX)
        data = load_state(path)
        old = copy.deepcopy(data["config"])
        if rollback:
            if not data["history"]:
                raise ValueError("沒有可還原備份")
            data["config"] = data["history"].pop()
        else:
            candidate = validate(transform(copy.deepcopy(old)))
            # Manual backup uses identity transform, so same version can be saved deliberately.
            data["history"] = (data["history"] + [old])[-MAX_HISTORY:]
            data["config"] = candidate
        payload = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
        if len(payload.encode()) > MAX_STATE:
            raise ValueError("備份超出容量")
        fd, name = tempfile.mkstemp(prefix=".state-", dir=path)
        try:
            with os.fdopen(fd, "w") as tmp:
                tmp.write(payload)
                tmp.flush()
                os.fsync(tmp.fileno())
            os.replace(name, path / "state.json")
            dirfd = os.open(path, os.O_DIRECTORY | os.O_RDONLY)
            try:
                os.fsync(dirfd)
            finally:
                os.close(dirfd)
        finally:
            if os.path.exists(name):
                os.unlink(name)
    return data["config"]


def lab_check(config):
    # New disposable network namespace only, no host rules, no route/peer setup.
    # No fallback to host execution even on failure.
    for cmd in ("unshare", "nft"):
        if not shutil.which(cmd):
            raise ValueError(f"{cmd} 未安裝：隔離核心驗證未執行")
    script = render(config)
    code = 'set -e; nft -c -f /dev/stdin'
    # Check only, no nft apply in dev.1.
    subprocess.run(["unshare", "--net", "--", "/bin/sh", "-c", code], input=script, text=True, check=True, timeout=15)
    print("隔離 namespace nft -c 驗證通過；未套用規則")


def status(config):
    print(f"BOOS ANTI-CC v{VERSION} | DRY RUN | LEVEL {config['level']} | {'預覽啟用' if config['enabled'] else '預覽停止'}")
    ports, note = read_listeners()
    print("Socat 候選端口:", ", ".join(map(str, ports)) or "無／未核實", "|", note)
    print("選定 TCP 端口:", ", ".join(map(str, config["ports"])) or "無")
    print("白名單:", len(config["whitelist"]), "| 封鎖清單:", len(config["blocked"]))
    print("正式防火牆未操作；目前只讀取監聽資訊，非持續防護。")


def stats():
    try:
        lines = Path("/proc/net/netstat").read_text().splitlines()
        for a, b in zip(lines, lines[1:]):
            if a.startswith("TcpExt:") and b.startswith("TcpExt:"):
                fields = dict(zip(a.split()[1:], b.split()[1:]))
                print("主機自開機 TCP 累計:", " | ".join(f"{k}={fields.get(k, 'NA')}" for k in ("SyncookiesSent", "ListenOverflows", "ListenDrops", "TCPReqQFullDrop")))
                break
    except OSError:
        print("主機 TCP 統計未能讀取")
    try:
        p = subprocess.run(["systemctl", "is-active", "fail2ban.service"], text=True, capture_output=True, timeout=3)
        print("Fail2ban:", p.stdout.strip() or "未核實", "（只讀、不替換）")
    except (OSError, subprocess.SubprocessError):
        print("Fail2ban: 未核實")
    print("此等數值不是攻擊證據；持續監測須另行啟動，永不自動封鎖。")


def menu(path):
    while True:
        c = load_state(path)["config"]
        print(f"\nBOOS ANTI-CC v{VERSION} | LEVEL {c['level']} | DRY RUN")
        print("1 狀態及監測快照\n2 隔離 nft 語法檢查\n3 設定防護級別\n4 Socat 端口識別／選定\n5 IP 白名單\n6 手動封鎖／解除\n7 TCP 統計\n8 備份／回滾\n9 預覽啟用／停止\n10 顯示 nft 規則\n11 智能監測快照（5 秒）\n12 持續監測測試（60 秒）\n0 返回")
        try:
            choice = input("選項：").strip()
            if choice == "0": return
            if choice == "1": status(c); stats()
            elif choice == "2": lab_check(c)
            elif choice == "3":
                level = int(input("LEVEL 0–4（只改本機預覽）："))
                if level == 4 and input("LEVEL 4 高誤傷風險，輸入 PREVIEW：") != "PREVIEW": continue
                change(path, lambda old: dict(old, level=level))
            elif choice == "4":
                ports, note = read_listeners()
                print("候選:", ports, note, "；確認非 SSH／管理／配對端口。")
                value = input("輸入核實端口（逗號分隔；空白清空）：").strip()
                selected = [int(p) for p in value.split(",")] if value else []
                if not set(selected) <= set(ports): raise ValueError("未核實 Socat 監聽，拒絕選取")
                change(path, lambda old: dict(old, ports=selected))
            elif choice in ("5", "6"):
                key = "whitelist" if choice == "5" else "blocked"
                print(c[key])
                operation = input("add/remove/clear：").strip()
                if operation not in ("add", "remove", "clear"): continue
                value = str(ipaddress.ip_network(input("IP/CIDR：").strip(), strict=False)) if operation != "clear" else ""
                def edit(old):
                    values = old[key] + [value] if operation == "add" else [x for x in old[key] if x != value] if operation == "remove" else []
                    return dict(old, **{key: values})
                change(path, edit)
            elif choice == "7": stats()
            elif choice == "8":
                print("備份數：", len(load_state(path)["history"]))
                op = input("backup/rollback：")
                if op == "backup": change(path, lambda old: old)
                elif op == "rollback": change(path, rollback=True)
            elif choice == "9": change(path, lambda old: dict(old, enabled=not old["enabled"]))
            elif choice == "10": print(render(c))
            elif choice in ("11", "12"):
                monitor = Path(__file__).resolve().with_name("monitor.py")
                args = [sys.executable, "-B", str(monitor), "--interval", "5", "--seconds", "5"] if choice == "11" else [sys.executable, "-B", str(monitor), "--watch", "--interval", "15", "--seconds", "60"]
                subprocess.run(args, check=True, timeout=75)
            else: print("無效選項")
        except EOFError: return
        except (ValueError, OSError, subprocess.SubprocessError) as exc: print("未完成：", exc)


def main():
    parser = argparse.ArgumentParser(description="ANTI-CC dev.2：只讀／配置預覽，禁止正式防火牆操作")
    parser.add_argument("--state-dir", type=Path, default=DEFAULT_DIR)
    parser.add_argument("action", nargs="?", choices=("status", "menu", "dry-run", "lab-check", "stats", "version"), default="menu")
    args = parser.parse_args()
    if args.action == "version": print(VERSION); return
    c = load_state(args.state_dir)["config"]
    if args.action == "menu" and sys.stdin.isatty(): menu(args.state_dir)
    elif args.action == "dry-run": print(render(c), end="")
    elif args.action == "lab-check": lab_check(c)
    elif args.action == "stats": stats()
    else: status(c)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        print("BLOCK:", exc, file=sys.stderr)
        sys.exit(2)
