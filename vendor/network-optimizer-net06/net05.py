"""NET-05: passive module detection and isolated, ephemeral single-knob lab.
No host settings, module loading, persistent configuration, production interface or service edits.
"""
import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
if __name__=="__main__":sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent))
import net03

COMMANDS={"bbr-status","lab-plan","lab-run","update-check-pinned"}
KEY="net.ipv4.tcp_available_congestion_control"
CC="net.ipv4.tcp_congestion_control"
KNOBS=("bbr","mtu-probing","tcp-rmem","tcp-wmem","fq","link-mtu")
SYS={k:v for k,v in net03.SYS.items() if k in KNOBS}
ROOT=pathlib.Path(__file__).resolve().parent

def bbr_status(inv,run):
    data=inv["sysctl"]
    available=data.get(KEY)
    active=data.get(CC)
    if active=="bbr": status="active"
    elif "bbr" in (available or "").split(): status="registered-not-selected"
    else:
        found=run(["modinfo","-F","filename","tcp_bbr"],timeout=4)
        raw=found.get("stdout","")
        status=("module-present-not-registered" if found.get("ok") and (raw=="(builtin)" or re.fullmatch(r"/[A-Za-z0-9_./+-]+/tcp_bbr\.ko(?:\.(?:xz|gz|zst))?",raw)) else "unknown-or-unavailable")
    return {"status":status,"current":active,"registered":available.split() if available else [],
            "module_load_attempted":False,"host_writes":0,"note":"modinfo 僅識別模組；不保證可載入。未註冊不等於不支援；不強制載入。"}

def desired(knob,candidate):
    if knob not in KNOBS: raise ValueError("Unknown lab knob")
    if knob in ("bbr","mtu-probing","fq"):
        if candidate is not None:raise ValueError("fixed lab candidate")
        return {"bbr":"bbr","mtu-probing":"1","fq":"fq"}[knob]
    if not isinstance(candidate,str):raise ValueError("explicit candidate required")
    if knob=="link-mtu":
        if not re.fullmatch(r"[0-9]{4}",candidate) or not 1280<=int(candidate)<=1500:raise ValueError("lab MTU must be 1280..1500")
        return str(int(candidate))
    v=net03.normalized_sys(SYS[knob],candidate)
    if int(v.split()[-1])>16*1024*1024:raise ValueError("lab TCP buffer max 16 MiB")
    return v

def lab_plan(knob,candidate):
    return {"mode":"namespace-lab-plan","knob":knob,"candidate":desired(knob,candidate),"host_writes":0,
            "firewall_writes":0,"module_load":False,"traffic":False,"apply_supported":"ephemeral namespace only",
            "requirements":["普通非 root 用戶","unshare user+net namespace","空白網絡命名空間及 ip/tc 使用權限","BBR 必須已註冊；fq/veth 必須已載入（不嘗試載入）"],
            "note":"Single knob, snapshot/readback/restore, no permanent optimization. Not real network performance."}

def cmd(args):
    p=subprocess.run(args,capture_output=True,text=True,timeout=5,check=False,env={"PATH":"/usr/sbin:/usr/bin:/sbin:/bin","LC_ALL":"C"})
    if p.returncode:raise RuntimeError(args[0]+" "+p.stderr.strip()[:250])
    return p.stdout.strip()

def namespace_id():
    return os.readlink("/proc/self/ns/net")

def mapped_nonroot():
    try:
        rows=pathlib.Path("/proc/self/uid_map").read_text().splitlines()
        v=[int(x) for x in rows[0].split()]
        return os.geteuid()==0 and len(rows)==1 and len(v)==3 and v[0]==0 and v[1]>0 and v[2]==1
    except (OSError,ValueError,IndexError):return False

def guard(parent):
    if not re.fullmatch(r"net:\[\d+\]",parent) or namespace_id()==parent or not mapped_nonroot():
        raise RuntimeError("not a newly mapped non-root network namespace")
    links=json.loads(cmd(["ip","-j","link","show"]))
    if len(links)!=1 or links[0].get("ifname")!="lo" or "UP" in links[0].get("flags",[]):raise RuntimeError("namespace is not pristine loopback-only")
    for family in ("-4","-6"):
        if json.loads(cmd(["ip",family,"-j","route","show","table","all"])):raise RuntimeError("namespace contains routes")

def sysread(key):
    return " ".join(pathlib.Path("/proc/sys",*key.split(".")).read_text().split())

def syswrite(key,value):
    if key not in SYS.values():raise RuntimeError("forbidden lab key")
    pathlib.Path("/proc/sys",*key.split(".")).write_text(value+"\n")

def qstate():
    return net03.qdisc_view(json.loads(cmd(["tc","-j","qdisc","show","dev","booslab0"])))

def transact(read,write,target):
    """Always restore known value, report independent readback; no host backend."""
    before=read()
    if before==target:return {"status":"SKIP_NO_CONTRAST","before":before,"candidate":target,"final":before,"restored":True,"write_attempts":0}
    attempts=0; changed=False; errors=[]; observed=None
    try:
        attempts+=1;write(target); observed=read();changed=observed==target
        if not changed:errors.append("candidate readback mismatch")
    except (RuntimeError,OSError,ValueError) as e:errors.append(str(e))
    finally:
        try:
            current=read()
            if current==target:
                attempts+=1;write(before)
            elif current!=before:errors.append("unexpected value; no blind overwrite")
        except (RuntimeError,OSError,ValueError) as e:errors.append("restore: "+str(e))
    try: final=read()
    except (RuntimeError,OSError,ValueError) as e:final=None;errors.append("final read: "+str(e))
    return {"status":"PASS" if changed and final==before and not errors else "FAIL","before":before,"candidate":target,"observed":observed,"final":final,"restored":final==before,"errors":errors,"write_attempts":attempts}

def child(parent,knob,candidate):
    report={"mode":"isolated-namespace","knob":knob,"host_writes":0,"namespace_verified":False,"status":"BLOCKED","write_attempts":0}
    try:
        target=desired(knob,candidate)
        guard(parent);report["namespace_verified"]=True
        if knob in SYS:
            key=SYS[knob]
            if knob=="bbr" and "bbr" not in sysread(KEY).split():raise RuntimeError("BBR not registered in lab; no module loading")
            report.update(transact(lambda:sysread(key),lambda v:syswrite(key,v),target))
        else:
            # Don't trigger automatic module loads from unknown host: only pre-existing modules.
            needed=["veth"]+(["sch_fq","sch_fq_codel"] if knob=="fq" else [])
            missing=[m for m in needed if not pathlib.Path("/sys/module",m).is_dir()]
            if missing:
                report["missing_preloaded_modules"]=missing
                raise RuntimeError("required modules not observed; no module loading")
            cmd(["ip","link","add","booslab0","type","veth","peer","name","booslab1"])
            # Interfaces remain down, no address, no routes, no external traffic.
            if knob=="link-mtu":
                def read():return str(json.loads(cmd(["ip","-j","link","show","dev","booslab0"]))[0]["mtu"])
                def write(v):cmd(["ip","link","set","dev","booslab0","mtu",v])
                report.update(transact(read,write,target))
            else:
                cmd(["tc","qdisc","replace","dev","booslab0","root","fq_codel"])
                before=qstate()
                if net03.simple_root(before)!="fq_codel":raise RuntimeError("did not establish known lab qdisc")
                def read():return net03.simple_root(qstate())
                def write(v):
                    if v not in ("fq","fq_codel"):raise RuntimeError("invalid qdisc")
                    cmd(["tc","qdisc","replace","dev","booslab0","root",v])
                report.update(transact(read,write,target))
                report["qdisc_exact_restored"]=qstate()==before
                if not report["qdisc_exact_restored"]:report["status"]="FAIL";report["restored"]=False
    except (OSError,RuntimeError,ValueError,KeyError,IndexError,subprocess.SubprocessError) as e:
        report["error"]=str(e);report["status"]="BLOCKED" if not report.get("write_attempts") else "FAIL"
    return report

def run_lab(knob,candidate,authorized):
    desired(knob,candidate)
    if not authorized:raise ValueError("--authorized required for isolated lab")
    if os.geteuid()==0:raise ValueError("Run as normal non-root user; never use sudo")
    if not shutil.which("unshare") or not shutil.which("ip"):raise ValueError("unshare/ip missing")
    # unshare execs only this fixed child; no arbitrary child command or host fallback.
    args=["unshare","--user","--map-root-user","--net","--",sys.executable,"-I","-B",str(ROOT/"net05.py"),"--child",namespace_id(),knob]
    if candidate is not None:args.append(candidate)
    before=namespace_id()
    try:
        p=subprocess.run(args,capture_output=True,text=True,timeout=35,check=False,env={"PATH":"/usr/sbin:/usr/bin:/sbin:/bin","LC_ALL":"C"})
        r=json.loads(p.stdout)
        if not isinstance(r,dict):raise ValueError("invalid child report")
    except (ValueError,OSError,subprocess.SubprocessError) as e:
        r={"status":"BLOCKED","mode":"isolated-namespace","error":str(e),"host_writes":0}
    r["parent_namespace_unchanged"]=namespace_id()==before
    r["permanent_apply"]=False
    if not r["parent_namespace_unchanged"]:r["status"]="FAIL"
    return r

def pinned_update(directory,digest,base):
    if not re.fullmatch(r"[a-f0-9]{64}",digest):raise ValueError("trusted manifest SHA256 required")
    manifest=pathlib.Path(directory)/"SHA256SUMS"
    if manifest.is_symlink() or not manifest.is_file() or hashlib.sha256(manifest.read_bytes()).hexdigest()!=digest:raise ValueError("trusted manifest pin mismatch")
    # Offline integrity only; pin must be independently obtained by user. No auto execute or update.
    return {**base.update_preview(directory),"caller_supplied_manifest_pin_matches":True,"auto_update":False}

def add_cli(sub):
    sub.add_parser("bbr-status")
    for name in ("lab-plan","lab-run"):
        a=sub.add_parser(name);a.add_argument("--knob",choices=KNOBS,required=True);a.add_argument("--candidate")
        if name=="lab-run":
            a.add_argument("--authorized",action="store_true");a.add_argument("--summary",action="store_true")
    a=sub.add_parser("update-check-pinned");a.add_argument("directory");a.add_argument("--manifest-sha256",required=True)
def dispatch(args,base):
    if args.cmd=="bbr-status":base.output(bbr_status(base.inventory(),base.run))
    elif args.cmd=="lab-plan":base.output(lab_plan(args.knob,args.candidate))
    elif args.cmd=="lab-run":
        report=run_lab(args.knob,args.candidate,args.authorized)
        if args.summary:
            import net06;net06.print_lab(report)
        else:base.output(report)
        if report["status"]!="PASS":raise SystemExit(2)
    elif args.cmd=="update-check-pinned":base.output(pinned_update(args.directory,args.manifest_sha256,base))
if __name__=="__main__":
    if len(sys.argv) not in (4,5) or sys.argv[1]!="--child":sys.exit(2)
    print(json.dumps(child(sys.argv[2],sys.argv[3],sys.argv[4] if len(sys.argv)==5 else None),ensure_ascii=False))
