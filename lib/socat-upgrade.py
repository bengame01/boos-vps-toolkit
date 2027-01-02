#!/usr/bin/env python3
"""Serialize the bundled installer with the upstream Socat manager lock."""
import fcntl,os,pathlib,stat,subprocess,sys

def run_locked(bundle,lock,uid=0,runner=subprocess.run):
    fd=os.open(lock,os.O_WRONLY|os.O_CREAT|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
    with os.fdopen(fd,"wb") as stream:
        st=os.fstat(stream.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=uid or st.st_mode&0o022:
            raise ValueError("Unsafe Socat manager lock")
        fcntl.flock(stream,fcntl.LOCK_EX|fcntl.LOCK_NB)
        current=os.stat(lock,follow_symlinks=False)
        if (current.st_dev,current.st_ino)!=(st.st_dev,st.st_ino):
            raise ValueError("Socat manager lock changed")
        return runner(["/bin/bash","-c",'source "$1/lib/bridge.sh"; source "$1/lib/module-install.sh"; module_socat_install "$1"',"boos-socat-upgrade",str(bundle)]).returncode

if __name__=="__main__":
    if len(sys.argv)!=2 or os.geteuid()!=0:sys.exit(2)
    try:sys.exit(run_locked(pathlib.Path(sys.argv[1]),"/run/lock/bens-socat-dual.lock"))
    except (OSError,ValueError) as e:
        print("Socat upgrade deferred:",e,file=sys.stderr);sys.exit(3)
