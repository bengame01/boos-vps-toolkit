"""NET-06: read-only topology safety, module evidence and concise diagnostics."""
import json
import pathlib
import re
import net03
import net02
import net05

COMMANDS={"diagnose","module-status","baseline-check"}
MODULES=("tcp_bbr","sch_fq","sch_fq_codel","veth")
SAFE_IF=re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,14}")
SAFE_KIND=re.compile(r"[a-zA-Z0-9_-]{1,32}")
SIMPLE={"fq","fq_codel","pfifo_fast","pfifo","bfifo","sfq"}
def route_devices(result):
    if not result.get("ok"):return None
    names=[]
    for row in result.get("stdout","").splitlines():
        tokens=row.split()
        # Even multipath or unparseable route -> conservative protection.
        if not tokens or tokens[0]!="default" or tokens.count("dev")!=1 or "nexthop" in tokens:return None
        i=tokens.index("dev")
        if i+1>=len(tokens) or not SAFE_IF.fullmatch(tokens[i+1]):return None
        names.append(tokens[i+1])
    return sorted(set(names))

def topology(inv):
    rd=inv.get("default_route_devices")
    r={"safe_simple_default_paths":False,"interfaces":[],"reason":"unknown-default-route-or-qdisc","root_replacement_allowed":False}
    if not isinstance(rd,dict) or set(rd)!={"4","6"}:return r
    if any(not isinstance(v,list) for v in rd.values()):return r
    devices=sorted(set(rd["4"]+rd["6"]))
    if not devices or len(devices)!=1 or not all(SAFE_IF.fullmatch(x) for x in devices):return r
    rows=inv.get("qdiscs")
    if not isinstance(rows,list):return r
    for dev in devices:
        types=[]; roots=[]
        for row in rows:
            tokens=row.split()
            if len(tokens)<5 or tokens[0]!="qdisc" or "dev" not in tokens:continue
            i=tokens.index("dev")
            if i+1>=len(tokens) or tokens[i+1]!=dev:continue
            if not SAFE_KIND.fullmatch(tokens[1]):return r
            types.append(tokens[1])
            if "root" in tokens:roots.append(tokens[1])
        safe=len(types)==1 and len(roots)==1 and roots[0] in SIMPLE
        state="already-fq" if safe and roots[0]=="fq" else "simple-root-observed" if safe else "protected-complex-or-unknown"
        r["interfaces"].append({"interface":dev,"roots":roots,"qdisc_kinds":types,"state":state})
    r["safe_simple_default_paths"]=all(x["state"] in ("already-fq","simple-root-observed") for x in r["interfaces"])
    r["reason"]="single-simple-root-observed" if r["safe_simple_default_paths"] else "preserve-mq-or-complex-root"
    return r

def module_status(run,observed=lambda name:pathlib.Path("/sys/module",name).is_dir()):
    out={}
    for name in MODULES:
        if observed(name):status="observed-in-sysfs"
        else:
            v=run(["modinfo","-F","filename",name],timeout=4)
            raw=v.get("stdout","")
            status="module-file-present" if v.get("ok") and (raw=="(builtin)" or re.fullmatch(r"/[A-Za-z0-9_./+-]+/"+re.escape(name)+r"\.ko(?:\.(?:xz|gz|zst))?",raw)) else "unknown-or-unavailable"
        out[name]=status
    return {"modules":out,"load_attempted":False,"host_writes":0}

def already(inv):
    s=inv["sysctl"];t=topology(inv)
    return {"bbr_default":s.get(net05.CC)=="bbr","fq_default_setting":s.get("net.core.default_qdisc")=="fq",
            "fq_actual_default_interface":t["safe_simple_default_paths"] and all(x["state"]=="already-fq" for x in t["interfaces"]),
            "mtu_probing_enabled":s.get("net.ipv4.tcp_mtu_probing") in ("1","2")}

def diagnose(inv,run):
    s=inv["sysctl"]
    return {"mode":"read-only","bbr":net05.bbr_status(inv,run),"modules":module_status(run)["modules"],
            "default_qdisc":s.get("net.core.default_qdisc"),"mtu_probing":s.get("net.ipv4.tcp_mtu_probing"),
            "qdisc_protection":topology(inv),"already_configured":already(inv),"host_writes":0,"apply_supported":False,
            "note":"不修改 mq、多佇列、介面 MTU 或正式主機。已設定不代表效能已驗收。"}

def safe_text(x):
    # Do not emit terminal control sequences or arbitrary newlines in reports.
    return "".join(c if c.isprintable() else "?" for c in str(x))[:500]

def print_diagnosis(r):
    print("=== 網絡優化唯讀診斷 ===")
    b=r["bbr"]
    labels={"active":"BBR 已啟用，跳過重複設定","registered-not-selected":"BBR 已註冊，尚未選用","module-present-not-registered":"BBR 模組存在，未註冊","unknown-or-unavailable":"BBR 狀態未能確認"}
    print(labels.get(b["status"],"BBR 未知"),"| 現有 TCP:",safe_text(b["current"]))
    print("預設 qdisc:",safe_text(r["default_qdisc"]),"| TCP MTU Probing:",safe_text(r["mtu_probing"]))
    for x in r["qdisc_protection"]["interfaces"]:
        print("網卡",x["interface"],"根佇列",",".join(x["roots"]) or "未知", "→ 保留複雜／多佇列" if x["state"]=="protected-complex-or-unknown" else "→ 已是 FQ" if x["state"]=="already-fq" else "→ 單根佇列（僅預覽）")
    if not r["qdisc_protection"]["safe_simple_default_paths"]:print("保護模式：不提供全域 FQ 設定候選。")
    status={"observed-in-sysfs":"sysfs 可觀察","module-file-present":"模組檔存在，未證實載入","unknown-or-unavailable":"未能確認"}
    for m,v in r["modules"].items():print(m+": "+status.get(v,"未知"))
    print("主機修改：0｜未載入模組｜未實測效能")

def print_lab(r):
    print("=== 隔離實驗室 "+safe_text(r.get("knob","未知"))+" ===")
    print("狀態：",safe_text(r.get("status","UNKNOWN")))
    for k,label in (("before","原始"),("candidate","候選"),("observed","讀回"),("final","最後")):
        if k in r:print(label+"：",safe_text(r[k]))
    print("還原：", "成功" if r.get("restored") is True else "未驗證／失敗")
    if "error" in r:print("原因：",safe_text(r["error"]))
    if "missing_preloaded_modules" in r:print("未觀察到已載入："+", ".join(safe_text(x) for x in r["missing_preloaded_modules"]))
    for e in r.get("errors",[]):print("錯誤：",safe_text(e))
    print("主機寫入：",safe_text(r.get("host_writes","未知")),"｜未永久套用")

def baseline_check(saved,base):
    net03.check_capture(saved)
    if saved["kind"]!="observed":raise ValueError("Need real observed baseline, not fixture")
    fresh=net03.capture(saved["dut"],saved["iface"],base)
    net03.check_capture(fresh)
    if net03.identity(saved)!=net03.identity(fresh):
        return {"status":"IDENTITY_MISMATCH","changed":[],"host_writes":0,"note":"不同開機/核心/介面／標籤，不能宣稱已還原。相同識別亦不證明同一實體。"}
    changed=[k for k in ("mtu","qdisc") if saved["state"][k]!=fresh["state"][k]]
    changed += [k for k,v in saved["state"]["sysctl"].items() if v!=fresh["state"]["sysctl"][k]]
    return {"status":"MATCH" if not changed else "DRIFT","changed":changed,"host_writes":0,"note":"僅比較擷取範圍；非完整系統備份或網絡效能測試"}
def print_baseline(r):
    print("基線核對：",r["status"])
    if r["changed"]:print("差異："+", ".join(r["changed"]))
    print(r["note"])

def add_cli(sub):
    a=sub.add_parser("diagnose");a.add_argument("--summary",action="store_true")
    sub.add_parser("module-status")
    a=sub.add_parser("baseline-check");a.add_argument("baseline");a.add_argument("--summary",action="store_true")
def dispatch(args,base):
    if args.cmd=="diagnose":
        r=diagnose(base.inventory(),base.run)
        if args.summary:print_diagnosis(r)
        else:base.output(r)
    elif args.cmd=="module-status":base.output(module_status(base.run))
    elif args.cmd=="baseline-check":
        r=baseline_check(net02.load_json(args.baseline),base)
        if args.summary:print_baseline(r)
        else:base.output(r)
        if r["status"]!="MATCH":raise SystemExit(2)
