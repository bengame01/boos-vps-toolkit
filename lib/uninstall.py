#!/usr/bin/env python3
"""Detach only the Toolkit, with a private quarantine backup. Never remove modules."""
import contextlib
import fcntl
import importlib.util
import json
import os
from pathlib import Path
import stat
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

def uninstall(root=P("/"),check=installer.secure_dir,owner=0,verify=updater.verify):
    base=root/"opt/boos-vps-toolkit"
    state=root/"var/lib/boos-toolkit-ssh-root"
    check(base);check(base.parent)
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
        verify(base)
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
        backup=P(tempfile.mkdtemp(prefix="boos-vps-toolkit.removed-",dir=base.parent))
        removed=[];moved=False
        try:
            (backup/"entrypoints").mkdir(mode=0o700)
            for idx,(p,body,mode,_,_) in enumerate(entries):
                put_file(backup/"entrypoints"/str(idx),body,0o600)
            put_file(backup/"entrypoints.json",json.dumps([{"path":str(p.relative_to(root)),"mode":mode,"backup":str(idx)} for idx,(p,_,mode,_,_) in enumerate(entries)],indent=2)+"\n",0o600)
            # Both paths under /opt; atomic move preserves checkout including Git cache.
            os.rename(base,backup/"checkout");moved=True
            for p,body,mode,dev,ino in entries:
                st=installer.known_file(p,body,owner)
                if (st.st_dev,st.st_ino,st.st_mode&0o777)!=(dev,ino,mode):
                    raise ValueError("entry changed during uninstall")
                p.unlink();removed.append((p,body,mode))
        except BaseException:
            # No overwrite: on a concurrent root edit keep the private backup.
            if moved and installer.absent(base):os.rename(backup/"checkout",base)
            for p,body,mode in reversed(removed):
                if installer.absent(p):put_file(p,body,mode)
            raise
        return backup,kept

def main():
    if len(sys.argv)!=1 or os.geteuid()!=0 or not sys.stdin.isatty() or not sys.stdout.isatty():
        print("只限已安裝 root 互動管理入口。",file=sys.stderr);return 2
    print("只解除安裝 BOOS VPS Toolkit；保留 Socat、DDNS、SSH、其他服務及原設定。")
    print("請先退出其他 Toolkit 選單；備份會保留於 /opt，不刪除 SSH 回滾記錄。")
    try:
        if input("1. 解除安裝 / 0. 返回：").strip()!="1":return 4
        backup,kept=uninstall()
        print("Toolkit 已解除安裝。私人備份："+str(backup))
        for path in kept:print("保留未知同名指令："+path)
        print("重新登入 SSH 可清除舊 Bash function；原 Socat 入口 /usr/local/bin/boos 不變。")
        return 0
    except (OSError,ValueError,KeyError,TypeError,EOFError,KeyboardInterrupt,updater.UpdateError) as e:
        print("解除安裝停止："+str(e),file=sys.stderr)
        return 2
if __name__=="__main__":sys.exit(main())
