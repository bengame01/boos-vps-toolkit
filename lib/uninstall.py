#!/usr/bin/env python3
"""Permanently remove only verified Toolkit artifacts. Never remove modules."""
import contextlib
import fcntl
import importlib.util
import json
import os
from pathlib import Path
import stat
import re
import shutil
import subprocess
import sys
import tempfile

BUNDLE=Path(__file__).resolve().parents[1]
def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod
installer=load("boos_installer",BUNDLE/"lib/install-local.py")
updater=load("boos_verifier",BUNDLE/"updater.py")
P=Path

@contextlib.contextmanager
def locked(path,owner):
    fd=os.open(path,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"r+") as f:
        s=os.fstat(f.fileno())
        if not stat.S_ISREG(s.st_mode) or s.st_uid!=owner or s.st_mode&0o022:
            raise ValueError("unsafe lock")
        fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        yield

def check_ssh(state,check,owner):
    if installer.absent(state):return
    check(state)
    journal=state/"transaction.json"
    if installer.absent(journal):return
    st=installer.known_file(journal,owner=owner)
    if st.st_mode&0o077 or st.st_size>2*1024*1024:raise ValueError("SSH journal 未核實")
    j=json.loads(journal.read_text())
    if not isinstance(j,dict) or j.get("phase") not in ("confirmed","rolled_back","failed"):
        raise ValueError("SSH 回滾未完成；先經 01 確認或回滾")

def put_file(path,body,mode):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,mode)
    with os.fdopen(fd,"w") as f:
        f.write(body);f.flush();os.fsync(f.fileno());os.fchmod(f.fileno(),mode)

def mount_paths():
    # Linux mountinfo captures bind mounts too, even when st_dev is unchanged.
    def unescape(value):
        return re.sub(r"\\([0-7]{3})",lambda m:chr(int(m.group(1),8)),value)
    with open("/proc/self/mountinfo",encoding="utf-8") as f:
        return [P(unescape(line.split()[4])) for line in f]

def safe_tree(path,check):
    check(path)
    if not stat.S_ISDIR(path.lstat().st_mode):raise ValueError("not a directory")
    if not shutil.rmtree.avoids_symlink_attacks:
        raise ValueError("目前平台無安全目錄刪除支援")
    for m in mount_paths():
        if m==path or path in m.parents:raise ValueError("存在掛載點；拒絕剷除："+str(m))
    dev=path.lstat().st_dev
    def fail(e):raise e
    for base,dirs,files in os.walk(path,followlinks=False,onerror=fail):
        for name in dirs+files:
            p=P(base)/name
            st=p.lstat()
            if not stat.S_ISLNK(st.st_mode) and st.st_dev!=dev:
                raise ValueError("跨檔案系統；拒絕剷除："+str(p))

def prior_backups(root,check,owner,verify,verify_legacy):
    opt=root/"opt"
    expected={str(p.relative_to(root)):(body,mode) for p,body,mode in installer.entrypoints(root)}
    expected["usr/local/sbin/boos"]=(installer.ROOT_COMMAND,0o755)
    verified=[];skipped=[]
    legacy=opt/"boos-vps-toolkit.pre-stable"
    if not installer.absent(legacy):
        try:
            safe_tree(legacy,check);verify_legacy(legacy,owner=owner);verify(legacy);verified.append(legacy)
        except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError,updater.UpdateError):skipped.append(str(legacy))
    for backup in sorted(opt.glob("boos-vps-toolkit.removed-*")):
        try:
            if not re.fullmatch(r"boos-vps-toolkit\.removed-[a-z0-9_]{8}",backup.name):
                raise ValueError("unknown backup name")
            safe_tree(backup,check)
            if backup.stat().st_mode&0o777!=0o700:raise ValueError("unknown backup mode")
            if {p.name for p in backup.iterdir()}!={"checkout","entrypoints","entrypoints.json"}:
                raise ValueError("unknown backup layout")
            check(backup/"entrypoints");check(backup/"checkout")
            manifest=backup/"entrypoints.json"
            st=installer.known_file(manifest,owner=owner)
            if st.st_mode&0o777!=0o600 or st.st_size>4096:raise ValueError("unknown backup manifest")
            rows=json.loads(manifest.read_text())
            if not isinstance(rows,list) or len(rows)>3:raise ValueError("unknown backup entries")
            names=set();paths=set()
            for idx,row in enumerate(rows):
                if not isinstance(row,dict) or set(row)!={"path","mode","backup"}:raise ValueError("unknown backup record")
                rel=row["path"];name=row["backup"]
                if rel not in expected or rel in paths or name!=str(idx):raise ValueError("unknown backup entry")
                body,mode=expected[rel]
                if row["mode"]!=mode:raise ValueError("unknown backup entry mode")
                st=installer.known_file(backup/"entrypoints"/name,body,owner)
                if st.st_mode&0o777!=0o600:raise ValueError("unknown backup body mode")
                names.add(name);paths.add(rel)
            if {p.name for p in (backup/"entrypoints").iterdir()}!=names:
                raise ValueError("unknown backup files")
            verify(backup/"checkout")
            verified.append(backup)
        except (OSError,ValueError,KeyError,TypeError,AttributeError,subprocess.SubprocessError,updater.UpdateError):
            skipped.append(str(backup))
    return verified,skipped

def uninstall(root=P("/"),check=installer.secure_dir,owner=0,verify=updater.verify,verify_legacy=installer.verify_legacy):
    base=root/"opt/boos-vps-toolkit"
    state=root/"var/lib/boos-toolkit-ssh-root"
    bbr_state=root/"var/lib/boos-toolkit-bbr"
    check(base);check(base.parent)
    safe_tree(base,check)
    check(base/".git")
    cache=base/".git/boos-toolkit-cache"
    cache.mkdir(mode=0o700,exist_ok=True)
    check(cache)
    with contextlib.ExitStack() as stack:
        stack.enter_context(locked(cache/"lock",owner))
        if not installer.absent(state):
            check(state)
            stack.enter_context(locked(state/"lock",owner))
        check_ssh(state,check,owner)
        if not installer.absent(bbr_state):
            check(bbr_state)
            stack.enter_context(locked(bbr_state/"lock",owner))
            journal=bbr_state/"transaction.json"
            if not installer.absent(journal):
                st=installer.known_file(journal,owner=owner)
                if st.st_mode&0o077 or st.st_size>1024*1024:raise ValueError("BBR journal 未核實")
                j=json.loads(journal.read_text())
                if not isinstance(j,dict) or j.get("phase")!="applied":
                    raise ValueError("BBR 回滾未完成；先經 04 還原")
        verify(base)
        safe_tree(base,check)
        old_backups,skipped=prior_backups(root,check,owner,verify,verify_legacy)
        candidates=list(installer.entrypoints(root))
        candidates.append((root/"usr/local/sbin/boos",installer.ROOT_COMMAND,0o755))
        entries=[]; kept=[]
        for p,body,mode in candidates:
            check(p.parent)
            if installer.absent(p):continue
            try:
                st=installer.known_file(p,body,owner)
                if st.st_mode&0o777!=mode:raise ValueError("unknown mode")
                entries.append((p,body,mode,st.st_dev,st.st_ino))
            except (OSError,ValueError,UnicodeError):
                kept.append(str(p))
        # The canonical launcher/profile must not point at a removed checkout
        # with unknown content; stop rather than guessing their purpose.
        if any(str(p) in kept for p,_,_ in candidates[:2]):
            raise ValueError("Toolkit 原入口曾被修改；不移除，請先核對")
        # Temporarily detach into a private same-filesystem deletion staging area.
        # No backup is kept after successful purge. Reversible until deletion starts.
        stage=P(tempfile.mkdtemp(prefix=".boos-toolkit-purge-",dir=base.parent))
        removed=[];moved=[]
        try:
            for original in [base,*old_backups]:
                target=stage/original.name
                os.rename(original,target);moved.append((original,target))
            for p,body,mode,dev,ino in entries:
                st=installer.known_file(p,body,owner)
                if (st.st_dev,st.st_ino,st.st_mode&0o777)!=(dev,ino,mode):
                    raise ValueError("entry changed during uninstall")
                p.unlink();removed.append((p,body,mode))
            safe_tree(stage,check)
        except BaseException:
            for original,target in reversed(moved):
                if installer.absent(original):os.rename(target,original)
            for p,body,mode in reversed(removed):
                if installer.absent(p):put_file(p,body,mode)
            if not any(stage.iterdir()):stage.rmdir()
            raise
        try:
            shutil.rmtree(stage)
        except (OSError,KeyboardInterrupt) as e:
            # Deletion may already be partial; never restore a damaged checkout.
            raise ValueError("剷除未完成，可能有殘留："+str(stage)+"；"+str(e)) from e
        return kept,skipped

def main():
    if len(sys.argv)!=1 or os.geteuid()!=0 or not sys.stdin.isatty() or not sys.stdout.isatty():
        print("只限已安裝 root 互動管理入口。",file=sys.stderr);return 2
    print("只解除安裝 BOOS VPS Toolkit；保留 Socat、DDNS、SSH、其他服務及原設定。")
    print("請先退出其他 Toolkit 選單；永久刪除已核實 Toolkit 程式、版本快取及自身舊備份，無法由 Toolkit 回滾；保留 SSH 回滾記錄。")
    try:
        choice=input("1. 完全解除安裝 / 0. 返回選單 / 00. 完全退出 Toolkit：").strip()
        if choice=="00":return 90
        if choice!="1":return 4
        kept,skipped=uninstall()
        print("現有 Toolkit 已解除安裝；不保留本次程式備份。" if skipped or kept else "Toolkit 已完全解除安裝；不保留程式備份。")
        for path in kept:print("保留未知同名指令："+path)
        for path in skipped:print("未核實舊備份，不擅自刪除："+path)
        print("重新登入 SSH 可清除舊 Bash function；原 Socat 入口 /usr/local/bin/boos 不變。")
        return 0
    except KeyboardInterrupt:
        print("解除安裝停止",file=sys.stderr);return 130
    except (OSError,ValueError,KeyError,TypeError,EOFError,subprocess.SubprocessError,updater.UpdateError) as e:
        print("解除安裝停止："+str(e),file=sys.stderr)
        return 2
if __name__=="__main__":sys.exit(main())
