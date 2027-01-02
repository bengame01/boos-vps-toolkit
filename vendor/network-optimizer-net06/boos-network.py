#!/usr/bin/env python3
"""NET-06 standalone prototype. No system settings or services are written."""
import net02, net03, net04, net05, net06
import argparse, datetime, hashlib, ipaddress, json, os, pathlib, re, shutil, socket, statistics, subprocess, sys, time

VERSION = "1.0.0-dev.6"
PROFILES = {
    "CMCC": {"asn":[9808,56040,58453,139080],"name":"中國移動","compare":["香港 CMI / HKT","日本候選線路"],"focus":"CMI、廣東出口、雙向路由及繁忙時段"},
    "CUCC": {"asn":[4837,9929,138421,10099],"name":"中國聯通","compare":["香港 4837","9929","日本候選線路"],"focus":"4837 / 9929 分開測試，不能單憑路由名稱判定"},
    "CTCC": {"asn":[4134,4809,23764],"name":"中國電信","compare":["Chinanet 163","CN2 / CTGNet","日本候選線路"],"focus":"163 / CN2 / CTGNet 雙向測量；GT/GIA 不由 ASN 單獨判定"},
    "CBN": {"asn":[146788,146838,131526,59084,131506],"name":"中國廣電","compare":["香港候選入口","本省出口","日本候選線路"],"focus":"固定寬頻和 5G 分開；共享無線網絡不代表同一核心網，先查 NAT/可達性"},
    "UNKNOWN": {"asn":[],"name":"未知／其他","compare":[],"focus":"手動確認實際客戶端電訊商，保留原設定"}
}
KEYS = ["net.ipv4.tcp_available_congestion_control","net.ipv4.tcp_congestion_control",
        "net.core.default_qdisc","net.ipv4.tcp_mtu_probing","net.ipv4.tcp_rmem",
        "net.ipv4.tcp_wmem","net.core.rmem_max","net.core.wmem_max",
        "net.ipv4.tcp_syncookies","net.ipv6.conf.all.disable_ipv6"]
CHANGE_KEYS = {"net.ipv4.tcp_congestion_control","net.core.default_qdisc","net.ipv4.tcp_mtu_probing"}

def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat()
def run(args, timeout=6):
    try:
        p=subprocess.run(args, capture_output=True, text=True, timeout=timeout, env={**os.environ,"LC_ALL":"C"}, check=False)
        return {"ok":p.returncode==0,"stdout":p.stdout.strip(),"returncode":p.returncode}
    except (OSError, subprocess.TimeoutExpired) as e:
        return {"ok":False,"error":type(e).__name__,"stdout":""}

def classify(asns):
    x=set(asns)
    matches={k for k,v in PROFILES.items() if x.intersection(v["asn"])}
    # Mixed or unmapped origin sets are ambiguous; never silently select.
    known=set(a for p in PROFILES.values() for a in p["asn"])
    result=next(iter(matches)) if len(matches)==1 and x<=known else "UNKNOWN"
    return {"profile":result,"origin_asns":sorted(x),"confidence":"origin-hint-only" if result!="UNKNOWN" else "unknown","note":"起源 ASN 不是實際 SIM/寬頻品牌或去回程路由"}

def from_prefix(ip, table):
    address=ipaddress.ip_address(ip)
    best=-1; candidates=set()
    for line in pathlib.Path(table).read_text().splitlines():
        line=line.partition("#")[0].strip()
        if not line: continue
        prefix,asn=line.split()
        network=ipaddress.ip_network(prefix,strict=True)
        n=int(asn.upper().removeprefix("AS"))
        if not 1<=n<=4294967295: raise ValueError("invalid ASN")
        if address.version==network.version and address in network:
            if network.prefixlen>best: best=network.prefixlen; candidates=set()
            if network.prefixlen==best: candidates.add(n)
    return classify(candidates)

def inventory():
    values={}
    for key in KEYS:
        try: values[key]=pathlib.Path("/proc/sys",*key.split(".")).read_text().strip()
        except OSError: values[key]=None
    routes={}; route_devices={}
    for family in (4,6):
        r=run(["ip",f"-{family}","route","show","default"])
        routes[str(family)]=len(r["stdout"].splitlines()) if r["ok"] else None
        route_devices[str(family)]=net06.route_devices(r)
    interfaces={}
    for p in pathlib.Path("/sys/class/net").glob("*"):
        try: interfaces[p.name]=int((p/"mtu").read_text())
        except (OSError,ValueError): pass
    q=run(["tc","qdisc","show"])
    # Qdisc type/interface only; no address or service config output.
    qdiscs=[line for line in q["stdout"].splitlines() if line.startswith("qdisc ")] if q["ok"] else None
    return {"timestamp":now(),"sysctl":values,"default_route_counts":routes,"default_route_devices":route_devices,"interface_mtu":interfaces,"qdiscs":qdiscs,
            "socat_manager_present":pathlib.Path("/usr/local/sbin/socat-manager-dual").exists(),
            "fail2ban_present":bool(shutil.which("fail2ban-client")),
            "dependencies":{x:bool(shutil.which(x)) for x in ("ip","tc","iperf3","tracepath","traceroute","ping")}}

def plan(inv, carrier):
    s=inv["sysctl"]; proposals={}
    if "bbr" in (s.get(KEYS[0]) or "").split() and s.get(KEYS[1]) not in (None,"bbr"):
        proposals[KEYS[1]]="bbr"
    topology=net06.topology(inv)
    if s.get(KEYS[2]) not in (None,"fq") and topology["safe_simple_default_paths"] and not net06.already(inv)["fq_actual_default_interface"]:
        proposals[KEYS[2]]="fq"
    if s.get(KEYS[3])=="0": proposals[KEYS[3]]="1"
    return {"mode":"DRY RUN ONLY","profile":carrier,"strategy":PROFILES[carrier],"before":{k:s[k] for k in proposals},
            "candidate":proposals,"qdisc_protection":topology,"already_configured":net06.already(inv),"requires":["確認測試 VPS 角色、qdisc/fq 支援、既有 sysctl ownership","單項 A/B：BBR、fq、MTU probing 分開比較","先保留 TCP autotuning；MTU/MSS/Buffer 沒有四網固定最佳值","MTU probing=1 只在 TCP 黑洞情況探測；不修改介面 MTU","網絡設定不影響電訊商 BGP 路線；既有連線不會因 default qdisc 自動替換"],
            "apply_supported":False}

def validate_snapshot(s):
    if set(s)!={"version","before","candidate"} or s["version"] not in ("1.0.0-dev.1", "1.0.0-dev.2", "1.0.0-dev.3", "1.0.0-dev.4", "1.0.0-dev.5", VERSION): raise ValueError("snapshot format")
    if set(s["before"])!=set(s["candidate"]) or not set(s["before"])<=CHANGE_KEYS: raise ValueError("unsafe snapshot keys")
    allowed={KEYS[1]:"bbr",KEYS[2]:"fq",KEYS[3]:"1"}
    for k,v in s["candidate"].items():
        if v!=allowed[k] or not isinstance(s["before"][k],str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}",s["before"][k]): raise ValueError("unsafe snapshot values")
    return s

def snapshot(p):
    return validate_snapshot({"version":VERSION,"before":p["before"],"candidate":p["candidate"]})
def rollback_preview(s,current):
    s=validate_snapshot(s)
    conflicts=[k for k,v in s["candidate"].items() if current.get(k)!=v]
    return {"mode":"SIMULATED rollback only","conflicts":conflicts,"restore":{} if conflicts else s["before"],"writes":0}

def write_new(path,data):
    # Only explicit user-chosen output; no overwrites, no symlink following.
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,"w") as f: json.dump(data,f,ensure_ascii=False,indent=2); f.write("\n")

def addresses(host, family, port):
    af=socket.AF_INET if family==4 else socket.AF_INET6
    return list(dict.fromkeys(r[4] for r in socket.getaddrinfo(host,port,af,socket.SOCK_STREAM)))

def probe(host,port,family,count):
    try: addr=addresses(host,family,port)[0]
    except (socket.gaierror,IndexError): return {"family":family,"state":"DNS/地址不可用","attempts":0}
    af=socket.AF_INET if family==4 else socket.AF_INET6
    samples=[]
    for i in range(count):
        start=time.monotonic()
        try:
            with socket.socket(af,socket.SOCK_STREAM) as s:
                s.settimeout(2);s.connect(addr)
            samples.append(round((time.monotonic()-start)*1000,2))
        except OSError: pass
        if i+1<count: time.sleep(.2)
    ordered=sorted(samples)
    return {"family":family,"state":"OK" if samples else "unreachable","attempts":count,
            "success":len(samples),"failure_pct":round(100*(count-len(samples))/count,1),
            "median_ms":statistics.median(samples) if samples else None,
            "p95_ms":ordered[max(0,(__import__("math").ceil(len(ordered)*.95))-1)] if samples else None,
            "note":"TCP handshake failure ≠ ICMP packet loss; latency only, not throughput"}

def speed(host,port,family,reverse=False):
    try: addr=addresses(host,family,port)[0][0]
    except (socket.gaierror,IndexError): return {"family":family,"state":"DNS/地址不可用"}
    cmd=["iperf3","-c",addr,"-p",str(port),f"-{family}","-t","5","-b","10M","-P","1","-J"]
    if reverse: cmd.append("-R")
    r=run(cmd,timeout=15)
    try:
        d=json.loads(r["stdout"])
        if not r["ok"] or d.get("error"): raise ValueError()
        recv=d["end"]["sum_received"]["bits_per_second"]
        if not isinstance(recv,(float,int)) or not __import__("math").isfinite(recv) or recv<0: raise ValueError()
        return {"family":family,"direction":"reverse" if reverse else "forward","receiver_mbps":round(recv/1e6,3),"target_mbps":10,"duration_sec":5}
    except (ValueError,KeyError,TypeError): return {"family":family,"direction":"reverse" if reverse else "forward","state":"unavailable / failed","error":r.get("error","iperf3 failed")}

def recommendation(results):
    good=[x for x in results if x.get("success",0)==x.get("attempts",0) and x.get("attempts",0)>=3 and x.get("median_ms") is not None]
    if not good:return {"preferred":None,"note":"無足夠可靠樣本，保留現有線路"}
    sorted_results=sorted(good,key=lambda x:x["median_ms"])
    if len(sorted_results)>1 and sorted_results[1]["median_ms"]-sorted_results[0]["median_ms"]<5:
        return {"preferred":None,"note":"差距不足 5 ms，保留現有線路"}
    return {"preferred":sorted_results[0]["family"],"note":"僅此輪 TCP 可達性及延遲建議；不自動切換，需重複繁忙時段和吞吐測試"}

def version_tuple(v):
    m=re.fullmatch(r"(\d+)\.(\d+)\.(\d+)-dev\.(\d+)",v)
    if not m:raise ValueError("unsupported version")
    return tuple(map(int,m.groups()))
def update_preview(directory):
    # Offline manifest validation only; no downloads, execution, or replacement.
    root=pathlib.Path(directory)
    if root.is_symlink() or not root.is_dir(): raise ValueError("unsafe release folder")
    manifest=root/"SHA256SUMS"
    if manifest.is_symlink() or not manifest.is_file():raise ValueError("invalid manifest")
    expected={}
    for line in manifest.read_text().splitlines():
        m=re.fullmatch(r"([a-f0-9]{64})  ([A-Za-z0-9_./-]+)",line)
        if not m:raise ValueError("invalid manifest")
        digest,name=m.groups(); p=pathlib.PurePosixPath(name)
        if p.is_absolute() or ".." in p.parts or str(p)!=name or name in expected or name=="SHA256SUMS": raise ValueError("unsafe manifest path")
        expected[name]=digest
    actual={}; total=0
    for p in root.rglob("*"):
        if p.is_symlink(): raise ValueError("symlink rejected")
        if p.is_dir():continue
        if not p.is_file():raise ValueError("nonregular file")
        name=p.relative_to(root).as_posix()
        if name=="SHA256SUMS":continue
        total+=p.stat().st_size
        if total>20_000_000 or len(actual)>=500:raise ValueError("release too large")
        actual[name]=hashlib.sha256(p.read_bytes()).hexdigest()
    if actual!=expected:raise ValueError("manifest mismatch")
    if "VERSION" not in actual:raise ValueError("missing VERSION")
    candidate=(root/"VERSION").read_text().strip()
    return {"candidate":candidate,"newer":version_tuple(candidate)>version_tuple(VERSION),"manifest_verified":True,"authenticity_verified":False,"installed":False,"note":"同源 checksum 不證明發行者；正式更新需 Toolkit 受信來源及版本鎖定"}

def output(data): print(json.dumps(data,ensure_ascii=False,indent=2))
def main():
    p=argparse.ArgumentParser(description="BOOS Network Optimizer NET-06 · isolated lab")
    p.add_argument("--version",action="version",version=VERSION)
    sub=p.add_subparsers(dest="cmd")
    sub.add_parser("inventory")
    sub.add_parser("profiles")
    a=sub.add_parser("identify"); g=a.add_mutually_exclusive_group(required=True);g.add_argument("--asn",type=int,nargs="+");g.add_argument("--ip");a.add_argument("--prefix-table")
    a=sub.add_parser("plan");a.add_argument("--carrier",choices=PROFILES,default="UNKNOWN");a.add_argument("--snapshot")
    a=sub.add_parser("rollback-preview");a.add_argument("snapshot");a.add_argument("--simulate-applied",action="store_true")
    for name in ("probe","speed"):
        a=sub.add_parser(name);a.add_argument("host");a.add_argument("--port",type=int,required=True);a.add_argument("--family",choices=["4","6","auto"],default="auto");a.add_argument("--authorized",action="store_true")
        if name=="probe":a.add_argument("--count",type=int,choices=range(3,11),default=5)
        else:a.add_argument("--reverse",action="store_true")
    a=sub.add_parser("update-preview");a.add_argument("directory")
    net02.add_cli(sub)
    net03.add_cli(sub)
    net04.add_cli(sub)
    net05.add_cli(sub)
    net06.add_cli(sub)
    args=p.parse_args()
    if args.cmd in (None,"inventory"):output(inventory())
    elif args.cmd=="profiles":output(PROFILES)
    elif args.cmd=="identify":
        if args.ip and not args.prefix_table:p.error("--ip requires --prefix-table (local, authorized BGP data)")
        output(from_prefix(args.ip,args.prefix_table) if args.ip else classify(args.asn))
    elif args.cmd=="plan":
        r=plan(inventory(),args.carrier)
        if args.snapshot:write_new(args.snapshot,snapshot(r))
        output(r)
    elif args.cmd=="rollback-preview":
        s=validate_snapshot(json.loads(pathlib.Path(args.snapshot).read_text()))
        output(rollback_preview(s,s["candidate"] if args.simulate_applied else inventory()["sysctl"]))
    elif args.cmd in ("probe","speed"):
        if not args.authorized:p.error("僅限自己管理或已授權嘅目標，須加 --authorized")
        if not 1<=args.port<=65535:p.error("invalid port")
        families=[4,6] if args.family=="auto" else [int(args.family)]
        if args.cmd=="probe":
            rows=[probe(args.host,args.port,f,args.count) for f in families];output({"results":rows,"recommendation":recommendation(rows)})
        else:output([speed(args.host,args.port,f,args.reverse) for f in families])
    elif args.cmd=="update-preview":output(update_preview(args.directory))
    elif args.cmd in net06.COMMANDS:net06.dispatch(args,sys.modules[__name__])
    elif args.cmd in net05.COMMANDS:net05.dispatch(args,sys.modules[__name__])
    elif args.cmd in net04.COMMANDS:net04.dispatch(args,sys.modules[__name__])
    elif args.cmd in net03.COMMANDS:net03.dispatch(args,sys.modules[__name__])
    else:net02.dispatch(args,sys.modules[__name__])

if __name__=="__main__":
    try:main()
    except (ValueError,OSError,KeyError) as e:sys.exit("ABORT: "+str(e))
