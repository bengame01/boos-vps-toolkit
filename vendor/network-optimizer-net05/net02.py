"""NET-02: explicitly authorized, bounded network measurements; no system mutations."""
import argparse
import ipaddress
import json
import math
import pathlib
import re
import statistics

SCHEMA = "boos-net02-v1"
CARRIERS = ("CMCC", "CUCC", "CTCC", "CBN", "UNKNOWN")
ACCESS = ("home", "mobile", "vps", "other")
SESSIONS = ("peak", "offpeak", "other")
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")

def fail(message):
    raise ValueError(message)

def ident(value):
    if not isinstance(value, str) or not ID.fullmatch(value):
        fail("Invalid ID/label (ASCII, 1-64 chars)")
    return value

def number(value, low, high):
    if type(value) is not int or not low <= value <= high:
        fail(f"Expected integer {low}..{high}")
    return value

def load_json(path):
    p = pathlib.Path(path)
    if not p.is_file() or p.stat().st_size > 1_000_000:
        fail("Missing or oversized JSON")
    def unique(pairs):
        d = {}
        for k, v in pairs:
            if k in d: fail("Duplicate JSON key")
            d[k] = v
        return d
    return json.loads(p.read_text(), object_pairs_hook=unique,
                      parse_constant=lambda x: fail("Nonfinite JSON constant"))

def validate(config):
    if not isinstance(config, dict) or set(config) != {"carrier","probe_id","access","session","rounds","endpoints"}:
        fail("Invalid config schema")
    if config["carrier"] not in CARRIERS or config["access"] not in ACCESS or config["session"] not in SESSIONS:
        fail("Unknown carrier/access/session")
    ident(config["probe_id"])
    number(config["rounds"], 3, 5)
    if not isinstance(config["endpoints"], list) or not 1 <= len(config["endpoints"]) <= 4:
        fail("1–4 endpoints per session")
    seen=set()
    paths=[]
    for ep in config["endpoints"]:
        if not isinstance(ep, dict) or set(ep) != {"id","ipv4","ipv6","tcp_port","iperf_port"}:
            fail("Invalid endpoint schema")
        name=ident(ep["id"])
        if name in seen: fail("Duplicate endpoint ID")
        seen.add(name)
        tcp=number(ep["tcp_port"],1,65535)
        iperf=number(ep["iperf_port"],1,65535)
        if ep["ipv4"] is None and ep["ipv6"] is None: fail("At least one address required")
        for family in (4,6):
            address=ep[f"ipv{family}"]
            if address is None: continue
            if not isinstance(address,str) or "%" in address: fail("IP literal required; scoped IPv6 unsupported")
            addr=ipaddress.ip_address(address)
            if (addr.version != family or addr.is_multicast or addr.is_unspecified or addr.is_link_local
                or (family==4 and int(addr)==0xffffffff) or (family==6 and addr.ipv4_mapped is not None)):
                fail("Invalid/unicast-only endpoint")
            paths.append({"endpoint":name,"family":family,"address":str(addr),
                          "tcp_port":tcp,"iperf_port":iperf})
    if len(paths)>6: fail("Maximum 6 address-family paths per session")
    if len({(x["family"],x["address"],x["tcp_port"],x["iperf_port"]) for x in paths})!=len(paths):
        fail("Duplicate measurement path")
    return paths

def ping_parse(result):
    if result.get("returncode") not in (0,1):
        return {"status":"unavailable","reason":result.get("error","ping failed")}
    text=result.get("stdout","")
    m=re.search(r"(\d+) packets transmitted,\s*(\d+) (?:packets )?received",text)
    if not m: return {"status":"unavailable","reason":"unrecognized ping summary"}
    tx,rx=map(int,m.groups())
    if tx!=5 or not 0<=rx<=tx: return {"status":"unavailable","reason":"incomplete or inconsistent ping summary"}
    rtt=re.search(r"(?:rtt|round-trip) min/avg/max/(?:mdev|stddev) = ([0-9.]+)/([0-9.]+)/([0-9.]+)/([0-9.]+) ms",text)
    return {"status":"measured","sent":tx,"received":rx,"loss_pct":round(100*(tx-rx)/tx,2),
            "mean_ms":float(rtt[2]) if rtt else None,"rtt_mdev_ms":float(rtt[4]) if rtt else None,
            "note":"ICMP echo nonresponse, not proof of application packet loss"}

def trace_parse(result, target):
    if not result.get("ok"):
        return {"status":"unavailable","reason":result.get("error","traceroute failed"),"hops":[]}
    hops=[]
    for line in result.get("stdout","").splitlines():
        m=re.match(r"^\s*(\d+)\s+(.*)$",line)
        if not m:continue
        hop=int(m[1])
        if not 1<=hop<=24:continue
        tokens=m[2].split()
        ips=[]
        for token in tokens:
            try:addr=str(ipaddress.ip_address(token))
            except ValueError:continue
            if addr not in ips:ips.append(addr)
        hops.append({"hop":hop,"addresses":ips,"no_reply":not ips})
    if not hops:return {"status":"unavailable","reason":"no parsed hops","hops":[]}
    return {"status":"observed","destination_seen":any(target in h["addresses"] for h in hops),
            "hops":hops,"note":"UDP traceroute outward observation; stars do not prove loss; no reverse path inference"}

def route_lookup(path,run):
    result=run(["ip","-j",f"-{path['family']}","route","get",path["address"]],timeout=4)
    if not result.get("ok"):return {"status":"unavailable"}
    try:
        rows=json.loads(result["stdout"]); row=rows[0]
        if not isinstance(row,dict):raise ValueError()
        return {"status":"observed","dev":row.get("dev"),"source":row.get("prefsrc") or row.get("src"),"gateway":row.get("gateway"),"type":row.get("type","unicast")}
    except (ValueError,TypeError,KeyError,IndexError):return {"status":"unavailable","reason":"unrecognized route JSON"}

def ping(path,run):
    return ping_parse(run(["ping",f"-{path['family']}","-n","-c","5","-i","0.3","-W","2","-w","8",path["address"]],timeout=10))

def trace(path,run):
    return trace_parse(run(["traceroute",f"-{path['family']}","-n","-m","24","-q","1","-N","1","-w","1",path["address"]],timeout=30),path["address"])

def dry_run(config):
    paths=validate(config); n=len(paths); rounds=config["rounds"]
    return {"schema":SCHEMA,"mode":"dry-run","source_label":{k:config[k] for k in ("carrier","access","probe_id","session")},
            "paths":paths,"rounds":rounds,"network_packets_sent":0,
            "planned_tcp_connects":5*n*rounds,"planned_icmp_echoes":5*n*rounds,
            "planned_traceroute_probes_max":24*n,
            "planned_iperf_runs":2*n*rounds,
            "iperf_target_mbps":10,"iperf_seconds_per_direction":5,
            "planned_iperf_payload_mb_approx":round(n*rounds*2*10*5/8,2),
            "note":"Rate target, not hard traffic cap. Sequential only; do not run on production."}

def collect(config,base):
    paths=validate(config); started=base.now()
    data=[{**p,"local_route":route_lookup(p,base.run),"route":trace(p,base.run),"rounds":[]} for p in paths]
    # Interleave endpoints, rotate starting order each round.
    for idx in range(config["rounds"]):
        for row in data[idx%len(data):]+data[:idx%len(data)]:
            p=row; f=p["family"]; a=p["address"]
            t=base.probe(a,p["tcp_port"],f,5)
            icmp=ping(p,base.run)
            # A separate authorized iperf server can be reachable even if application TCP port is not.
            up=base.speed(a,p["iperf_port"],f,False); down=base.speed(a,p["iperf_port"],f,True)
            row["rounds"].append({"index":idx+1,"timestamp":base.now(),"tcp":t,"icmp":icmp,"upload":up,"download":down})
    report={"schema":SCHEMA,"mode":"measured","source_label":{k:config[k] for k in ("carrier","access","probe_id","session")},
            "started":started,"ended":base.now(),"round_count":config["rounds"],"iperf_target_mbps":10,"paths":data}
    report["recommendation"]=recommend(report)
    return report

def finite(v,low=0,high=1e10):
    return type(v) in (int,float) and math.isfinite(v) and low<=v<=high

def summarize(row,round_count):
    rounds=row["rounds"]
    if len(rounds)!=round_count or [r["index"] for r in rounds]!=list(range(1,round_count+1)):fail("Incomplete/duplicate rounds")
    tcp=[r["tcp"] for r in rounds]; icmp=[r["icmp"] for r in rounds]
    if any(not isinstance(t,dict) for t in tcp+icmp):fail("Malformed measurement")
    tgood=all(t.get("attempts")==5 and t.get("success")==5 and finite(t.get("median_ms")) and finite(t.get("p95_ms")) for t in tcp)
    igood=all(t.get("status")=="measured" and t.get("sent")==5 and type(t.get("received")) is int and 0<=t["received"]<=5 for t in icmp)
    loss=round(100*(1-sum(t["received"] for t in icmp)/(5*round_count)),2) if igood else None
    up=[r["upload"].get("receiver_mbps") for r in rounds]
    down=[r["download"].get("receiver_mbps") for r in rounds]
    speed_good=all(finite(x,0,1000000) for x in up+down)
    median=statistics.median(t["median_ms"] for t in tcp) if tgood else None
    p95= max(t["p95_ms"] for t in tcp) if tgood else None
    u=statistics.median(up) if speed_good else None
    d=statistics.median(down) if speed_good else None
    # Conservative eligibility: no handshake failures, >=3 complete rounds, ICMP echo response,
    # measured upload/download. ICMP loss is separate, may be filtering.
    eligible=tgood and igood and loss<=5 and speed_good and min(u,d)>=8
    score=round(median+0.25*p95+5*loss+10*(max(0,10-min(u,10))+max(0,10-min(d,10))),3) if eligible else None
    return {"endpoint":ident(row["endpoint"]),"family":number(row["family"],4,6),"address":row["address"],
            "eligible":eligible,"tcp_all_success":tgood,"icmp_loss_pct":loss,"latency_median_ms":median,
            "worst_round_tcp_p95_ms":p95,"upload_mbps":u,"download_mbps":d,"score":score,
            "route_destination_seen":row.get("route",{}).get("destination_seen")}

def recommend(report):
    if report.get("schema")!=SCHEMA or report.get("mode")!="measured" or report.get("iperf_target_mbps")!=10:fail("Not a NET-02 measurement report")
    label=report["source_label"]
    if (label["carrier"] not in CARRIERS or label["access"] not in ACCESS or label["session"] not in SESSIONS):fail("Invalid report labels")
    ident(label["probe_id"]); n=number(report["round_count"],3,5)
    paths=report["paths"]
    if not isinstance(paths,list) or not 1<=len(paths)<=6:fail("Invalid reports paths")
    scores=[]
    seen=set()
    for p in paths:
        if p["family"] not in (4,6) or ipaddress.ip_address(p["address"]).version!=p["family"]:fail("Invalid report address family")
        identity=(p["endpoint"],p["family"])
        if identity in seen:fail("Duplicate measured path")
        seen.add(identity); scores.append(summarize(p,n))
    good=sorted([x for x in scores if x["eligible"]],key=lambda x:x["score"])
    preferred=None
    if label["carrier"]=="UNKNOWN":reason="電訊商未確認；不作電訊商分類推薦"
    elif len(good)<2:reason="少於兩條合資格路徑；保留現有線路"
    elif good[1]["score"]-good[0]["score"]<5:reason="評分差距不足 5；保留現有線路"
    else:
        preferred={k:good[0][k] for k in ("endpoint","family","address")}
        reason="只推薦本探針本時段合資格候選；需跨時段覆核，不切換"
    return {"source_label":label,"preferred":preferred,"reason":reason,"scores":scores,
            "thresholds":{"min_rounds":3,"max_icmp_nonresponse_pct":5,"min_each_direction_mbps":8,"min_score_gap":5},
            "automatic_switch":False,"score_formula":"median TCP ms + 0.25*worst round p95 + 5*ICMP nonresponse % + 10*sum(10 - min(direction Mbps,10)); lower is better"}

def add_cli(sub):
    a=sub.add_parser("session",help="四網探針會話：預設 Dry Run")
    a.add_argument("config");a.add_argument("--execute",action="store_true");a.add_argument("--authorized",action="store_true");a.add_argument("--output")
    a=sub.add_parser("compare",help="離線重算獨立報告，不混合不同探針/時段")
    a.add_argument("reports",nargs="+")
    a=sub.add_parser("command-help",help="唯讀工具選單")

def dispatch(args,base):
    if args.cmd=="session":
        config=load_json(args.config)
        if args.execute and not args.authorized:fail("--execute requires --authorized (isolated, permitted test targets only)")
        if args.execute and args.output and pathlib.Path(args.output).exists():fail("Output already exists")
        result=collect(config,base) if args.execute else dry_run(config)
        if args.output:base.write_new(args.output,result)
        base.output(result)
    elif args.cmd=="compare":
        if len(args.reports)>16:fail("Maximum 16 reports")
        base.output([recommend(load_json(path)) for path in args.reports])
    elif args.cmd=="command-help":
        print("BOOS Network Optimizer v"+base.VERSION+" | DRY RUN\n"
              "中國移動 CMCC / 中國聯通 CUCC / 中國電信 CTCC / 中國廣電 CBN\n"
              "profiles  四網資料\ninventory 唯讀系統檢查\n"
              "session CONFIG.json  預覽測試；不發送網絡流量\n"
              "session CONFIG.json --execute --authorized  已授權隔離測試\n"
              "compare REPORT.json  離線推薦；不切換路由\n"
              "plan --carrier CMCC  BBR/fq/MTU 候選方案\n"
              "rollback-preview SNAPSHOT.json  模擬回滾\n"
              "update-preview DIRECTORY  離線完整性檢查\n"
              "preflight / capture  NET-03 隔離驗收準備\n"
              "ab-plan / ab-record / ab-compare  A/B/A 單項驗收\n"
              "calibrate  多場基線推薦校準\n"
              "rollback-test  記憶體故障注入；不修改系統")
