#!/usr/bin/env python3
"""ANTI-CC-02: bounded dual-stack packet checks inside disposable network namespaces."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import select
import shutil
import socket
import subprocess
import sys
import threading

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("anti_cc_manager", HERE / "manager.py")
manager = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(manager)
SERVER = ("192.0.2.1", "2001:db8:ac02::1")
CLIENT = ("192.0.2.2", "2001:db8:ac02::2")
PORT, CONTROL = 25445, 25446
TIMEOUT = 8
TOOLS = ("ip", "nft", "unshare", "nsenter")
ENV = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LANG": "C", "LC_ALL": "C"}


def nsid(pid="self"):
    st = os.stat(f"/proc/{pid}/ns/net")
    return (st.st_dev, st.st_ino)


def run(args, data=None, check=True, timeout=TIMEOUT):
    result = subprocess.run(args, input=data, text=True, capture_output=True,
                            timeout=timeout, env=ENV)
    if check and result.returncode != 0:
        raise RuntimeError(f"{args[0]} failed ({result.returncode}): {result.stderr.strip()[:500]}")
    return result


def links(prefix=()):
    return {x["ifname"] for x in json.loads(run([*prefix, "ip", "-j", "link", "show"]).stdout)}


def isolated(parent, expected, prefix=()):
    if nsid() == parent:
        raise RuntimeError("namespace guard: still in original network namespace")
    if links(prefix) != set(expected):
        raise RuntimeError("namespace guard: unexpected interface")
    for family in ("-4", "-6"):
        data = json.loads(run([*prefix, "ip", family, "-j", "route", "show", "default"]).stdout)
        if data:
            raise RuntimeError("namespace guard: default route present")


def config(level, blocked=(), whitelist=(), enabled=True):
    return dict(manager.DEFAULT, level=level, ports=[PORT],
                blocked=list(blocked), whitelist=list(whitelist), enabled=enabled)


def transaction(c, exists):
    return (f"delete table inet {manager.TABLE}\n" if exists else "") + manager.render(c)


def apply(c, exists):
    rules = transaction(c, exists)
    run(["nft", "-c", "-f", "-"], rules)
    run(["nft", "-f", "-"], rules)


def drop_count(payload):
    count = 0
    for obj in payload.get("nftables", []):
        expr = obj.get("rule", {}).get("expr", [])
        if any("drop" in e for e in expr):
            count += sum(e["counter"].get("packets", 0) for e in expr if "counter" in e)
    return count


def counters():
    result = run(["nft", "-j", "list", "chain", "inet", manager.TABLE, "protected"])
    return drop_count(json.loads(result.stdout))


class Echo:
    def __init__(self):
        self.sockets = []
        self.threads = []
        self.stop = threading.Event()

    def __enter__(self):
        try:
            for addr in SERVER:
                for port in (PORT, CONTROL):
                    sock = socket.socket(socket.AF_INET6 if ":" in addr else socket.AF_INET, socket.SOCK_STREAM)
                    self.sockets.append(sock)
                    if ":" in addr:
                        sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
                    sock.bind((addr, port))
                    sock.listen(8)
                    sock.settimeout(.2)
                    t = threading.Thread(target=self.serve, args=(sock,), daemon=True)
                    self.threads.append(t)
                    t.start()
            return self
        except BaseException:
            self.__exit__(None, None, None)
            raise

    def serve(self, sock):
        while not self.stop.is_set():
            try:
                conn, _ = sock.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            with conn:
                conn.settimeout(.5)
                try:
                    data = conn.recv(16)
                    if data == b"BOOS":
                        conn.sendall(data)
                except OSError:
                    pass

    def __exit__(self, *_):
        self.stop.set()
        for sock in self.sockets:
            sock.close()
        for t in self.threads:
            t.join(1)


# Fixed literal addresses and ports; no external target parameter.
PROBE = """import socket,sys
addr=sys.argv[1]; port=int(sys.argv[2])
s=socket.socket(socket.AF_INET6 if ':' in addr else socket.AF_INET,socket.SOCK_STREAM)
s.settimeout(.7)
try:
    s.connect((addr,port))
except socket.timeout:
    sys.exit(10)
except OSError as e:
    print(e,file=sys.stderr); sys.exit(11)
try:
    s.sendall(b'BOOS')
    if s.recv(4)!=b'BOOS': sys.exit(12)
except OSError as e:
    print(e,file=sys.stderr); sys.exit(13)
finally:
    s.close()
"""


def probe(prefix, addr, port, allowed):
    result = run([*prefix, sys.executable, "-B", "-I", "-c", PROBE, addr, str(port)], check=False, timeout=3)
    expected = 0 if allowed else 10
    if result.returncode != expected:
        raise RuntimeError(f"probe {addr}:{port}: expected {expected}, got {result.returncode}: {result.stderr[:200]}")


def pair(prefix, port, allowed):
    for addr in SERVER:
        probe(prefix, addr, port, allowed)


def inner(parent):
    if nsid(os.getppid()) != parent:
        raise RuntimeError("namespace guard: parent identity mismatch")
    isolated(parent, {"lo"})
    outer = nsid()
    # No named namespace mounts or persistent configuration. Peer lifetime is the pipe.
    peer = subprocess.Popen(["unshare", "--net", "--", sys.executable, "-B", "-I", "-c",
                             "import sys; print('READY',flush=True); sys.stdin.buffer.read(1)"],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            env=ENV)
    exists = False
    try:
        if not select.select([peer.stdout], [], [], 5)[0] or peer.stdout.readline() != b"READY\n":
            raise RuntimeError("peer namespace could not start")
        peer_id = nsid(peer.pid)
        if peer_id in (parent, outer):
            raise RuntimeError("peer namespace guard")
        prefix = ["nsenter", "--target", str(peer.pid), "--net", "--"]
        isolated(parent, {"lo"}, prefix)
        run(["ip", "link", "add", "ac02a", "type", "veth", "peer", "name", "ac02b"])
        run(["ip", "link", "set", "ac02b", "netns", str(peer.pid)])
        for pfx, iface, addresses in (([], "ac02a", SERVER), (prefix, "ac02b", CLIENT)):
            run([*pfx, "ip", "link", "set", "lo", "up"])
            run([*pfx, "ip", "link", "set", iface, "up"])
            run([*pfx, "ip", "-4", "addr", "add", addresses[0]+"/30", "dev", iface])
            run([*pfx, "ip", "-6", "addr", "add", addresses[1]+"/64", "dev", iface, "nodad"])
        isolated(parent, {"lo", "ac02a"})
        isolated(parent, {"lo", "ac02b"}, prefix)
        with Echo():
            pair(prefix, PORT, True)
            pair(prefix, CONTROL, True)
            print("PASS baseline IPv4/IPv6 echo", flush=True)
            for level in range(5):
                c = config(level, blocked=CLIENT)
                run(["nft", "-c", "-f", "-"], manager.render(c))
                print(f"PASS LEVEL {level} nft -c", flush=True)
            apply(config(0, blocked=CLIENT), exists)
            exists = True
            pair(prefix, PORT, True)
            print("PASS LEVEL 0 ignores blocklist IPv4/IPv6", flush=True)
            for level in range(1, 5):
                apply(config(level), exists)
                pair(prefix, PORT, True)
                print(f"PASS LEVEL {level} normal connections IPv4/IPv6", flush=True)
            apply(config(2, blocked=CLIENT), exists)
            before = counters()
            pair(prefix, PORT, False)
            if counters() < before + 2:
                raise RuntimeError("drop counters did not confirm both blocked probes")
            pair(prefix, CONTROL, True)
            print("PASS blocklist, drop counters and unselected port IPv4/IPv6", flush=True)
            apply(config(2, blocked=CLIENT, whitelist=CLIENT), exists)
            pair(prefix, PORT, True)
            print("PASS whitelist overrides blocklist IPv4/IPv6", flush=True)
            apply(config(4, blocked=CLIENT, enabled=False), exists)
            pair(prefix, PORT, True)
            print("PASS disabled IPv4/IPv6", flush=True)
            apply(config(0), exists)
            pair(prefix, PORT, True)
            print("PASS LEVEL 0 rollback IPv4/IPv6", flush=True)
        run(["nft", "delete", "table", "inet", manager.TABLE])
        exists = False
        tables = json.loads(run(["nft", "-j", "list", "tables"]).stdout)
        if any(x.get("table", {}).get("name") == manager.TABLE for x in tables["nftables"]):
            raise RuntimeError("temporary table remains")
        print("PASS isolated table removed", flush=True)
    finally:
        # Never try to clean host tables. Both anonymous namespaces die when subprocesses exit.
        if exists and nsid() == outer and outer != parent:
            try:
                run(["nft", "delete", "table", "inet", manager.TABLE])
            except Exception:
                pass
        if peer.stdin:
            peer.stdin.close()
        try:
            peer.wait(timeout=3)
        except subprocess.TimeoutExpired:
            peer.kill()
            peer.wait(timeout=3)
        if peer.stdout:
            peer.stdout.close()
    print("PASS_LAB: bounded dual-stack packet checks; no production deployment", flush=True)


def preflight():
    absent = [x for x in TOOLS if not shutil.which(x, path=ENV["PATH"])]
    if absent:
        print("BLOCK missing tools: " + ", ".join(absent))
        return False
    if os.geteuid() != 0:
        print("BLOCK root required on approved disposable test VPS")
        return False
    result = run(["unshare", "--net", "--", "true"], check=False)
    if result.returncode:
        print("BLOCK network namespace unavailable: " + result.stderr.strip()[:250])
        return False
    print("PASS_LOCAL_PREFLIGHT: tools and disposable network namespace available")
    return True


def main():
    parser = argparse.ArgumentParser(description="ANTI-CC-02 isolated test; no host firewall edits")
    parser.add_argument("--run-isolated", action="store_true")
    parser.add_argument("--inner", nargs=2, type=int, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.inner is not None:
        if args.run_isolated:
            return 2
        inner(tuple(args.inner))
        return 0
    if not preflight():
        return 2
    if not args.run_isolated:
        print("Preflight only. Run --run-isolated on an approved test VPS.")
        return 0
    parent = [str(x) for x in nsid()]
    result = subprocess.run(["unshare", "--net", "--", sys.executable, "-B", "-I", str(Path(__file__).resolve()),
                             "--inner", *parent], env=ENV, timeout=90)
    return result.returncode


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print("FAIL_OR_BLOCK:", exc, file=sys.stderr)
        raise SystemExit(2)
