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
    backup=root/"opt/boos-vps-toolkit.pre-stable"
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
    backup=root/"opt/boos-vps-toolkit.pre-stable"
    for path in (dest,backup):check(path)
    if verify_old is None:raise ValueError("old checkout verification required")
    verify_old(backup)
    for p,body,mode in entrypoints(root):
        check(p.parent)
        st=p.lstat()
        if not stat.S_ISREG(st.st_mode) or st.st_mode&0o022 or p.read_text()!=body:raise ValueError("unknown entrypoint")
        if root==P("/") and st.st_uid!=0:raise ValueError("unsafe entrypoint")
    exchange(dest,backup)

LEGACY_MANIFESTS = {'6413ce49a24a1ebb0636d8aa53e9af086fb57dd8995841bc79524dfc0b785744': '1.0.0-dev.4', '402f7d23ace518f502604aaf925531da4c8fe50ec5ff780179004bb0e517c63b': '1.0.0-rc.1', '886bf4e35341230a8dc7f520f859987c441b6ba41b81b202d15d201f0e987263': '1.0.0-rc.2', '4741cc9f92519eefd7374af5e98427da1c0777d7228f9587974ed40905f38e51': '1.0.0-rc.3', '912a8aecc503f27020ad1d1dace97e8dcba1f1641b1ed98090988a56149db966': '1.0.0-rc.4', '8e0ed37642f4280daa31d2a9e7fdf5d57060159dbd60430e5d36a3d273e7bbef': '1.0.0-rc.5', 'ae50e12c8fe61cb994566f4e0beff9fd2cd1e9c69a27a42b1fd5548616a669ef': '1.0.0-rc.5'}

def verify_legacy(dest,owner=0):
    import hashlib
    manifest=dest/"SHA256SUMS"
    st=manifest.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_uid!=owner or st.st_mode&0o022:raise ValueError("unsafe old manifest")
    expected=LEGACY_MANIFESTS.get(hashlib.sha256(manifest.read_bytes()).hexdigest())
    if expected is None:raise ValueError("unknown old checkout; only verified dev.4/RC1–5 can migrate")
    for line in manifest.read_text().splitlines():
        h,rel=line.split("  ",1);p=dest/rel
        st=p.lstat()
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=owner or st.st_mode&0o022 or hashlib.sha256(p.read_bytes()).hexdigest()!=h:raise ValueError("old checkout integrity mismatch")
        for parent in p.parents:
            if parent==dest:break
            st=parent.lstat()
            if not stat.S_ISDIR(st.st_mode) or st.st_uid!=owner or st.st_mode&0o022:raise ValueError("unsafe legacy directory")
    if (dest/"VERSION").read_text().strip()!=expected:raise ValueError("legacy version mismatch")

if __name__== "__main__":
    if os.geteuid()!=0 or len(sys.argv) not in (2,3):sys.exit("root and verified stage required")
    if len(sys.argv)==3 and sys.argv[2]=="--migrate":
        migrate(P(sys.argv[1]),verify_old=verify_legacy)
    elif len(sys.argv)==2 and sys.argv[1]=="--restore-base":restore_legacy(verify_old=verify_legacy)
    elif len(sys.argv)==2:publish(P(sys.argv[1]))
    else:sys.exit("invalid mode")
