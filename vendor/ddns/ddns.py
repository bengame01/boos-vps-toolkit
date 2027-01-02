#!/usr/bin/env python3
"""BOOS DDNS Manager v1.0.0-dev.2 — no third-party Python modules."""
import argparse
import contextlib
import fcntl
import getpass
import http.client
import ipaddress
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
from urllib.parse import urlencode

VERSION = "1.0.0-dev.2"
CONFIG = Path("/etc/boos-ddns-manager/config.json")
LOCK = Path("/run/lock/boos-ddns-manager.lock")
UNIT = "boos-ddns-manager"
LEGACY = (
    "/etc/bens-hkt-ddns", "/opt/boos-ddns", "/etc/boos-ddns.env",
    "/etc/boos-ddns", "/usr/local/bin/boos-ddns.sh",
    "/etc/ddclient.conf", "/etc/ddclient", "/etc/inadyn.conf",
    "/etc/duckdns", "/etc/cloudflare-ddns",
)
PATTERN = re.compile(r"ddns|ddclient|inadyn|duckdns|dynamic[-_]?dns", re.I)
ID = re.compile(r"[0-9a-f]{32}", re.I)
MODES = {"v4": ("A",), "v6": ("AAAA",), "dual": ("A", "AAAA")}
DEFAULT = {"schema": 1, "mode": "dual", "ipv6_interface": "", "records": []}


class SafeError(Exception):
    """Messages are intentionally free of credentials and raw API responses."""


def run_cmd(args, timeout=15):
    try:
        p = subprocess.run(args, text=True, capture_output=True, timeout=timeout,
                           check=False)
    except (OSError, subprocess.TimeoutExpired):
        raise SafeError(f"{args[0]} 無法執行或超時") from None
    if p.returncode:
        raise SafeError(f"{args[0]} 執行失敗")
    return p.stdout


def legacy_findings():
    findings = [p for p in LEGACY if os.path.lexists(p)]
    # Unknown or inaccessible service inventory means writes must be blocked.
    for cmd in (["systemctl", "list-unit-files", "--no-legend", "--no-pager"],
                ["systemctl", "list-units", "--all", "--no-legend", "--no-pager"]):
        try:
            for line in run_cmd(cmd).splitlines():
                fields = line.strip().split()
                if fields:
                    name = fields[1] if fields[0] == "●" and len(fields) > 1 else fields[0]
                    if PATTERN.search(name) and name not in (UNIT + ".service", UNIT + ".timer"):
                        findings.append("other DDNS unit: " + name)
        except SafeError:
            findings.append("systemd inventory unavailable")
    # Examine common scheduled jobs, never print their content.
    paths = [Path("/etc/crontab")]
    for directory in ("/etc/cron.d", "/etc/cron.hourly", "/etc/cron.daily",
                      "/etc/cron.weekly", "/etc/cron.monthly", "/var/spool/cron",
                      "/var/spool/cron/crontabs"):
        try:
            paths.extend(Path(directory).iterdir())
        except FileNotFoundError:
            pass
        except OSError:
            findings.append("cron inventory unavailable: " + directory)
    for path in paths:
        try:
            if path.is_file():
                if PATTERN.search(path.name) or any(
                    PATTERN.search(line) for line in path.read_text(errors="replace").splitlines()
                    if line.strip() and not line.lstrip().startswith("#")
                ):
                    findings.append("possible DDNS cron: " + str(path))
        except OSError:
            findings.append("cannot inspect cron: " + str(path))
    # Detect common DDNS executables/scripts even if started outside systemd.
    # Inspect only argv paths, never log argv or secret values.
    try:
        processes = list(Path("/proc").iterdir())
    except OSError:
        findings.append("process inventory unavailable")
        processes = []
    for proc in processes:
        if not proc.name.isdigit() or int(proc.name) == os.getpid():
            continue
        try:
            args = (proc / "cmdline").read_bytes().split(b"\0")
        except (FileNotFoundError, ProcessLookupError, PermissionError, OSError):
            continue
        for raw in args[:4]:
            arg = os.fsdecode(raw)
            if arg.startswith("-") or "\n" in arg or len(arg) > 512:
                continue
            if arg in ("/usr/local/bin/boos-ddns", "/opt/boos-ddns-manager/boos-ddns.sh",
                       "/opt/boos-ddns-manager/ddns.py") or arg.endswith("/boos-ddns-manager.timer"):
                continue
            base = os.path.basename(arg)
            if base in ("boos-ddns", "ddns.py", "ddns-update.sh", "ddclient", "inadyn", "ddns-go") or any(
                arg.startswith(p + "/") for p in LEGACY
            ):
                findings.append("possible legacy DDNS process PID " + proc.name)
                break
    return sorted(set(findings))


def guard():
    findings = legacy_findings()
    if findings:
        for f in findings:
            print("BLOCK:", f, file=sys.stderr)
        raise SafeError("舊版或未知 DDNS 須先人工核實；不接管、不寫入 DNS")


def valid_ip(value, version):
    try:
        ip = ipaddress.ip_address(value)
    except (ValueError, TypeError):
        raise SafeError("無效 IP") from None
    if ip.version != version or not ip.is_global or ip.is_multicast or ip.is_reserved or getattr(ip, "scope_id", None):
        raise SafeError("不是可用公網 IP")
    return str(ip)


def echo_ip(url, version, interface=""):
    args = ["curl", "-q", "--noproxy", "*", "--proto", "=https", "--fail",
            "--silent", "--show-error", "--connect-timeout", "5", "--max-time", "12",
            "--max-filesize", "256", "-4" if version == 4 else "-6"]
    if interface:
        args += ["--interface", interface]
    return valid_ip(run_cmd(args + [url], 15).strip(), version)


def ipv4():
    a = echo_ip("https://api.ipify.org", 4)
    b = echo_ip("https://checkip.amazonaws.com", 4)
    if a != b:
        raise SafeError("IPv4 來源不一致")
    return a


def stable_ipv6_candidates(interfaces, interface=""):
    found = set()
    for nic in interfaces:
        if interface and nic.get("ifname") != interface:
            continue
        for addr in nic.get("addr_info", []):
            if addr.get("family") != "inet6" or addr.get("scope") != "global":
                continue
            bad = ("temporary", "secondary", "deprecated", "tentative", "dadfailed",
                   "optimistic")
            if any(addr.get(k) for k in bad) or set(addr.get("flags", [])) & set(bad):
                continue
            if addr.get("preferred_life_time") in (0, "0", "0sec"):
                continue
            try:
                found.add(valid_ip(addr.get("local"), 6))
            except SafeError:
                pass
    return sorted(found)


def ipv6(interface=""):
    try:
        interfaces = json.loads(run_cmd(["ip", "-j", "-6", "addr", "show", "scope", "global"]))
        candidates = stable_ipv6_candidates(interfaces, interface)
    except (ValueError, TypeError, AttributeError):
        raise SafeError("無法分析 IPv6 網卡") from None
    if len(candidates) != 1:
        raise SafeError("找不到唯一穩定全球 IPv6；保留 AAAA（可指定網卡）")
    addr = candidates[0]
    if echo_ip("https://api64.ipify.org", 6, addr) != addr:
        raise SafeError("IPv6 出口與本機穩定地址不一致")
    return addr


def normalize_name(value):
    try:
        name = value.rstrip(".").encode("idna").decode("ascii").lower()
    except (UnicodeError, AttributeError):
        raise SafeError("無效域名") from None
    if len(name) > 253 or len(name.split(".")) < 2 or any(
        not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
        for label in name.split(".")
    ):
        raise SafeError("無效域名（不支援萬用字元）")
    return name


def check_id(value):
    if not isinstance(value, str) or not ID.fullmatch(value):
        raise SafeError("Zone ID 或 Record ID 無效")
    return value.lower()


def check_token(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{20,256}", value):
        raise SafeError("API Token 格式無效")
    return value


def cf(token, method, path, payload=None):
    # Direct verified TLS connection. No redirects and no environment proxy.
    conn = http.client.HTTPSConnection("api.cloudflare.com", timeout=15)
    headers = {"Authorization": "Bearer " + check_token(token), "Content-Type": "application/json"}
    try:
        conn.request(method, "/client/v4" + path,
                     body=json.dumps(payload) if payload is not None else None, headers=headers)
        response = conn.getresponse()
        if not 200 <= response.status < 300:
            raise SafeError(f"Cloudflare HTTP {response.status}")
        body = response.read(1024 * 1024 + 1)
        if len(body) > 1024 * 1024:
            raise SafeError("Cloudflare 回應過大")
        data = json.loads(body)
        if not isinstance(data, dict) or data.get("success") is not True:
            raise SafeError("Cloudflare API 拒絕請求")
        return data
    except (OSError, http.client.HTTPException, ValueError):
        raise SafeError("Cloudflare 連線或回應失敗") from None
    finally:
        conn.close()


def unique_record(zone, token, name, kind, api=cf):
    query = urlencode({"name": name, "type": kind, "per_page": "100", "page": "1"})
    data = api(token, "GET", f"/zones/{zone}/dns_records?{query}")
    records = data.get("result")
    info = data.get("result_info", {})
    if not isinstance(records, list) or len(records) != 1 or info.get("total_pages", 1) > 1 or info.get("total_count", 1) != 1:
        raise SafeError("找不到唯一現有 DNS 記錄，保留原狀")
    r = records[0]
    if not isinstance(r, dict) or normalize_name(r.get("name")) != name or r.get("type") != kind:
        raise SafeError("DNS 記錄與設定不符")
    check_id(r.get("id"))
    return r


def validate(config):
    if not isinstance(config, dict) or config.get("schema") != 1 or config.get("mode") not in MODES:
        raise SafeError("設定版本或模式錯誤")
    interface = config.get("ipv6_interface", "")
    if not isinstance(interface, str) or (interface and not re.fullmatch(r"[A-Za-z0-9_.:-]{1,15}", interface)):
        raise SafeError("IPv6 網卡名稱無效")
    records = config.get("records")
    if not isinstance(records, list) or len(records) > 50:
        raise SafeError("記錄設定錯誤（上限 50）")
    seen_names, seen_ids = set(), set()
    for r in records:
        if not isinstance(r, dict) or r.get("type") not in MODES[config["mode"]]:
            raise SafeError("記錄類型不符合 IP 模式")
        if normalize_name(r.get("name")) != r["name"]:
            raise SafeError("域名未正規化")
        zone, rid = check_id(r.get("zone")), check_id(r.get("id"))
        if zone != r["zone"] or rid != r["id"]:
            raise SafeError("ID 未正規化")
        check_token(r.get("token"))
        key = (zone, r["name"], r["type"])
        idkey = (zone, rid)
        if key in seen_names or idkey in seen_ids:
            raise SafeError("重複 DNS 記錄")
        seen_names.add(key)
        seen_ids.add(idkey)
    return config


def secure_config(path):
    d = path.parent.lstat()
    if not stat.S_ISDIR(d.st_mode) or d.st_uid != 0 or d.st_mode & 0o077:
        raise SafeError("設定目錄必須由 root 擁有且權限 0700")
    f = path.lstat()
    if not stat.S_ISREG(f.st_mode) or f.st_uid != 0 or f.st_mode & 0o077:
        raise SafeError("設定檔必須由 root 擁有且權限 0600")


def load_config():
    secure_config(CONFIG)
    with CONFIG.open(encoding="utf-8") as f:
        return validate(json.load(f))


def save_config(config):
    validate(config)
    secure_config(CONFIG)
    fd, name = tempfile.mkstemp(prefix=".config-", dir=CONFIG.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(config, f, ensure_ascii=False, indent=2)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(name, CONFIG)
    finally:
        if os.path.lexists(name):
            os.unlink(name)


@contextlib.contextmanager
def locked():
    fd = os.open(LOCK, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid != 0 or st.st_mode & 0o077:
            raise SafeError("鎖檔權限不安全")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SafeError("另一個 DDNS 工作正在執行") from None
        yield
    finally:
        os.close(fd)


def process(config, apply=False, api=cf, detect4=ipv4, detect6=ipv6):
    validate(config)
    ips = {}
    failures = 0
    for kind in {r["type"] for r in config["records"]}:
        try:
            ips[kind] = detect4() if kind == "A" else detect6(config.get("ipv6_interface", ""))
            print(f"{kind} 公網 IP: {ips[kind]}")
        except SafeError as e:
            print(f"WARN {kind}: {e}; 保留原記錄")
    for r in config["records"]:
        label = f"{r['name']} {r['type']}"
        if r["type"] not in ips:
            failures += 1
            continue
        try:
            record = unique_record(r["zone"], r["token"], r["name"], r["type"], api)
            if record["id"].lower() != r["id"]:
                raise SafeError("Record ID 已改變")
            target = ips[r["type"]]
            try:
                current = str(ipaddress.ip_address(record.get("content")))
            except ValueError:
                raise SafeError("現有 IP 格式錯誤") from None
            if current == target:
                print("UNCHANGED:", label)
                continue
            print(("UPDATE:" if apply else "DRY RUN:"), label, current, "->", target)
            if apply:
                out = api(r["token"], "PATCH", f"/zones/{r['zone']}/dns_records/{r['id']}",
                          {"content": target}).get("result")
                if not isinstance(out, dict) or out.get("id") != r["id"] or str(ipaddress.ip_address(out.get("content"))) != target:
                    raise SafeError("更新結果未確認，請檢查 Cloudflare")
                print("UPDATED:", label)
        except (SafeError, ValueError, TypeError) as e:
            print("ERROR:", label, str(e) if isinstance(e, SafeError) else "API 回應格式異常")
            failures += 1
    print("完成：", "允許更新" if apply else "Dry Run（未寫 DNS）", f"失敗 {failures}")
    return 1 if failures else 0


def add(config, args):
    name = normalize_name(args.name)
    zone = check_id(args.zone)
    mode = args.mode or config["mode"]
    if not sys.stdin.isatty() or not sys.stderr.isatty():
        raise SafeError("需要互動終端以安全輸入 Token")
    token = check_token(getpass.getpass("Cloudflare API Token（不顯示）: "))
    new = []
    for kind in MODES[mode]:
        if kind not in MODES[config["mode"]]:
            raise SafeError("與全域 IP 模式不符")
        r = unique_record(zone, token, name, kind)
        new.append({"name": name, "zone": zone, "type": kind, "id": check_id(r["id"]), "token": token})
        print(f"已確認 {name} {kind}；proxied={r.get('proxied')}（保留）")
    config["records"].extend(new)
    validate(config)
    preview = dict(config, records=new)
    if process(preview):
        raise SafeError("新記錄 Dry Run 未通過，不儲存設定")
    if input("輸入 yes 儲存設定並允許 timer 自動更新: ").strip() == "yes":
        save_config(config)
        print("已儲存；已啟用的 timer 可能於下次週期更新。")
    else:
        print("已取消")


def cli():
    p = argparse.ArgumentParser(description="BOOS DDNS Manager " + VERSION)
    p.add_argument("--version", action="version", version=VERSION)
    sub = p.add_subparsers(dest="cmd", required=True)
    for cmd in ("preflight", "list", "dry-run", "update", "status", "logs"):
        sub.add_parser(cmd)
    a = sub.add_parser("add")
    a.add_argument("name")
    a.add_argument("zone")
    a.add_argument("--mode", choices=MODES)
    r = sub.add_parser("remove")
    r.add_argument("name")
    r.add_argument("type", choices=("A", "AAAA"))
    s = sub.add_parser("ipv6-interface")
    s.add_argument("interface", help="空字串表示所有網卡")
    args = p.parse_args()
    try:
        if args.cmd == "preflight":
            findings = legacy_findings()
            for f in findings:
                print("BLOCK:", f)
            print("唯讀：", "需要人工核實" if findings else "未發現已知衝突")
            return 2 if findings else 0
        if args.cmd in ("status", "logs"):
            cmd = ["systemctl", "list-timers", UNIT + ".timer", "--all", "--no-pager"] if args.cmd == "status" else ["journalctl", "-u", UNIT + ".service", "-n", "80", "--no-pager"]
            print(run_cmd(cmd), end="")
            return 0
        if os.geteuid() != 0:
            raise SafeError("請用 sudo 或 root 執行")
        if args.cmd == "list":
            for r in load_config()["records"]:
                print(r["name"], r["type"], r["id"])
            return 0
        if args.cmd == "dry-run":
            for f in legacy_findings():
                print("WARN: 正式更新將被阻止:", f)
            return process(load_config())
        with locked():
            config = load_config()
            if args.cmd in ("update", "add"):
                guard()
            if args.cmd == "update":
                return process(config, apply=True)
            if args.cmd == "add":
                add(config, args)
            elif args.cmd == "remove":
                name = normalize_name(args.name)
                keep = [r for r in config["records"] if (r["name"], r["type"]) != (name, args.type)]
                if len(keep) == len(config["records"]):
                    raise SafeError("設定不存在")
                if input("輸入 yes 移除設定（保留 Cloudflare DNS）: ").strip() == "yes":
                    config["records"] = keep
                    save_config(config)
            elif args.cmd == "ipv6-interface":
                config["ipv6_interface"] = args.interface
                save_config(config)
        return 0
    except (SafeError, OSError, ValueError, KeyError, TypeError, EOFError, KeyboardInterrupt) as e:
        print("ERROR:", str(e) if isinstance(e, SafeError) else "操作失敗或設定不可讀；未輸出憑證", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(cli())
