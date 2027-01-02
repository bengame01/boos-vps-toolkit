#!/usr/bin/env python3
"""SSH root public-key management. No password/private-key handling.
All writes are isolated to root authorized_keys, one optional drop-in and root-only state.
"""
import base64
import fcntl
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import pwd
import re
import stat
import subprocess
import sys
import tempfile

LIMIT=1024*1024
UNIT="boos-ssh-root-rollback"
SNIPPET=b"# BOOS SSH Root: public keys only\nPermitRootLogin prohibit-password\n"
KEY_TYPES={"ssh-ed25519","ssh-rsa","ecdsa-sha2-nistp256","ecdsa-sha2-nistp384","ecdsa-sha2-nistp521"}
class Refusal(Exception):pass

def checked_dir(path,owners):
    s=path.lstat()
    if not stat.S_ISDIR(s.st_mode) or s.st_uid not in owners or s.st_mode&0o022:
        raise Refusal("不安全目錄："+str(path))

def read_file(path,owners,missing=False):
    if not os.path.lexists(path):
        if missing:return None
        raise Refusal("找不到："+str(path))
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as f:
        s=os.fstat(f.fileno())
        if not stat.S_ISREG(s.st_mode) or s.st_uid not in owners or s.st_mode&0o022 or s.st_nlink!=1 or s.st_size>LIMIT:
            raise Refusal("不安全文件："+str(path))
        data=f.read(LIMIT+1)
        if len(data)>LIMIT:raise Refusal("文件太大")
    return {"data":base64.b64encode(data).decode(),"mode":stat.S_IMODE(s.st_mode),"uid":s.st_uid,"gid":s.st_gid}

def raw(s):
    return base64.b64decode(s["data"],validate=True) if s is not None else b""

def record(data,mode=0o600,uid=0,gid=0):
    return {"data":base64.b64encode(data).decode(),"mode":mode,"uid":uid,"gid":gid}

def atomic_file(path,value):
    if value is None:
        if os.path.lexists(path):path.unlink()
        return
    fd,tmp=tempfile.mkstemp(prefix=".boos-ssh-",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as f:
            f.write(raw(value));f.flush()
            os.fchmod(f.fileno(),value["mode"])
            os.fchown(f.fileno(),value["uid"],value["gid"])
            os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.lexists(tmp):os.unlink(tmp)

def run(args,timeout=15):
    env={"PATH":"/usr/sbin:/usr/bin:/sbin:/bin","LC_ALL":"C"}
    r=subprocess.run(args,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=timeout,text=True)
    if r.returncode:raise Refusal("命令失敗："+Path(args[0]).name)
    return r.stdout

def connection(value):
    pieces=value.split()
    if len(pieces)!=4:raise Refusal("修改需要有效 SSH_CONNECTION；網頁終端先保持唯讀。")
    a,sp,b,dp=pieces
    try:
        a=str(ipaddress.ip_address(a));b=str(ipaddress.ip_address(b))
        if not 1<=int(sp)<=65535 or not 1<=int(dp)<=65535:raise ValueError()
    except ValueError:raise Refusal("SSH 連線資料不符")
    return a,int(sp),b,int(dp)

def context(c):
    a,_,b,port=c
    return f"user=root,host={a},addr={a},laddr={b},lport={port}"

def effective(c,runner=run):
    lines=runner(["/usr/sbin/sshd","-T","-C",context(c)]).splitlines()
    return dict(line.split(" ",1) for line in lines if " " in line)

def check_policy(p):
    if p.get("pubkeyauthentication")!="yes":raise Refusal("現有 PubkeyAuthentication 不是 yes；請人工核對。")
    if p.get("authenticationmethods") not in ("any","publickey"):raise Refusal("自訂 AuthenticationMethods；不修改。")
    paths=p.get("authorizedkeysfile","").split()
    if not any(x in (".ssh/authorized_keys","%h/.ssh/authorized_keys","/root/.ssh/authorized_keys") for x in paths):
        raise Refusal("現有 AuthorizedKeysFile 不包含標準 root key 路徑。")
    if p.get("permitrootlogin") not in ("no","prohibit-password","without-password"):
        raise Refusal("Root 政策不是 no 或公鑰專用；不自動更改現有登入策略。")

def key_identity(line):
    """Accept an unadorned key only; never discard source restrictions."""
    parts=line.strip().split(None,2)
    if len(parts)<2 or parts[0] not in KEY_TYPES:return None
    try:
        blob=base64.b64decode(parts[1],validate=True)
        if len(blob)<8 or len(blob)>16384:return None
        n=int.from_bytes(blob[:4],"big")
        if blob[4:4+n].decode("ascii")!=parts[0]:return None
    except (ValueError,UnicodeError):return None
    return parts[0],parts[1]

def source_keys(account,runner=run):
    if account not in ("ubuntu","admin"):raise Refusal("只接受 ubuntu/admin")
    u=pwd.getpwnam(account)
    home=Path(u.pw_dir)
    if not home.is_absolute() or home.resolve()!=home:raise Refusal("非標準來源家目錄")
    for parent in reversed(home.parents):checked_dir(parent,{0})
    checked_dir(home,{0,u.pw_uid});checked_dir(home/".ssh",{0,u.pw_uid})
    old=read_file(home/".ssh/authorized_keys",{0,u.pw_uid})
    result=[];seen=set()
    for line in raw(old).decode("utf-8",errors="strict").splitlines():
        ident=key_identity(line)
        if ident is None or ident in seen:continue
        # Ask OpenSSH to validate this exact key without printing key contents.
        with tempfile.NamedTemporaryFile(mode="w",prefix="boos-public-key-") as f:
            f.write(" ".join(ident)+"\n");f.flush()
            try: fp=runner(["/usr/bin/ssh-keygen","-l","-E","sha256","-f",f.name]).split()
            except Refusal:continue
        if len(fp)<2 or not fp[1].startswith("SHA256:"):continue
        result.append((ident,fp[1]));seen.add(ident)
    return result

def merged_keys(old,ident):
    data=raw(old)
    # Conservative duplicate detection also catches root keys with options; never bypass existing restrictions.
    for line in data.splitlines():
        if line.lstrip().startswith(b"#"):continue
        if ident[1].encode() in line.split():
            raise Refusal("此公鑰已在 root 設定中（可能有限制），不新增或改寫。")
    new=data+(b"\n" if data and not data.endswith(b"\n") else b"")+(" ".join(ident)+"\n").encode()
    if len(new)>LIMIT:raise Refusal("root key 文件超過上限")
    return record(new,old["mode"] if old else 0o600,old["uid"] if old else 0,old["gid"] if old else 0)

def enabling_allowed(policy,old,other=None):
    if policy.get("permitrootlogin")!="no":return False
    if any(l.strip() and not l.lstrip().startswith(b"#") for l in raw(old).splitlines()):
        raise Refusal("Root 登入已關閉但已有公鑰；避免啟用未知舊公鑰，請人工核對。")
    standard={".ssh/authorized_keys","%h/.ssh/authorized_keys","/root/.ssh/authorized_keys",".ssh/authorized_keys2","%h/.ssh/authorized_keys2","/root/.ssh/authorized_keys2"}
    if not set(policy.get("authorizedkeysfile","").split())<=standard:
        raise Refusal("非單一已核實 root key 路徑；不啟用 Root。")
    if any(l.strip() and not l.lstrip().startswith(b"#") for l in raw(other).splitlines()):raise Refusal("另一個 root 公鑰文件已有內容；不啟用。")
    if policy.get("hostbasedauthentication","no")!="no" or policy.get("gssapiauthentication","no")!="no":raise Refusal("另有非公鑰認證方式；不自動啟用。")
    if policy.get("authorizedkeyscommand","none")!="none" or policy.get("trustedusercakeys","none")!="none":
        raise Refusal("自訂公鑰命令或 CA；不自動啟用 Root。")
    return True

class Manager:
    def __init__(self,root=Path("/"),runner=run,owner=0):
        self.root=root;self.runner=runner;self.owner=owner
        self.keys=root/"root/.ssh/authorized_keys"
        self.drop=root/"etc/ssh/sshd_config.d/00-boos-root-key.conf"
        self.state=root/"var/lib/boos-toolkit-ssh-root"
        self.journal=self.state/"transaction.json"
    def dirs(self):
        for p in (self.root/"root",self.root/"etc",self.root/"etc/ssh",self.root/"var",self.root/"var/lib"):
            checked_dir(p,{self.owner})
        if os.path.lexists(self.keys.parent):checked_dir(self.keys.parent,{self.owner})
        if os.path.lexists(self.drop.parent):checked_dir(self.drop.parent,{self.owner})
    def setup_state(self):
        self.dirs()
        self.state.mkdir(mode=0o700,exist_ok=True)
        checked_dir(self.state,{self.owner})
        if self.state.stat().st_mode&0o077:raise Refusal("備份目錄不是私人 0700")
    def lock(self):
        self.setup_state()
        fd=os.open(self.state/"lock",os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
        f=os.fdopen(fd,"r+")
        s=os.fstat(f.fileno())
        if not stat.S_ISREG(s.st_mode) or s.st_uid!=self.owner or s.st_mode&0o077:
            f.close();raise Refusal("鎖文件不安全")
        fcntl.flock(f,fcntl.LOCK_EX);return f
    def read_journal(self):
        r=read_file(self.journal,{self.owner},missing=True)
        return json.loads(raw(r)) if r else None
    def save(self,j):
        atomic_file(self.journal,record(json.dumps(j,sort_keys=True).encode(),uid=self.owner,gid=os.getgid()))
    def service(self):
        opts=read_file(self.root/"etc/default/ssh",{self.owner},missing=True)
        if opts:
            for line in raw(opts).decode("utf-8").splitlines():
                if line.strip().startswith("SSHD_OPTS=") and line.strip().split("=",1)[1].strip() not in ("",'""',"''"):
                    raise Refusal("自訂 SSHD_OPTS；不修改。")
        for svc in ("ssh.service","sshd.service"):
            try:
                if self.runner(["/usr/bin/systemctl","is-active",svc]).strip()=="active":
                    cmd=self.runner(["/usr/bin/systemctl","show","-p","ExecStart","--value",svc])
                    if "/usr/sbin/sshd" not in cmd or re.search(r"(?:^|\s)-(?:f|o)(?:\s|[^;]*)",cmd):
                        raise Refusal("自訂 sshd 執行參數；不修改。")
                    return svc
            except Refusal:continue
        raise Refusal("找不到已核實且運行中的 SSH systemd 服務。")
    def validate(self,c):
        self.runner(["/usr/sbin/sshd","-t"])
        p=effective(c,self.runner);check_policy(p);return p
    def current(self,p):return read_file(p,{self.owner},missing=True)
    def make_plan(self,ident,c):
        self.dirs()
        read_file(self.root/"etc/ssh/sshd_config",{self.owner})
        old=self.current(self.keys)
        if old and old["mode"]&0o077:raise Refusal("root authorized_keys 權限非私人；不修改。")
        if old and os.listxattr(self.keys,follow_symlinks=False):raise Refusal("root key 有額外屬性/ACL；不自動替換。")
        svc=self.service();policy=self.validate(c)
        enable=enabling_allowed(policy,old,self.current(self.keys.parent/"authorized_keys2") if policy.get("permitrootlogin")=="no" else None)
        changes={"keys":{"old":old,"new":merged_keys(old,ident)}}
        # Tests run unprivileged; actual writes are root-owned.
        for v in changes.values():
            v["new"]["uid"]=self.owner;v["new"]["gid"]=old["gid"] if old else os.getgid()
        if enable:
            checked_dir(self.drop.parent,{self.owner})
            if self.current(self.drop) is not None:raise Refusal("BOOS drop-in 已存在；不覆蓋。")
            changes["drop"]={"old":None,"new":record(SNIPPET,0o644,self.owner,os.getgid())}
        return {"phase":"pending","connection":list(c),"service":svc,"changes":changes,"made_ssh":not os.path.lexists(self.keys.parent)}
    def paths(self,j):
        for name,change in j["changes"].items():
            if name not in ("keys","drop"):raise Refusal("備份記錄不符")
            yield (self.keys if name=="keys" else self.drop),change
    def arm(self):
        self.runner(["/usr/bin/systemd-run","--unit="+UNIT,"--on-active=5min","--timer-property=AccuracySec=1s","/usr/bin/python3","-B",str(Path(__file__).resolve()),"--expire"])
    def disarm(self):
        try:self.runner(["/usr/bin/systemctl","stop",UNIT+".timer"])
        except Refusal:pass
    def apply(self,ident,c):
        with self.lock():
            previous=self.read_journal()
            if previous and previous["phase"] in ("pending","confirmed"):
                raise Refusal("已有未回滾交易；先確認或回滾，避免覆蓋備份。")
            j=self.make_plan(ident,c);self.save(j)
            try:self.arm()
            except BaseException:
                j["phase"]="failed";self.save(j);raise
            try:
                if j["made_ssh"]:self.keys.parent.mkdir(mode=0o700)
                self.dirs()
                for p,ch in self.paths(j):
                    if self.current(p)!=ch["old"]:raise Refusal("設定已變更；停止。")
                    atomic_file(p,ch["new"])
                p=self.validate(c)
                if p.get("permitrootlogin") not in ("prohibit-password","without-password"):raise Refusal("設定未生效。")
                if "drop" in j["changes"]:
                    self.runner(["/usr/bin/systemctl","reload",j["service"]])
                    if self.validate(c).get("permitrootlogin") not in ("prohibit-password","without-password"):raise Refusal("reload 後 Root 策略未通過驗證。")
            except BaseException:
                try:self.restore_locked(j)
                except BaseException:print("自動回滾未完成，請保留原連線及備份。",file=sys.stderr)
                raise
            return j
    def restore_locked(self,j):
        self.dirs()
        # Validate all paths before restoration. Never overwrite edits made after apply.
        for p,ch in self.paths(j):
            if self.current(p) not in (ch["old"],ch["new"]):raise Refusal("發現其他修改；拒絕覆蓋，需人工處理。")
        for p,ch in self.paths(j):
            if self.current(p)!=ch["old"]:atomic_file(p,ch["old"])
        if j["made_ssh"]:
            try:self.keys.parent.rmdir()
            except OSError:pass
        self.runner(["/usr/sbin/sshd","-t"])
        if "drop" in j["changes"]:self.runner(["/usr/bin/systemctl","reload",j["service"]])
        j["phase"]="rolled_back";self.save(j);self.disarm()
    def rollback(self,expire=False):
        with self.lock():
            j=self.read_journal()
            if not j or j["phase"] not in (("pending",) if expire else ("pending","confirmed")):return False
            self.restore_locked(j);return True
    def confirm(self,c):
        with self.lock():
            j=self.read_journal()
            if not j or j["phase"]!="pending":raise Refusal("沒有等待確認的操作。")
            if list(c)==j["connection"]:raise Refusal("必須由另一條直接 root SSH 連線確認。")
            for p,ch in self.paths(j):
                if self.current(p)!=ch["new"]:raise Refusal("設定已變更；拒絕確認。")
            p=self.validate(c)
            if p.get("permitrootlogin") not in ("prohibit-password","without-password"):raise Refusal("非公鑰專用 root 政策。")
            j["phase"]="confirmed";self.save(j);self.disarm()
    def status(self):
        for a in ("admin","ubuntu"):
            try:print(f"{a}: {len(source_keys(a,self.runner))} 個可選公鑰")
            except (Refusal,OSError,KeyError,UnicodeError):print(f"{a}: 未發現合適公鑰")
        try:
            c=connection(os.environ.get("SSH_CONNECTION",""));p=self.validate(c)
            print("Root SSH 政策："+p.get("permitrootlogin","unknown"))
        except (Refusal,OSError):print("Root SSH 生效設定未核實；不自動更改。")

def menu_input(prompt):
    value=input(prompt).strip()
    if value=="00":raise SystemExit(90)
    return value

def menu():
    if os.geteuid()!=0 or not sys.stdin.isatty() or not sys.stdout.isatty():raise Refusal("只限 root 互動終端")
    m=Manager();m.status()
    print("1. 選取現有公鑰並設定 Root 登入（5 分鐘回滾保護）\n2. 從新 root SSH 連線確認\n3. 還原上一筆 SSH 設定\n0. 返回選單\n00. 完全退出 Toolkit")
    op=menu_input("選項：")
    if op=="0":return
    if op=="3":
        if menu_input("1. 確認回滾 / 0. 返回選單 / 00. 完全退出 Toolkit：")=="1":print("已還原" if m.rollback() else "無可回滾交易")
        return
    c=connection(os.environ.get("SSH_CONNECTION",""))
    if op=="2":
        if os.environ.get("SUDO_USER") not in (None,"","root"):raise Refusal("請用直接 root SSH 登入，而非 sudo 切換。")
        m.confirm(c);print("已確認，停止限時回滾");return
    if op!="1":return
    choices=[]
    for a in ("admin","ubuntu"):
        try:choices.extend((a,k,fp) for k,fp in source_keys(a))
        except (Refusal,OSError,KeyError,UnicodeError):pass
    if not choices:raise Refusal("沒有合適公鑰。")
    for i,(a,k,fp) in enumerate(choices,1):print(f"{i}. {a} {fp}")
    n=menu_input("選取一個已核實屬於你嘅公鑰（0 返回選單 / 00 完全退出 Toolkit）：")
    if not n.isdecimal() or not 1<=int(n)<=len(choices):return
    a,k,fp=choices[int(n)-1]
    plan=m.make_plan(k,c)
    print(f"只新增所選公鑰 {fp}；原帳號及公鑰保留。"+("將啟用公鑰專用 Root 並 reload SSH。" if "drop" in plan["changes"] else "不修改 sshd 設定或 reload。"))
    print("保留本連線及 Console，5 分鐘內用新 root SSH 連線測試並選 01 → 2，否則由系統嘗試回滾。")
    if menu_input("1. 確認所選公鑰屬於你並執行 / 0. 返回選單 / 00. 完全退出 Toolkit：")!="1":return
    m.apply(k,c);print("已套用，等待新 root SSH 連線確認。")

if __name__=="__main__":
    try:
        if sys.argv[1:]==["--expire"]:
            if os.geteuid()!=0:raise Refusal("需 root")
            Manager().rollback(expire=True)
        elif not sys.argv[1:]:menu()
        else:raise Refusal("不支援參數")
    except KeyboardInterrupt:
        print("已退出 Toolkit",file=sys.stderr);sys.exit(130)
    except (Refusal,OSError,subprocess.SubprocessError,ValueError,EOFError) as e:
        print("SSH Root 操作停止："+str(e),file=sys.stderr);sys.exit(2)
