#!/usr/bin/env python3
"""Stage NET-03 in a NEW local Toolkit RC1 copy. No deployment, no Git writes."""
import hashlib, pathlib, re, shutil, sys, subprocess, tempfile, os
BASE_MANIFEST_SHA="402f7d23ace518f502604aaf925531da4c8fe50ec5ff780179004bb0e517c63b"
BASE_TREE="7946450883064b467407fbb26a7d7a77daf8d9c2"
ROOT=pathlib.Path(__file__).resolve().parents[1]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def checked(p, root):
    # Reject symlink file and intermediate symlink path components.
    for q in [p,*p.parents]:
        if q==root.parent:break
        if q.is_symlink():raise ValueError("symlink rejected")
    if not p.is_file():raise ValueError("not a regular file")
    return p

def source_files(root):
    manifest=checked(root/"SHA256SUMS",root)
    if sha(manifest)!=BASE_MANIFEST_SHA:raise ValueError("Toolkit revision changed; re-audit before integrating")
    files={}
    for line in manifest.read_text().splitlines():
        m=re.fullmatch(r"([a-f0-9]{64})  (?:\./)?([A-Za-z0-9_./-]+)",line)
        if not m:raise ValueError("invalid manifest")
        h,name=m.groups(); pp=pathlib.PurePosixPath(name)
        if pp.is_absolute() or ".." in pp.parts or pp.as_posix()!=name or name in files or name=="SHA256SUMS":raise ValueError("unsafe manifest")
        p=checked(root/name,root)
        if sha(p)!=h:raise ValueError(f"Toolkit file changed: {name}")
        files[name]=p
    return files
def replace_once(s,old,new):
    if s.count(old)!=1:raise ValueError("Toolkit menu anchor mismatch")
    return s.replace(old,new,1)
def stage(src,dst):
    src=src.absolute();dst=dst.absolute()
    if dst.exists() or dst.is_symlink() or not dst.parent.is_dir() or dst.parent.is_symlink():
        raise ValueError("Destination must be a new local directory under an existing parent")
    if src.resolve() in dst.resolve().parents:raise ValueError("Destination cannot be inside source")
    files=source_files(src)
    # Local scratch directory only; never mutate source or Git tracked files.
    dst.mkdir(mode=0o700)
    try:
        for name,p in files.items():
            q=dst/name;q.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,q)
        vendor=dst/"vendor"/"network-optimizer-net03";vendor.mkdir()
        for name in ("boos-network.py","net02.py","net03.py","VERSION"):
            shutil.copy2(ROOT/name,vendor/name)
        menu=dst/"toolkit-menu";s=menu.read_text()
        function='''net03_dispatch(){
  local module="$BUNDLE/vendor/network-optimizer-net03"
  bridge_file_sha "$module/boos-network.py" DIGEST1 || { echo 'NET-03 integrity check failed' >&2; return 3; }
  bridge_file_sha "$module/net02.py" DIGEST2 || { echo 'NET-03 integrity check failed' >&2; return 3; }
  bridge_file_sha "$module/net03.py" DIGEST3 || { echo 'NET-03 integrity check failed' >&2; return 3; }
  if (($# == 0)); then set -- menu; fi
  /usr/bin/python3 -I -B -c 'import runpy,sys; from pathlib import Path; p=Path(sys.argv.pop(1)); sys.path.insert(0,str(p.parent)); runpy.run_path(str(p),run_name="__main__")' "$module/boos-network.py" "$@"
}
'''.replace("DIGEST1",sha(vendor/"boos-network.py")).replace("DIGEST2",sha(vendor/"net02.py")).replace("DIGEST3",sha(vendor/"net03.py"))
        s=replace_once(s,"menu(){\n",function+"menu(){\n")
        s=replace_once(s,"16 已有 VPS 安全檢查\n00 退出","16 已有 VPS 安全檢查\nnet 四大電訊商網絡優化 NET-03（隔離測試）\n00 退出")
        s=replace_once(s,"    network-assessment)\n","    net|network-optimizer) net03_dispatch menu;;\n    network-assessment)\n")
        s=replace_once(s,"if (($#)); then\n  if (($# != 1));",'''if [[ ${1:-} == net || ${1:-} == network-optimizer ]]; then
  shift
  net03_dispatch "$@"; exit $?
fi
if (($#)); then
  if (($# != 1));''')
        s=replace_once(s,"另有 network-assessment、full-audit。","另有 net (NET-03)、network-optimizer、network-assessment、full-audit。")
        menu.write_text(s)
        with (dst/"README.md").open("a") as f:f.write("\n## NET-03 local overlay only\nNot a new Toolkit release. Use bash toolkit-menu net; no install, update, or production operation.\n")
        actual=sorted(p for p in dst.rglob("*") if p.is_file())
        (dst/"SHA256SUMS").write_text("".join(f"{sha(p)}  ./{p.relative_to(dst).as_posix()}\n" for p in actual))
        subprocess.run(["/bin/bash","-n",str(menu)],check=True,timeout=5)
    except BaseException:
        shutil.rmtree(dst)
        raise
    print("Staged local overlay only:",dst,"base tree:",BASE_TREE)
if __name__=="__main__":
    if len(sys.argv)!=3:sys.exit("Usage: python3 stage-toolkit.py SOURCE_TOOLKIT NEW_LOCAL_DIRECTORY")
    try:stage(pathlib.Path(sys.argv[1]),pathlib.Path(sys.argv[2]))
    except (OSError,ValueError,subprocess.SubprocessError) as e:sys.exit("ABORT: "+str(e))
