"""NET-03 acceptance preparation. No sysctl/tc writes or automatic route changes."""
import copy, datetime, hashlib, ipaddress, itertools, json, math, pathlib, platform, re, shutil, statistics
import net02 as n

COMMANDS={"preflight","capture","ab-plan","ab-record","ab-compare","calibrate","rollback-test"}
SYS={
    "bbr":"net.ipv4.tcp_congestion_control",
    "tcp-rmem":"net.ipv4.tcp_rmem",
    "tcp-wmem":"net.ipv4.tcp_wmem",
    "mtu-probing":"net.ipv4.tcp_mtu_probing",
}
EXTRA=["net.core.default_qdisc","net.ipv4.tcp_available_congestion_control",
       "net.ipv4.tcp_moderate_rcvbuf","net.core.rmem_max","net.core.wmem_max",
       "net.ipv4.tcp_syncookies","net.ipv6.conf.all.disable_ipv6"]
KNOBS=tuple(SYS)+("fq","link-mtu")
PHASES=("A1","B1","B2","A2")
STAMP="boos-net03"
def fail(s):raise ValueError(s)
def digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
def dt(s):
    x=datetime.datetime.fromisoformat(s)
    if x.tzinfo is None:fail("Timestamp must declare timezone")
    return x
def observed_id():
    # Boot identity binds snapshots without exposing raw machine identifier.
    try:
        raw=pathlib.Path("/proc/sys/kernel/random/boot_id").read_text().strip()
        if not raw: return None
        return hashlib.sha256(raw.encode()).hexdigest()
    except OSError:return None
def iface_name(x):
    if not isinstance(x,str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,14}",x):fail("Invalid interface name")
    return x
def normalized_sys(key,value):
    if value is None:return None
    if not isinstance(value,str):fail("Malformed sysctl value")
    if key in ("net.ipv4.tcp_rmem","net.ipv4.tcp_wmem"):
        vals=value.split()
        if len(vals)!=3 or any(not x.isdecimal() or int(x)>2**31-1 for x in vals):fail("Invalid TCP buffer triplet")
        ints=list(map(int,vals))
        if not 0<ints[0]<=ints[1]<=ints[2]:fail("Unordered TCP buffer triplet")
        return " ".join(map(str,ints))
    return " ".join(value.split())
def qdisc_view(raw):
    # Retain configuration fields; do not use changing traffic counters as configuration.
    if not isinstance(raw,list) or not raw:fail("No qdisc entries")
    out=[]
    for x in raw:
        if not isinstance(x,dict) or not isinstance(x.get("kind"),str):fail("Malformed qdisc")
        row={k:x[k] for k in ("kind","handle","root","parent","options") if k in x}
        out.append(row)
    return sorted(out,key=lambda x:json.dumps(x,sort_keys=True))
def preflight(role,base):
    tools={x:bool(shutil.which(x)) for x in ("ip","tc","ping","traceroute","iperf3")}
    needed=("ip","ping","traceroute","iperf3") if role=="probe" else ("ip","tc")
    return {"schema":STAMP+"-preflight","role":role,"dependencies":tools,
            "missing":[x for x in needed if not tools[x]],"dependency_check_pass":all(tools[x] for x in needed),
            "runtime_authorized":False,"writes":0,"network_packets_sent":0,
            "manual_checks":["指定並核實隔離 VPS、客戶端電訊商及測試端授權","獨立 console/管理路徑與可復原映像","確認無正式 Socat/V2bX/ANTI-CC 或其他業務","兩端時間同步、固定測試端口和負載","iperf3 server 已在授權測試端限制來源；依賴存在不代表權限可用"]}
def capture(dut,iface,base):
    n.ident(dut);iface_name(iface)
    values={}
    for key in list(SYS.values())+EXTRA:
        try:value=pathlib.Path("/proc/sys",*key.split(".")).read_text().strip()
        except OSError:value=None
        values[key]=normalized_sys(key,value)
    try:mtu=int(pathlib.Path("/sys/class/net",iface,"mtu").read_text())
    except (OSError,ValueError):mtu=None
    q=base.run(["tc","-j","qdisc","show","dev",iface],timeout=5)
    try:qdiscs=qdisc_view(json.loads(q["stdout"])) if q.get("ok") else None
    except (ValueError,KeyError,TypeError):qdiscs=None
    return {"schema":STAMP+"-capture","kind":"observed","dut":dut,"iface":iface,
            "boot":observed_id(),"kernel":platform.release(),"timestamp":base.now(),
            "state":{"sysctl":values,"mtu":mtu,"qdisc":qdiscs},"writes":0}
def check_capture(c):
    if c.get("schema")!=STAMP+"-capture" or c.get("kind") not in ("observed","fixture"):fail("Invalid capture schema")
    n.ident(c["dut"]);iface_name(c["iface"]);dt(c["timestamp"])
    if not isinstance(c["boot"],str) or not re.fullmatch(r"[a-f0-9]{64}",c["boot"]):fail("Boot identity unavailable")
    if not isinstance(c["kernel"],str) or not c["kernel"]:fail("Invalid kernel")
    s=c["state"]
    if set(s)!={"sysctl","mtu","qdisc"} or set(s["sysctl"])!=set(SYS.values())|set(EXTRA):fail("Incomplete capture state")
    if any(v is None or normalized_sys(k,v)!=v for k,v in s["sysctl"].items()):fail("Unavailable or noncanonical sysctl state")
    n.number(s["mtu"],576,65535)
    if s["qdisc"] is None or qdisc_view(s["qdisc"])!=s["qdisc"]:fail("Qdisc unavailable or not canonical")
    return c
def identity(c):return tuple(c[k] for k in ("kind","dut","iface","kernel","boot"))
def simple_root(q):
    if len(q)!=1 or q[0].get("root") is not True or q[0]["kind"] in ("mq","noqueue","ingress","clsact"):fail("FQ experiment needs simple, dedicated root qdisc; not mq/noqueue/complex")
    return q[0]["kind"]
def config_id(config):
    paths=n.validate(config)
    if config["carrier"]=="UNKNOWN":fail("Confirm carrier before acceptance")
    return {"source_label":{k:config[k] for k in ("carrier","access","probe_id","session")},
            "round_count":config["rounds"],"paths":paths}
def report_id(report):
    n.recommend(report)  # schema and numeric structure checks
    if report["source_label"]["carrier"]=="UNKNOWN":fail("Unknown carrier")
    paths=[]
    for p in report["paths"]:
        paths.append({k:p[k] for k in ("endpoint","family","address","tcp_port","iperf_port")})
        n.number(p["tcp_port"],1,65535);n.number(p["iperf_port"],1,65535)
    start,end=dt(report["started"]),dt(report["ended"])
    if not start<end:fail("Invalid report times")
    for p in report["paths"]:
        for r in p["rounds"]:
            if not start<=dt(r["timestamp"])<=end:fail("Round outside session window")
    return {"source_label":report["source_label"],"round_count":report["round_count"],
            "paths":paths}
def mkplan(c,config,knob,candidate=None):
    c=check_capture(c);s=c["state"];config_sig=config_id(config)
    if knob not in KNOBS:fail("Unknown knob")
    if knob in SYS:
        key=SYS[knob]; before=s["sysctl"][key]
        if knob=="bbr":
            desired="bbr"
            if desired not in s["sysctl"]["net.ipv4.tcp_available_congestion_control"].split():fail("BBR not registered; no module loading")
        elif knob=="mtu-probing":desired="1" 
        else:
            if candidate is None:fail("Explicit buffer candidate required; no universal TCP tuning")
            desired=normalized_sys(key,candidate)
            if int(desired.split()[-1])>64*1024*1024:fail("Experiment buffer ceiling 64 MiB")
        if knob=="mtu-probing" and before!="0":fail("MTU probing experiment only 0 to 1")
        if knob in ("bbr","mtu-probing") and candidate is not None:fail("Fixed candidate; omit --candidate")
        if before==desired:fail("Already at candidate; no A/B contrast")
    elif knob=="fq":
        before=simple_root(s["qdisc"]);desired="fq"
        if before==desired or candidate is not None:fail("No FQ contrast; fixed candidate fq")
    else:
        before=s["mtu"]
        if candidate is None or not re.fullmatch(r"[0-9]+",candidate):fail("Explicit MTU required")
        desired=n.number(int(candidate),1280,9000)
        if desired==before:fail("Same MTU")
    return {"schema":STAMP+"-plan","capture":c,"config":config_sig,"knob":knob,"before":before,"candidate":desired,
            "sequence":list(PHASES),"apply_supported":False,"automatic_switch":False,
            "notes":["A1 current; B1/B2 one candidate; A2 restored","DUT capture before and after each measurement",
                     "BBR tests new flows; passive listener must actually use candidate; verify with ss on the dedicated test endpoint",
                     "fq verifies actual dedicated interface qdisc, not just default_qdisc; no interface change by tool",
                     "Fixed capped 10 Mbps target is not maximum throughput; no production tuning"]}

def validate_plan(plan):
    if plan.get("schema")!=STAMP+"-plan" or plan.get("knob") not in KNOBS:fail("Invalid plan")
    sig=plan["config"]; endpoints={}
    for p in sig["paths"]:
        name=p["endpoint"]; ep=endpoints.setdefault(name,{"id":name,"ipv4":None,"ipv6":None,"tcp_port":p["tcp_port"],"iperf_port":p["iperf_port"]})
        if ep["tcp_port"]!=p["tcp_port"] or ep["iperf_port"]!=p["iperf_port"] or ep[f"ipv{p['family']}"] is not None:fail("Invalid plan path")
        ep[f"ipv{p['family']}"]=p["address"]
    cfg={**sig["source_label"],"rounds":sig["round_count"],"endpoints":list(endpoints.values())}
    k=plan["knob"]
    candidate=str(plan["candidate"]) if k in ("tcp-rmem","tcp-wmem","link-mtu") else None
    if mkplan(plan["capture"],cfg,k,candidate)!=plan:fail("Plan metadata/state tampered")
    return plan

def state_match(plan,state,phase):
    expected=copy.deepcopy(plan["capture"]["state"]);k=plan["knob"];b=phase.startswith("B")
    if not b:return state==expected
    if k in SYS: expected["sysctl"][SYS[k]]=plan["candidate"]
    elif k=="link-mtu":expected["mtu"]=plan["candidate"]
    else:
        # Candidate qdisc must be actual simple root fq; exact configuration compared across B1/B2.
        try:
            if simple_root(state["qdisc"])!="fq":return False
        except ValueError:return False
        expected["qdisc"]=state["qdisc"]
    return state==expected

def record(plan,phase,pre,post,report):
    validate_plan(plan)
    if phase not in PHASES:fail("Invalid phase")
    base=check_capture(plan["capture"]);pre=check_capture(pre);post=check_capture(post)
    if identity(base)!=identity(pre) or identity(base)!=identity(post):fail("DUT/interface/boot/evidence kind mismatch")
    if pre["state"]!=post["state"] or not state_match(plan,pre["state"],phase):fail("Measured state mismatch or concurrent change")
    if report_id(report)!=plan["config"]:fail("Probe/carrier/session/endpoint mismatch")
    if not dt(base["timestamp"])<=dt(pre["timestamp"])<=dt(report["started"])<dt(report["ended"])<=dt(post["timestamp"]):fail("Capture does not bracket report")
    # The local test operator is responsible for actual endpoint placement and clock synchronization.
    return {"schema":STAMP+"-record","plan_hash":digest(plan),"phase":phase,
            "pre":pre,"post":post,"report":report,"report_hash":digest(report)}
def metric(row,count):
    s=n.summarize(row,count)
    return {k:s[k] for k in ("tcp_all_success","icmp_loss_pct","latency_median_ms","worst_round_tcp_p95_ms","upload_mbps","download_mbps")}
def delta(a,b):
    if a==0:return None if b!=0 else 0
    return round(100*(b-a)/a,2)
def compare_records(plan,records):
    if len(records)!=4 or [r.get("phase") for r in records]!=list(PHASES):fail("Supply A1 B1 B2 A2 in order")
    for r in records:
        if r.get("plan_hash")!=digest(plan) or r.get("report_hash")!=digest(r["report"]):fail("Evidence hash mismatch")
        if record(plan,r["phase"],r["pre"],r["post"],r["report"])!=r:fail("Record mismatch")
    if any(dt(a["post"]["timestamp"])>dt(b["pre"]["timestamp"]) for a,b in zip(records,records[1:])):fail("Overlapping or unordered sessions")
    if dt(records[-1]["post"]["timestamp"])-dt(records[0]["pre"]["timestamp"])>datetime.timedelta(hours=4):fail("A/B block too long; repeat within 4 hours")
    if records[1]["pre"]["state"]!=records[2]["pre"]["state"]:fail("Candidate state changed between B1/B2")
    maps=[{(p["endpoint"],p["family"]):p for p in r["report"]["paths"]} for r in records]
    rows=[]
    for key in maps[0]:
        m=[metric(x[key],plan["config"]["round_count"]) for x in maps]
        row={"endpoint":key[0],"family":key[1],"status":"INCONCLUSIVE"}
        if any(not q["tcp_all_success"] for q in (m[1],m[2])) and all(q["tcp_all_success"] for q in (m[0],m[3])):
            row["status"]="REGRESSION";row["reason"]="candidate TCP failures"
        elif any(not q["tcp_all_success"] or any(q[k] is None for k in q if k!="tcp_all_success") for q in m):
            row["reason"]="incomplete measures or unstable baseline"
        else:
            keys=[k for k in m[0] if k!="tcp_all_success"]
            a={k:statistics.mean((m[0][k],m[3][k])) for k in keys}
            b={k:statistics.mean((m[1][k],m[2][k])) for k in keys}
            changes={k:delta(a[k],b[k]) for k in keys if k!="icmp_loss_pct"}
            loss=round(b["icmp_loss_pct"]-a["icmp_loss_pct"],2)
            drift=any(abs(m[0][k]-m[3][k])>max(2 if "ms" in k else .5, .1*a[k]) for k in keys if k!="icmp_loss_pct") or abs(m[0]["icmp_loss_pct"]-m[3]["icmp_loss_pct"])>2
            regression=any(m[i][k]>a[k]*1.1+1 for i in (1,2) for k in ("latency_median_ms","worst_round_tcp_p95_ms")) or any(m[i][k]<a[k]*.9 for i in (1,2) for k in ("upload_mbps","download_mbps")) or any(m[i]["icmp_loss_pct"]-a["icmp_loss_pct"]>2 for i in (1,2))
            benefit=(all(m[i]["latency_median_ms"]<=a["latency_median_ms"]*.95 and a["latency_median_ms"]-m[i]["latency_median_ms"]>=1 for i in (1,2)) or any(a[k]>0 and all(m[i][k]>=a[k]*1.1 for i in (1,2)) for k in ("upload_mbps","download_mbps")))
            # Local/observed route changes undermine attribution; missing route evidence cannot establish stability.
            pathrows=[x[key] for x in maps]
            local=[p.get("local_route") for p in pathrows]
            trace=[p.get("route") for p in pathrows]
            observed=all(isinstance(q,dict) and q.get("status")=="observed" for q in local+trace)
            route_drift=not observed or len({digest(q) for q in local})!=1 or len({digest(q.get("hops",[])) for q in trace})!=1
            row.update({"A_mean":a,"B_mean":b,"delta_pct":changes,"icmp_loss_delta_pp":loss,"baseline_drift":drift,"route_unverified_or_changed":route_drift})
            if regression:row["status"]="REGRESSION"
            elif drift or route_drift:row["reason"]="baseline drift or route changed/unverified"
            else:row["status"]="BENEFIT-CANDIDATE" if benefit else "NO-CLEAR-GAIN"
        rows.append(row)
    statuses={r["status"] for r in rows}
    decision="RESTORE/REJECT" if "REGRESSION" in statuses else "REVIEW-CANDIDATE" if statuses=={"BENEFIT-CANDIDATE"} else "KEEP-BASELINE"
    return {"schema":STAMP+"-comparison","evidence_kind":plan["capture"]["kind"],"policy":decision,"rows":rows,
            "baseline_restored_observed":True,"production_approved":False,"automatic_apply":False,
            "notes":["Operator-supplied evidence; not independently attested","A1/B1/B2/A2 state checks are not proof of no intermediate changes","Capped 10 Mbps tests; candidate is for further review, not release"]}
def calibration(reports):
    if not 5<=len(reports)<=20:fail("Need 5–20 baseline sessions from the same probe/carrier/access/time bucket")
    sig=report_id(reports[0]);ends=[]
    scores=[]
    for r in reports:
        if report_id(r)!=sig:fail("Mixed source, round count or paths")
        if ends and dt(r["started"])<ends[-1]:fail("Overlapping or unordered baseline sessions")
        ends.append(dt(r["ended"]))
        # Require each path fully qualified; never infer missing metrics or loosen loss threshold.
        ss=n.recommend(r)["scores"]
        if len(ss)<2 or not all(p["eligible"] for p in ss):fail("All baseline candidates must be fully qualified; no missing data")
        scores.append({(p["endpoint"],p["family"]):p["score"] for p in ss})
    pairs=list(itertools.combinations(scores[0],2))
    changes=[abs((b[x]-b[y])-(a[x]-a[y])) for a,b in zip(scores,scores[1:]) for x,y in pairs]
    p95=sorted(changes)[math.ceil(.95*len(changes))-1]
    threshold=round(max(5,2*p95)+1e-9,3)
    winners=[]
    for s in scores[-3:]:
        order=sorted(s,key=s.get)
        winners.append(order[0] if s[order[1]]-s[order[0]]>=threshold else None)
    winner=winners[0] if winners[0] is not None and len(set(winners))==1 else None
    return {"schema":STAMP+"-calibration","status":"CANDIDATE-ONLY","source":sig,"sessions":len(reports),
            "baseline_gap_noise_p95":round(p95,3),"suggested_score_gap":threshold,
            "consistent_last_three":list(winner) if winner else None,"automatic_apply":False,
            "note":"Engineering heuristic from supplied baseline sessions (not statistical confidence bound); separate per carrier/access/probe/time bucket; validate prospectively"}

class LabMemory:
    """Memory-only fault injection adapter. Cannot access OS settings."""
    def __init__(self,values,fail_on=(),corrupt_on=()):
        self.values=dict(values);self.fail_on=set(fail_on);self.corrupt_on=set(corrupt_on);self.writes=0
    def read(self,k):return self.values[k]
    def write(self,k,v):
        self.writes+=1
        if self.writes in self.fail_on:raise RuntimeError("fixture injected write error")
        self.values[k]=("fixture-readback-mismatch" if self.writes in self.corrupt_on else v)
def rollback_lab(backend,changes,after=None):
    if type(backend) is not LabMemory:fail("Only memory backend permitted")
    if not changes or not set(changes)<=set(SYS.values())|{"lab.qdisc","lab.mtu"}:fail("Unsupported simulated key")
    saved={k:backend.read(k) for k in changes};applied={};errors=[]
    try:
        for k,v in changes.items():
            if backend.read(k)!=saved[k]:raise RuntimeError("precondition drift")
            backend.write(k,v);applied[k]=v
            if backend.read(k)!=v:raise RuntimeError("readback mismatch")
        if after:after(backend)
    except RuntimeError as e:errors.append(str(e))
    conflicts=[];restore_errors=[]
    # Reverse order. Compare expected value; do not overwrite unrelated concurrent change.
    for k,v in reversed(list(applied.items())):
        if backend.read(k)!=v:conflicts.append(k);continue
        try:
            backend.write(k,saved[k])
            if backend.read(k)!=saved[k]:raise RuntimeError("restore readback mismatch")
        except RuntimeError:restore_errors.append(k)
    restored=all(backend.read(k)==v for k,v in saved.items())
    return {"mode":"SIMULATION","restored":restored,"errors":errors,"conflicts":conflicts,
            "restore_errors":restore_errors,"original":saved,"final":dict(backend.values),"os_writes":0,"memory_writes":backend.writes}
def scenarios():
    k=SYS["bbr"];q="lab.qdisc";mtu="lab.mtu";initial={k:"cubic",q:"fq_codel",mtu:1500};changes={k:"bbr",q:"fq",mtu:1400}
    return {"normal":rollback_lab(LabMemory(initial),changes),
            "partial_failure":rollback_lab(LabMemory(initial,fail_on={2}),changes),
            "readback_mismatch":rollback_lab(LabMemory(initial,corrupt_on={2}),changes),
            "concurrent_change":rollback_lab(LabMemory(initial),changes,lambda b:b.values.update({q:"third-party"})),
            "rollback_failure":rollback_lab(LabMemory(initial,fail_on={4}),changes)}
def add_cli(sub):
    a=sub.add_parser("preflight");a.add_argument("--role",choices=("probe","dut"),required=True)
    a=sub.add_parser("capture");a.add_argument("--dut",required=True);a.add_argument("--iface",required=True);a.add_argument("--output")
    a=sub.add_parser("ab-plan");a.add_argument("baseline");a.add_argument("config");a.add_argument("--knob",choices=KNOBS,required=True);a.add_argument("--candidate");a.add_argument("--output")
    a=sub.add_parser("ab-record");a.add_argument("plan");a.add_argument("phase",choices=PHASES);a.add_argument("pre");a.add_argument("post");a.add_argument("report");a.add_argument("--output")
    a=sub.add_parser("ab-compare");a.add_argument("plan");a.add_argument("records",nargs=4);a.add_argument("--output")
    a=sub.add_parser("calibrate");a.add_argument("reports",nargs="+");a.add_argument("--output")
    sub.add_parser("rollback-test")
def dispatch(args,base):
    load=n.load_json
    if args.cmd=="preflight":r=preflight(args.role,base)
    elif args.cmd=="capture":r=capture(args.dut,args.iface,base)
    elif args.cmd=="ab-plan":r=mkplan(load(args.baseline),load(args.config),args.knob,args.candidate)
    elif args.cmd=="ab-record":r=record(load(args.plan),args.phase,load(args.pre),load(args.post),load(args.report))
    elif args.cmd=="ab-compare":r=compare_records(load(args.plan),[load(x) for x in args.records])
    elif args.cmd=="calibrate":r=calibration([load(x) for x in args.reports])
    elif args.cmd=="rollback-test":r=scenarios()
    if getattr(args,"output",None):base.write_new(args.output,r)
    base.output(r)
