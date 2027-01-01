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
        for p,body,mode in (
            (launcher,'#!/bin/bash\nexec /bin/bash /opt/boos-vps-toolkit/boos --installed "$@"\n',0o755),
            (profile,'''# BOOS Toolkit: preserve original executable; Bash login sessions only.
if [ -n "${BASH_VERSION:-}" ] && [[ $- == *i* ]] && ! alias boos >/dev/null 2>&1 && ! declare -F boos >/dev/null; then
  boos(){ /usr/local/bin/boos-toolkit "$@"; }
  export -n -f boos
fi
''',0o644)):
            fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,mode)
            made.append(p)
            with os.fdopen(fd,"w") as f:f.write(body);f.flush();os.fsync(f.fileno());os.fchmod(f.fileno(),mode)
    except BaseException:
        # Exclusive creation above means only our artifacts are removed, not pre-existing services.
        for p in reversed(made):
            if p==dest:shutil.rmtree(p)
            else:p.unlink()
        raise
if __name__=="__main__":
    if os.geteuid()!=0 or len(sys.argv)!=2:sys.exit("root and verified stage required")
    publish(P(sys.argv[1]))
