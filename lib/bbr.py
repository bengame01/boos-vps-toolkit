#!/usr/bin/env python3
"""Explicit BBR/fq runtime or boot defaults; no tc replacement or system-wide reload."""
import fcntl
import fnmatch
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
from contextlib import contextmanager

KEYS=("net.ipv4.tcp_congestion_control","net.core.default_qdisc")
TARGET=["bbr","fq"]
CONF="etc/sysctl.d/99-boos-toolkit-bbr.conf"
MODULES="etc/modules-load.d/99-boos-toolkit-bbr.conf"
VALID=re.compile(r"[A-Za-z0-9_-]{1,40}\Z")
class Refusal(Exception):pass

def execute(*argv):
    return subprocess.check_output(argv,text=True,stderr=subprocess.PIPE,timeout=15).strip()
class Host:
    def read(self):return [execute("/usr/sbin/sysctl","-n",k) for k in KEYS]
    def available(self):return execute("/usr/sbin/sysctl","-n","net.ipv4.tcp_available_congestion_control").split()
    def write(self,k,v):execute("/usr/sbin/sysctl","-w",k+"="+v)
    def load(self):execute("/usr/sbin/modprobe","tcp_bbr")
    def loaded(self):
        return {l.split()[0] for l in Path("/proc/modules").read_text().splitlines() if l.split()}
    def qdiscs(self):
        try:return execute("/usr/sbin/tc","qdisc","show")
        except (OSError,subprocess.SubprocessError):return "未能取得現有網卡 qdisc"

def check_dir(path,owner):
    for p in (path,*path.parents):
        s=p.lstat()
        if not stat.S_ISDIR(s.st_mode) or s.st_uid!=owner or s.st_mode&0o022:raise Refusal("不安全目錄："+str(p))

def absent(p):return not os.path.lexists(p)
def secure_read(p,owner,private=False):
    s=p.lstat()
    if not stat.S_ISREG(s.st_mode) or s.st_uid!=owner or s.st_mode&0o022 or (private and s.st_mode&0o077) or s.st_size>1024*1024:
        raise Refusal("未核實檔案："+str(p))
    return p.read_text()
def put(p,body,mode,replace=False):
    fd,name=tempfile.mkstemp(prefix=".boos-bbr-",dir=p.parent)
    try:
        with os.fdopen(fd,"w") as f:
            f.write(body);f.flush();os.fsync(f.fileno());os.fchmod(f.fileno(),mode)
        if replace:os.replace(name,p)
        else:os.link(name,p,follow_symlinks=False)
    finally:
        if os.path.lexists(name):os.unlink(name)

class Manager:
    def __init__(self,root=Path("/"),host=None,owner=0,check=check_dir):
        self.root=root;self.host=host or Host();self.owner=owner;self.check=check
        self.state=root/"var/lib/boos-toolkit-bbr";self.journal=self.state/"transaction.json"
    def directory(self,p):self.check(p,self.owner)
    @contextmanager
    def lock(self):
        self.directory(self.state.parent)
        self.state.mkdir(mode=0o700,exist_ok=True);self.directory(self.state)
        if self.state.stat().st_mode&0o077:raise Refusal("備份目錄須為 0700")
        fd=os.open(self.state/"lock",os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,"r+") as f:
            s=os.fstat(f.fileno())
            if not stat.S_ISREG(s.st_mode) or s.st_uid!=self.owner or s.st_mode&0o077:raise Refusal("鎖檔不安全")
            fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
            yield
    def current(self):
        v=self.host.read()
        if len(v)!=2 or not all(VALID.fullmatch(x) for x in v):raise Refusal("無法核實目前核心設定")
        return v
    def read_journal(self):
        if absent(self.journal):return None
        self.directory(self.state)
        j=json.loads(secure_read(self.journal,self.owner,True))
        if not isinstance(j,dict) or set(j)!={"phase","old","mode","files"} or j["phase"] not in ("pending","applied") or j["mode"] not in ("runtime","permanent") or not isinstance(j["old"],list) or len(j["old"])!=2 or not all(isinstance(v,str) and VALID.fullmatch(v) for v in j["old"]) or not isinstance(j["files"],dict):raise Refusal("未知備份格式")
        for k,v in j["files"].items():
            if k==CONF:
                allowed={"# BOOS Toolkit BBR/fq\n"+"\n".join(KEYS[i]+" = "+TARGET[i] for i in inds)+"\n" for inds in ((0,),(1,),(0,1))}
            elif k==MODULES:allowed={"# BOOS Toolkit BBR modules\n"+x+"\n" for x in ("tcp_bbr","sch_fq","tcp_bbr\nsch_fq")}
            else:raise Refusal("未知備份路徑")
            if v not in allowed:raise Refusal("未知備份內容")
        return j
    def save(self,j):put(self.journal,json.dumps(j,sort_keys=True)+"\n",0o600,replace=not absent(self.journal))
    def files_in(self,kind):
        dirs=["etc/"+kind+".d","run/"+kind+".d","usr/local/lib/"+kind+".d","usr/lib/"+kind+".d","lib/"+kind+".d"]
        for rel in dirs:
            p=self.root/rel
            if not p.is_dir():continue
            for f in sorted(p.glob("*.conf")):yield f,not rel.startswith("run/")
        if kind=="sysctl":
            p=self.root/"etc/sysctl.conf"
            if not absent(p):yield p,True
    def config_text(self,p):
        # Support the usual /etc/sysctl.d/99-sysctl.conf -> ../sysctl.conf and /dev/null masks.
        if p.is_symlink():
            p=p.resolve(strict=True)
            if p==Path("/dev/null"):return ""
            if self.root!=Path("/") and self.root not in p.parents:raise Refusal("不安全設定連結")
            allowed=[self.root/x for x in ("etc","run","usr/lib","usr/local/lib","lib")]
            if not any(a in p.parents for a in allowed):raise Refusal("不安全設定連結")
        return secure_read(p,self.owner)
    def persistent_plan(self):
        found=set();loaded_names=set()
        for p,durable in self.files_in("sysctl"):
            for raw in self.config_text(p).splitlines():
                line=raw.split("#",1)[0].split(";",1)[0].strip()
                if not line:continue
                if "=" not in line:
                    if any(fnmatch.fnmatchcase(k,line.lstrip("-").replace("/",".")) for k in KEYS):raise Refusal("不明 sysctl 規則："+str(p))
                    continue
                key,val=(x.strip() for x in line.split("=",1));key=key.lstrip("-").replace("/",".")
                for idx,k in enumerate(KEYS):
                    if fnmatch.fnmatchcase(k,key):
                        if key!=k or val!=TARGET[idx]:raise Refusal("已有衝突 sysctl 設定："+str(p))
                        if durable:found.add(idx)
        for p,durable in self.files_in("modules-load"):
            if durable:
                loaded_names.update(l.split("#",1)[0].strip() for l in self.config_text(p).splitlines())
        files={}
        if len(found)!=2:files[CONF]="# BOOS Toolkit BBR/fq\n"+"\n".join(KEYS[i]+" = "+TARGET[i] for i in range(2) if i not in found)+"\n"
        return files,loaded_names
    def verify_files(self,j,missing_ok=False):
        for rel,body in j["files"].items():
            p=self.root/rel;self.directory(p.parent)
            if absent(p) and missing_ok:continue
            if secure_read(p,self.owner)!=body:raise Refusal("設定已被其他管理員修改："+str(p))
    def set_values(self,values):
        # qdisc default first, then TCP algorithm; never touch existing tc qdisc.
        actual=self.current()
        for idx in (1,0):
            if actual[idx]!=values[idx]:self.host.write(KEYS[idx],values[idx])
        if self.current()!=values:raise Refusal("核心回讀未通過")
    def status(self):
        print("TCP："+self.current()[0]+"；預設 qdisc："+self.current()[1])
        print("核心可用 TCP："+ " ".join(self.host.available()))
        print(self.host.qdiscs())
        j=self.read_journal()
        print("Toolkit 交易："+(j["mode"]+" / "+j["phase"] if j else "無"))
        print("預設 qdisc 不代表現有網卡 qdisc；已建立 TCP 連線不強制切換。")
    def apply(self,permanent=False):
        with self.lock():
            legacy=self.root/"var/lib/boos-toolkit/runtime-bbr.previous"
            if not absent(legacy):raise Refusal("發現舊 BBR 備份，先人工核對；不覆蓋")
            previous=self.read_journal();before=self.current()
            if previous:
                if previous["phase"]!="applied":raise Refusal("有未完成交易，先還原")
                self.verify_files(previous)
                if before!=TARGET:raise Refusal("目前設定已變更，先人工核對")
                if previous["mode"]=="permanent" or not permanent:return "already"
            elif not permanent and before==TARGET:return "already"
            files,names=self.persistent_plan() if permanent else ({},set())
            if permanent:
                # Refuse collisions before any write or module load.
                for rel in (CONF,MODULES):
                    p=self.root/rel;self.directory(p.parent)
                    if not absent(p):raise Refusal("已有獨立設定檔，不覆蓋："+str(p))
            j={"phase":"pending","old":previous["old"] if previous else before,"mode":"permanent" if permanent else "runtime","files":files.copy()}
            self.save(j)
            created=[]
            try:
                if "bbr" not in self.host.available():self.host.load()
                if "bbr" not in self.host.available():raise Refusal("核心不支援 BBR")
                self.set_values(TARGET)
                if permanent:
                    modules=[m for m in ("tcp_bbr","sch_fq") if m in self.host.loaded() and m not in names]
                    if modules:files[MODULES]="# BOOS Toolkit BBR modules\n"+"\n".join(modules)+"\n"
                j["files"]=files;self.save(j)
                for rel,body in files.items():
                    p=self.root/rel
                    put(p,body,0o644);created.append(rel)
                j["phase"]="applied";self.save(j)
            except BaseException:
                # Do not overwrite other edits. Retain pending journal on failed recovery.
                try:
                    now=self.current()
                    if any(now[i] not in (before[i],TARGET[i]) for i in range(2)):raise Refusal("其他變更阻止回滾")
                    for rel in created:
                        p=self.root/rel
                        if secure_read(p,self.owner)!=files[rel]:raise Refusal("其他設定阻止回滾")
                    self.set_values(before)
                    for rel in created:(self.root/rel).unlink()
                    if previous:self.save(previous)
                    else:self.journal.unlink()
                except Exception as e:print("自動回滾未完成，保留交易："+str(e),file=sys.stderr)
                raise
            return "applied"
    def rollback(self):
        with self.lock():
            j=self.read_journal()
            if not j:return False
            now=self.current()
            if any(now[i] not in (j["old"][i],TARGET[i]) for i in range(2)):raise Refusal("目前設定已被其他管理員修改")
            self.verify_files(j,missing_ok=j["phase"]=="pending")
            # Mark pending before mutating so an interrupted rollback can resume.
            j["phase"]="pending";self.save(j)
            self.set_values(j["old"])
            for rel in j["files"]:
                p=self.root/rel
                if not absent(p):
                    if secure_read(p,self.owner)!=j["files"][rel]:raise Refusal("設定有變更")
                    p.unlink()
            self.journal.unlink();return True

def menu():
    if len(sys.argv)!=1 or os.geteuid()!=0 or not sys.stdin.isatty() or not sys.stdout.isatty():return 2
    m=Manager()
    while True:
        print("\nBBR + FQ 網絡優化\n1. 一鍵啟用 BBR + FQ（即時）\n2. 永久啟用（開機生效）\n3. 檢查運行狀態\n4. 還原原有網絡設定\n0. 返回主選單\n00. 退出")
        op=input("選項：").strip()
        if op=="0":return 0
        if op=="00":return 90
        try:
            if op=="3":m.status()
            elif op in ("1","2","4"):
                print("只修改兩個核心預設值及必要自家啟動設定；不替換現有網卡 qdisc、不重啟。回滾不卸載核心模組。")
                c=input("1. 執行 / 0. 返回 / 00. 退出：").strip()
                if c=="00":return 90
                if c!="1":continue
                if op=="4":print("已還原" if m.rollback() else "沒有 Toolkit BBR 備份")
                else:print("已是所選模式，無需重複設定" if m.apply(op=="2")=="already" else "已套用；經核心回讀驗證")
            else:print("未知選項")
        except (Refusal,OSError,ValueError,TypeError,subprocess.SubprocessError) as e:print("操作停止："+str(e),file=sys.stderr)
if __name__=="__main__":
    try:sys.exit(menu())
    except EOFError:sys.exit(0)
    except KeyboardInterrupt:sys.exit(130)
