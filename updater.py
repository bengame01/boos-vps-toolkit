#!/usr/bin/env python3
"""BOOS toolkit release-channel updater. Only its own verified cache changes."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile

BASE=Path(__file__).resolve().parent
REMOTE="https://github.com/bengame01/boos-vps-toolkit.git"
BRANCH=(BASE/"CHANNEL").read_text().strip()
if BRANCH not in ("develop","main"): raise RuntimeError("invalid channel")
MAX_BYTES=20*1024*1024
VERSION_PATTERN=re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(?:-(dev|rc)\.([1-9][0-9]*))?")
class UpdateError(Exception): pass

def version(path):
    s=(path/"VERSION").read_text().strip()
    m=VERSION_PATTERN.fullmatch(s)
    if not m: raise UpdateError("invalid version")
    a,b,c,stage,n=m.groups()
    return (int(a),int(b),int(c),{"dev":0,"rc":1,None:2}[stage],int(n or 0))

def verify(path):
    expected={}
    for line in (path/"SHA256SUMS").read_text().splitlines():
        m=re.fullmatch(r"([a-f0-9]{64})  (?:\./)?([A-Za-z0-9_.\-/]+)",line)
        if not m: raise UpdateError("bad manifest")
        h,n=m.groups()
        if Path(n).is_absolute() or ".." in Path(n).parts or n=="SHA256SUMS" or n in expected: raise UpdateError("bad path")
        expected[n]=h
    actual={}
    total=0
    for base,dirs,files in os.walk(path,followlinks=False):
        for name in dirs+files:
            p=Path(base)/name
            if p==path/".git": continue
            if p.is_symlink(): raise UpdateError("symlink not allowed")
        if Path(base)==path and ".git" in dirs: dirs.remove(".git")
        for name in files:
            p=Path(base)/name
            rel=p.relative_to(path).as_posix()
            if rel=="SHA256SUMS": continue
            if not p.is_file(): raise UpdateError("nonregular file")
            total+=p.stat().st_size
            if total>MAX_BYTES: raise UpdateError("release exceeds limit")
            actual[rel]=hashlib.sha256(p.read_bytes()).hexdigest()
    if actual!=expected: raise UpdateError("manifest mismatch")
    for name in ("toolkit-menu","boos","lib/bridge.sh","lib/module-install.sh","lib/operations.sh","preview.sh","install.sh"):
        subprocess.run(["/bin/bash","-n",str(path/name)],check=True,timeout=5,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    v=version(path)
    channel=(path/"CHANNEL").read_text().strip()
    if channel not in ("develop","main") or (channel=="main" and v[3]!=2) or (channel=="develop" and v[3]==2): raise UpdateError("version/channel mismatch")

def git(*args,timeout=15):
    env=os.environ.copy()
    env.update(GIT_TERMINAL_PROMPT="0",GCM_INTERACTIVE="never")
    return subprocess.check_output(["git","-C",str(BASE),"-c","core.hooksPath=/dev/null",*args],env=env,stderr=subprocess.DEVNULL,timeout=timeout,text=True).strip()

def checked_commit(value):
    if not re.fullmatch(r"[a-f0-9]{40}",value): raise UpdateError("invalid commit")
    return value

def archive(commit,target):
    # Accept only normal files/directories; prevent traversal, links, special files and oversized archives.
    tar=target.parent/"payload.tar"
    env=os.environ.copy(); env["GIT_TERMINAL_PROMPT"]="0"
    with tar.open("wb") as output:
        subprocess.run(["git","-C",str(BASE),"archive","--format=tar",commit],stdout=output,stderr=subprocess.DEVNULL,env=env,check=True,timeout=15)
    if tar.stat().st_size>MAX_BYTES: raise UpdateError("archive too big")
    with tarfile.open(tar) as tf:
        seen=set(); total=0
        for member in tf:
            p=Path(member.name)
            if p.is_absolute() or ".." in p.parts or not p.parts or member.name in seen: raise UpdateError("unsafe archive")
            seen.add(member.name); total+=member.size
            if total>MAX_BYTES or len(seen)>2000: raise UpdateError("archive limit")
            dest=target/p
            if member.isdir(): dest.mkdir(parents=True,exist_ok=True)
            elif member.isfile():
                dest.parent.mkdir(parents=True,exist_ok=True)
                with tf.extractfile(member) as src, dest.open("xb") as out: shutil.copyfileobj(src,out)
                dest.chmod(0o700 if member.mode&0o111 else 0o600)
            else: raise UpdateError("unsafe archive member")
    tar.unlink()

def cache_root():
    # Cache under this checkout's actual .git directory only; never take an arbitrary env path.
    if not (BASE/".git").is_dir() or (BASE/".git").is_symlink(): raise UpdateError("standalone copy; no automatic update")
    if git("remote","get-url","origin")!=REMOTE: raise UpdateError("unexpected origin")
    if git("rev-parse","--show-toplevel")!=str(BASE): raise UpdateError("not repository root")
    cache=BASE/".git"/"boos-toolkit-cache"
    cache.mkdir(mode=0o700,exist_ok=True)
    if cache.is_symlink() or cache.stat().st_uid!=os.geteuid() or cache.stat().st_mode&0o077: raise UpdateError("unsafe cache")
    return cache

def read_state(cache):
    path=cache/"STATE.json"
    if not path.exists(): return {"current":None,"previous":None,"hold":False}
    if path.is_symlink(): raise UpdateError("unsafe state")
    s=json.loads(path.read_text())
    if set(s)!={"current","previous","hold"} or type(s["hold"]) is not bool: raise UpdateError("bad state")
    for k in ("current","previous"):
        if s[k] is not None: checked_commit(s[k])
    return s

def write_state(cache,state):
    fd,tmp=tempfile.mkstemp(prefix="state-",dir=cache)
    try:
        with os.fdopen(fd,"w") as f:
            json.dump(state,f);f.flush();os.fsync(f.fileno())
        os.replace(tmp,cache/"STATE.json")
    finally:
        if os.path.exists(tmp):os.unlink(tmp)

def release_path(cache,commit):
    if commit is None: return BASE
    dest=cache/checked_commit(commit)
    if not os.path.lexists(dest) and commit==checked_commit(git("rev-parse","HEAD")): return BASE
    if not dest.is_dir() or dest.is_symlink():raise UpdateError("invalid release cache")
    verify(dest)
    if (dest/"CHANNEL").read_text().strip()!=BRANCH:raise UpdateError("channel mismatch")
    return dest

def cached(cache):
    current=read_state(cache)["current"]
    if current is None:return None,None
    return current,release_path(cache,current)

def rollback(cache):
    s=read_state(cache)
    if s["previous"] is None or s["previous"]==s["current"]:raise UpdateError("no previous verified release")
    target=release_path(cache,s["previous"])
    verify(target)
    write_state(cache,{"current":s["previous"],"previous":s["current"],"hold":True})
    return target

def update(cache,current,current_commit):
    # Fetch only configured release channel; don't change the worktree, remote branch, system services or user config.
    git("fetch","--no-tags","--no-recurse-submodules","origin","refs/heads/"+BRANCH,timeout=12)
    candidate=checked_commit(git("rev-parse","FETCH_HEAD"))
    if candidate==current_commit:
        state=read_state(cache)
        if state["hold"]:state["hold"]=False;write_state(cache,state)
        print("BOOS 已是最新版本。",file=sys.stderr); return current
    git("merge-base","--is-ancestor",current_commit,candidate)
    with tempfile.TemporaryDirectory(prefix="stage-",dir=cache) as temp:
        stage=Path(temp)/"payload"; stage.mkdir(mode=0o700)
        archive(candidate,stage); verify(stage)
        if (stage/"CHANNEL").read_text().strip()!=BRANCH: raise UpdateError("channel mismatch")
        if version(stage)<=version(current): raise UpdateError("version not newer")
        release=cache/candidate
        if release.exists():
            verify(release)
            if (release/"SHA256SUMS").read_bytes()!=(stage/"SHA256SUMS").read_bytes(): raise UpdateError("cache mismatch")
        else: os.rename(stage,release)
        write_state(cache,{"current":candidate,"previous":current_commit,"hold":False})
        print("BOOS 已升級至 "+(release/"VERSION").read_text().strip(),file=sys.stderr)
        return release

def main(args):
    installed=bool(args and args[0]=="--installed")
    if installed: args=args[1:]
    manual=args==["upgrade"]
    revert=args==["rollback"]
    auto=not args and sys.stdin.isatty()
    if args and args[0]=="--no-auto-update": args=args[1:]; auto=False
    current=BASE
    try:
        # Validate base checkout once; stale/edited checkout never runs silently.
        verify(BASE)
    except Exception:
        print("BOOS 完整性檢查失敗；拒絕執行。",file=sys.stderr); return 3
    try:
        cache=cache_root()
        with (cache/"lock").open("a") as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            current_commit=checked_commit(git("rev-parse","HEAD"))
            c,p=cached(cache)
            if p is not None:
                current_commit,current=c,p
            if revert:
                target=rollback(cache)
                print("BOOS 已回滾至 "+(target/"VERSION").read_text().strip()+"；暫停自動更新，手動 upgrade 可恢復。")
                return 0
            held=read_state(cache)["hold"]
            if auto and held: print("BOOS 回滾保護：暫停自動更新，手動 upgrade 恢復。",file=sys.stderr)
            if (auto and not held) or manual:
                try: current=update(cache,current,current_commit)
                except Exception:
                    print("BOOS 暫時未能升級（網絡、授權或版本校驗）；保留現有版本。",file=sys.stderr)
                    if manual:return 3
    except Exception:
        if manual or revert:
            print("BOOS 未能升級／回滾；請確認係已授權 Git clone 及快取權限。",file=sys.stderr);return 3
        if auto: print("BOOS 更新不可用，繼續使用已驗證本地版本。",file=sys.stderr)
    if manual or revert:return 0
    os.execv("/bin/bash",["/bin/bash",str(current/"toolkit-menu"),*(["--installed"] if installed else []),*args])
if __name__=="__main__":sys.exit(main(sys.argv[1:]))
