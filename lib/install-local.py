#!/usr/bin/env python3
"""Publish only the Toolkit's own checkout and two new paths; refuses collisions."""
import os, pathlib, stat, shutil, sys
P=pathlib.Path
def secure_dir(path):
    for p in [path,*path.parents]:
        st=p.lstat()
        if not stat.S_ISDIR(st.st_mode) or st.st_uid!=0 or st.st_mode&0o022:
            raise ValueError("unsafe parent: "+str(p))
def absent(path):
    return not os.path.lexists(path)
def entrypoints(root):
    launcher=root/"usr/local/bin/boos-toolkit"
    profile=root/"etc/profile.d/boos-toolkit.sh"
    return (
            (launcher,'#!/bin/bash\nexec /bin/bash /opt/boos-vps-toolkit/boos --installed "$@"\n',0o755),
            (profile,'''# BOOS Toolkit: preserve original executable; Bash login sessions only.
if [ -n "${BASH_VERSION:-}" ] && [[ $- == *i* ]] && ! alias boos >/dev/null 2>&1 && ! declare -F boos >/dev/null; then
  boos(){ /usr/local/bin/boos-toolkit "$@"; }
  export -n -f boos
fi
''',0o644))
def publish(stage,root=P("/"),check=secure_dir):
    dest=root/"opt/boos-vps-toolkit"
    launcher=root/"usr/local/bin/boos-toolkit"
    profile=root/"etc/profile.d/boos-toolkit.sh"
    for p in (dest,launcher,profile):
        check(p.parent)
        if not absent(p):raise FileExistsError(str(p))
    made=[]
    try:
        # Same-filesystem stage; reserve destination atomically and move children only into our new dir.
        dest.mkdir(mode=0o755);made.append(dest)
        for child in stage.iterdir():os.rename(child,dest/child.name)
        for p,body,mode in entrypoints(root):
            fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,mode)
            made.append(p)
            with os.fdopen(fd,"w") as f:f.write(body);f.flush();os.fsync(f.fileno());os.fchmod(f.fileno(),mode)
    except BaseException:
        # Exclusive creation above means only our artifacts are removed, not pre-existing services.
        for p in reversed(made):
            if p==dest:shutil.rmtree(p)
            else:p.unlink()
        raise
def exchange(a,b):
    import ctypes
    libc=ctypes.CDLL(None,use_errno=True)
    rename=libc.renameat2
    rename.argtypes=[ctypes.c_int,ctypes.c_char_p,ctypes.c_int,ctypes.c_char_p,ctypes.c_uint]
    rename.restype=ctypes.c_int
    if rename(-100,os.fsencode(a),-100,os.fsencode(b),2)!=0:
        err=ctypes.get_errno();raise OSError(err,os.strerror(err))

def migrate(stage,root=P("/"),check=secure_dir,verify_old=None):
    dest=root/"opt/boos-vps-toolkit"
    backup=root/"opt/boos-vps-toolkit.pre-rc1"
    check(dest.parent);check(dest);check(stage.parent)
    if not absent(backup):raise FileExistsError(str(backup))
    for path,body,mode in entrypoints(root):
        check(path.parent)
        st=path.lstat()
        if not stat.S_ISREG(st.st_mode) or st.st_mode&0o022 or path.read_text()!=body:raise ValueError("unknown entrypoint")
        if root==P("/") and st.st_uid!=0:raise ValueError("unsafe entrypoint")
    # Never execute code in the old checkout. Validate using current verifier and fixed manifest externally.
    if verify_old is None:raise ValueError("old checkout verification required")
    verify_old(dest)
    # Atomic exchange on Linux: no interval with missing active directory.
    # Reserve the backup name prior to exchange, on the same filesystem. 
    backup.mkdir(mode=0o700)
    try:
        os.rename(stage,backup)
    except BaseException:
        backup.rmdir();raise
    try:
        exchange(dest,backup)
    except BaseException:
        os.rename(backup,stage)
        raise
    return backup

def restore_legacy(root=P("/"),check=secure_dir,verify_old=None):
    dest=root/"opt/boos-vps-toolkit"
    backup=root/"opt/boos-vps-toolkit.pre-rc1"
    for path in (dest,backup):check(path)
    if verify_old is None:raise ValueError("old checkout verification required")
    verify_old(backup)
    for p,body,mode in entrypoints(root):
        check(p.parent)
        st=p.lstat()
        if not stat.S_ISREG(st.st_mode) or st.st_mode&0o022 or p.read_text()!=body:raise ValueError("unknown entrypoint")
        if root==P("/") and st.st_uid!=0:raise ValueError("unsafe entrypoint")
    exchange(dest,backup)

def verify_legacy(dest):
    import hashlib
    expected="6413ce49a24a1ebb0636d8aa53e9af086fb57dd8995841bc79524dfc0b785744"
    manifest=dest/"SHA256SUMS"
    if manifest.is_symlink() or hashlib.sha256(manifest.read_bytes()).hexdigest()!=expected: raise ValueError("only exact dev.4 checkout supported")
    for line in manifest.read_text().splitlines():
        h,rel=line.split("  ",1);p=dest/rel
        if p.is_symlink() or not p.is_file() or p.stat().st_uid!=0 or p.stat().st_mode&0o022 or hashlib.sha256(p.read_bytes()).hexdigest()!=h:raise ValueError("old checkout integrity mismatch")
        for parent in p.parents:
            if parent==dest:break
            secure_dir(parent)
    if (dest/"VERSION").read_text().strip()!="1.0.0-dev.4":raise ValueError("legacy version mismatch")

if __name__== "__main__":
    if os.geteuid()!=0 or len(sys.argv) not in (2,3):sys.exit("root and verified stage required")
    if len(sys.argv)==3 and sys.argv[2]=="--migrate":
        migrate(P(sys.argv[1]),verify_old=verify_legacy)
    elif len(sys.argv)==2 and sys.argv[1]=="--restore-base":restore_legacy(verify_old=verify_legacy)
    elif len(sys.argv)==2:publish(P(sys.argv[1]))
    else:sys.exit("invalid mode")
