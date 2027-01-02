#!/usr/bin/env python3
"""Pin current v1.0.8 menu and helper files, stage a new isolated preview, no install."""
import hashlib
import pathlib
import re
import shutil
import subprocess
import sys
ROOT=pathlib.Path(__file__).resolve().parents[1]
PINS={
"toolkit-menu":"7aac1bd01c93ecf1f994bdc80e828a04249cbece3c29c0fec9b6dda23e8f0fcc",
"VERSION":"326dd5d8641f399990de42def50ac29eb4c9222601c0a0a3fc3c947dd3bec65d",
"lib/bridge.sh":"6d547cb00c4daca87f6b311dde159b693adb2cfbb8fa6fbdafe6938b099fbc69",
"lib/module-install.sh":"06b0d067eb6c063e93519bcb28301239dc20edd256acce3e1ebb5482389f3b4d"}
MODULES=("boos-network.py","net02.py","net03.py","net04.py","net05.py","net06.py")
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def patch_menu(s, digests):
    pattern=r"(?ms)^    18\|network-optimizer\)\n.*?^      ;;$"
    if len(re.findall(pattern,s))!=1: raise ValueError("18 anchor changed")
    block=['    18|network-optimizer)', '      local module="$BUNDLE/vendor/network-optimizer-net06"']
    for name in MODULES:
        block.append(f'      bridge_file_sha "$module/{name}" {digests[name]} || {{ echo "NET-06 integrity check failed" >&2; return 3; }}')
    block.append("""      /usr/bin/python3 -I -B -c 'import runpy,sys; from pathlib import Path; p=Path(sys.argv.pop(1)); sys.path.insert(0,str(p.parent)); runpy.run_path(str(p),run_name="__main__")' "$module/boos-network.py" menu""")
    block.append('      ;;')
    return re.sub(pattern,lambda _: "\n".join(block),s,count=1)
def stage(src,dst):
    src=src.resolve(); dst=dst.absolute()
    if dst.exists() or dst.is_symlink() or not dst.parent.is_dir() or src in dst.resolve().parents: raise ValueError("new separate preview directory required")
    for n,h in PINS.items():
        p=src/n
        if not p.is_file() or any(x.is_symlink() for x in (p,*p.parents) if x!=src.parent) or sha(p)!=h: raise ValueError("Toolkit file mismatch: "+n)
    dst.mkdir(mode=0o700)
    try:
        for n in PINS:
            target=dst/n; target.parent.mkdir(exist_ok=True,parents=True); shutil.copyfile(src/n,target)
        vendor=dst/"vendor"/"network-optimizer-net06";vendor.mkdir(parents=True)
        for n in MODULES: shutil.copyfile(ROOT/n,vendor/n)
        menu=dst/"toolkit-menu"; text=patch_menu(menu.read_text(),{n:sha(vendor/n) for n in MODULES})
        # Preview ONLY: prevent calling other toolkit actions, including inherited installer/updater.
        marker='if [[ ${1:-} == --installed ]]; then'
        if text.count(marker)!=1: raise ValueError("entry anchor changed")
        text=text.replace(marker,'''if [[ $# != 1 || ( ${1:-} != 18 && ${1:-} != network-optimizer ) ]]; then
  echo 'NET-06 isolated preview: only 18 / network-optimizer permitted' >&2
  exit 2
fi
'''+marker,1)
        menu.write_text(text)
        subprocess.run(["/bin/bash","-n",str(menu)],check=True,timeout=5)
    except BaseException:
        shutil.rmtree(dst);raise
    print("隔離預覽，無安裝：bash",dst/"toolkit-menu","18")
if __name__=="__main__":
    if len(sys.argv)!=3:sys.exit("Usage: stage-preview.py SOURCE NEW_PREVIEW_DIRECTORY")
    try:stage(pathlib.Path(sys.argv[1]),pathlib.Path(sys.argv[2]))
    except (ValueError,OSError,subprocess.SubprocessError) as e:sys.exit("ABORT: "+str(e))
