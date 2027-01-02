#!/usr/bin/env python3
"""ANTI-CC-03 read-only host telemetry; suggestions only, never firewall actions."""
import argparse
import datetime as dt
import fcntl
import json
import os
from pathlib import Path
import stat
import sys
import time

sys.dont_write_bytecode = True
# This module is invoked as a standalone script from its own directory.
from manager import secure_dir

VERSION = "1.0.0-dev.2"
DEFAULT_DIR = Path.home() / ".local/state/boos-anti-cc-monitor"
FIELDS = ("SyncookiesSent", "ListenOverflows", "ListenDrops", "TCPReqQFullDrop", "TCPSynRetrans")
CAP = 256 * 1024

def parse_pairs(text, header, wanted):
    lines = text.splitlines()
    for a,b in zip(lines, lines[1:]):
        x,y = a.split(),b.split()
        if x and y and x[0] == y[0] == header and len(x) == len(y):
            d = dict(zip(x[1:], y[1:]))
            result = {}
            for k in wanted:
                try:
                    n = int(d[k])
                    if n >= 0: result[k] = n
                except (ValueError, KeyError): pass
            return result
    return {}

def parse_cpu(text):
    line = next(x for x in text.splitlines() if x.startswith("cpu "))
    vals = list(map(int,line.split()[1:9]))
    if len(vals) != 8 or min(vals) < 0: raise ValueError("bad cpu")
    return sum(vals), vals[3]+vals[4]

def parse_mem(text):
    d = {}
    for line in text.splitlines():
        a = line.split()
        if len(a) == 3 and a[0] in ("MemTotal:", "MemAvailable:") and a[2] == "kB":
            d[a[0]] = int(a[1])
    total, avail = d["MemTotal:"], d["MemAvailable:"]
    if total <= 0 or not 0 <= avail <= total: raise ValueError("bad memory")
    return avail // 1024, round(100*avail/total,1)

def snapshot(root=Path("/proc"), clock=time.monotonic):
    # No subprocess, no sockets, no per-client addresses, no persistent service.
    def read(name): return (root/name).read_text()
    out={"t":clock(),"counters":{}, "cpu":None,"memory":None,"missing":[]}
    try: out["counters"] = parse_pairs(read("net/netstat"), "TcpExt:", FIELDS)
    except (OSError,ValueError): pass
    out["missing"].extend(k for k in FIELDS if k not in out["counters"])
    for key, file, parser in (("cpu","stat",parse_cpu),("memory","meminfo",parse_mem)):
        try: out[key]=parser(read(file))
        except (OSError,ValueError,KeyError,StopIteration): out["missing"].append(key)
    return out

class Review:
    def __init__(self):
        self.streak = 0
    def evaluate(self, old, new):
        elapsed = new["t"] - old["t"]
        rates={}
        if elapsed > 0:
            for k,v in new["counters"].items():
                p=old["counters"].get(k)
                if p is not None and v >= p: rates[k]=round((v-p)/elapsed,2)
        cpu=None
        if old["cpu"] and new["cpu"]:
            t0,i0=old["cpu"]; t1,i1=new["cpu"]
            if t1>t0 and 0<=i1-i0<=t1-t0: cpu=round(100*(1-(i1-i0)/(t1-t0)),1)
        mem=new["memory"]
        pressure=(cpu is not None and cpu>=90) or (mem is not None and (mem[0]<128 or mem[1]<10))
        # Host-wide counters are clues only. Require both independent symptoms
        # for three consecutive valid intervals; never infer attackers or sources.
        required=("SyncookiesSent","ListenDrops")
        valid=elapsed>0 and all(k in rates for k in required) and cpu is not None and mem is not None
        abnormal=valid and rates["SyncookiesSent"]>=5 and rates["ListenDrops"]>=1
        self.streak=self.streak+1 if abnormal and not pressure else 0
        if pressure: status, advice = "RESOURCE_PRESSURE", "降低監測頻率；維持 LEVEL 0，檢查資源"
        elif not valid: status, advice = "INSUFFICIENT_DATA", "資料不足或計數器重置；維持 LEVEL 0"
        elif self.streak>=3: status, advice = "REVIEW", "持續異常跡象；人工檢查端口及上游，再評估 LEVEL 1"
        elif abnormal: status, advice = "OBSERVE", "異常跡象，繼續觀察；維持 LEVEL 0"
        else: status, advice = "NORMAL_SAMPLE", "未觸發候選門檻；維持 LEVEL 0（非無攻擊證明）"
        return {"time":dt.datetime.now(dt.timezone.utc).isoformat(),"elapsed_s":round(elapsed,2),
                "status":status,"review_streak":self.streak,"rates_per_s":rates,"cpu_pct":cpu,
                "mem_available_mib":mem[0] if mem else None,"mem_available_pct":mem[1] if mem else None,
                "missing":new["missing"],"advice":advice,"effective_level":"UNCHANGED","mode":"READ_ONLY"}

def safe_file(path, flags):
    fd=os.open(path,flags|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
    st=os.fstat(fd)
    if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.geteuid() or st.st_mode&0o077 or st.st_nlink!=1:
        os.close(fd); raise ValueError("unsafe log or lock")
    return fd

class Log:
    def __init__(self,path): self.path=path; self.fd=None
    def __enter__(self):
        secure_dir(self.path,create=True)
        self.fd=safe_file(self.path/"monitor.lock",os.O_CREAT|os.O_RDWR)
        try: fcntl.flock(self.fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BaseException: os.close(self.fd); self.fd=None; raise
        return self
    def __exit__(self,*_):
        if self.fd is not None: os.close(self.fd)
    def append(self,record):
        raw=(json.dumps(record,ensure_ascii=False,separators=(",",":"))+"\n").encode()
        if len(raw)>CAP: raise ValueError("record too large")
        p=self.path/"events.jsonl"; prev=self.path/"events.1.jsonl"
        fd=safe_file(p,os.O_CREAT|os.O_WRONLY|os.O_APPEND)
        try:
            if os.fstat(fd).st_size+len(raw)>CAP:
                os.close(fd); fd=None
                if prev.exists() or prev.is_symlink():
                    check=safe_file(prev,os.O_RDONLY); os.close(check)
                os.replace(p,prev)
                fd=safe_file(p,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_APPEND)
            with os.fdopen(fd,"ab") as f:
                fd=None; f.write(raw); f.flush()
        finally:
            if fd is not None: os.close(fd)

def monitor(interval,duration,log=None):
    old=snapshot(); review=Review(); start=time.monotonic(); count=0
    next_interval=interval
    while True:
        remaining=duration-(time.monotonic()-start)
        if remaining<=0: break
        time.sleep(min(next_interval,remaining))
        new=snapshot(); result=review.evaluate(old,new); old=new
        if log: log.append(result)
        print(json.dumps(result,ensure_ascii=False),flush=True); count+=1
        next_interval=max(interval,60) if result["status"]=="RESOURCE_PRESSURE" else interval
    print(f"MONITOR_COMPLETE samples={count}; firewall unchanged",flush=True)

def main():
    p=argparse.ArgumentParser(description="BOOS ANTI-CC-03: read-only monitor; no firewall deployment")
    p.add_argument("--watch",action="store_true",help="explicit foreground continuous monitoring")
    p.add_argument("--seconds",type=int,default=None)
    p.add_argument("--interval",type=int,default=15)
    p.add_argument("--log-dir",type=Path,default=None,help="optional private rolling log directory")
    args=p.parse_args()
    duration=args.seconds if args.seconds is not None else (86400 if args.watch else args.interval)
    if not 5<=args.interval<=300 or not args.interval<=duration<=86400 or (not args.watch and duration>300):
        p.error("interval 5–300 seconds; snapshot <=300s, watch <=86400s")
    print(f"BOOS ANTI-CC {VERSION} | READ ONLY | duration={duration}s | no auto-block",flush=True)
    try:
        if args.log_dir:
            with Log(args.log_dir) as log: monitor(args.interval,duration,log)
        else: monitor(args.interval,duration)
    except KeyboardInterrupt:
        print("MONITOR_STOPPED; firewall unchanged",flush=True)
        return 0
    except (OSError,ValueError) as e:
        print("BLOCK:",e,file=sys.stderr); return 2
    return 0

if __name__=="__main__": sys.exit(main())
