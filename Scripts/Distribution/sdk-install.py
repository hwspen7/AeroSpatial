#!/usr/bin/env python3
"""Install verified SDK generations side by side, then select them atomically."""
import argparse
from contextlib import contextmanager
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
GENERATION=re.compile(r"[a-z0-9][a-z0-9-]{0,63}\Z")
DIGEST=re.compile(r"[0-9a-f]{64}\Z")
MARKER=b"AeroSpatial managed SDK store\n"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def module(path, name):
    spec=importlib.util.spec_from_file_location(name,path)
    result=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def checked_name(value):
    require(isinstance(value,str) and GENERATION.fullmatch(value), "invalid generation name")
    reserved={"con","prn","aux","nul",*(f"{prefix}{i}" for prefix in ("com","lpt") for i in range(1,10))}
    require(value not in reserved,"reserved generation name")
    return value


def checked_path(path, kind):
    if kind=="directory":
        valid=path.is_dir()
    else:
        valid=path.is_file()
    require(valid and not path.is_symlink() and path.resolve(strict=True)==path,
            f"invalid managed {kind}: {path.name}")
    return path


def read_json(path):
    checked_path(path,"file")
    with path.open("rb") as stream:
        payload=stream.read(4097)
    require(0<len(payload)<=4096,"invalid lifecycle metadata size")
    return json.loads(payload)


def sync_directory(path):
    if os.name=="nt":
        return  # Windows does not expose directory fsync through Python's os.open.
    fd=os.open(path,os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def atomic_json(path, document):
    fd,tmp=tempfile.mkstemp(dir=path.parent,prefix=".selection-")
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as stream:
            json.dump(document,stream,sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp,path)
        sync_directory(path.parent)
    finally:
        Path(tmp).unlink(missing_ok=True)


@contextmanager
def locked(root):
    path=checked_path(root/".lock","file")
    with path.open("r+b") as stream:
        if os.name=="nt":
            import msvcrt
            msvcrt.locking(stream.fileno(),msvcrt.LK_NBLCK,1)
            try:
                yield
            finally:
                stream.seek(0)
                msvcrt.locking(stream.fileno(),msvcrt.LK_UNLCK,1)
        else:
            import fcntl
            fcntl.flock(stream.fileno(),fcntl.LOCK_EX | fcntl.LOCK_NB)
            try:
                yield
            finally:
                fcntl.flock(stream.fileno(),fcntl.LOCK_UN)


def initialize(root):
    root.mkdir(exist_ok=False)
    (root/"generations").mkdir()
    (root/".lock").write_bytes(b"\0")
    atomic_json(root/"selection.json",{"active":None,"previous":None})
    (root/".store").write_bytes(MARKER)


def selection(root):
    state=read_json(root/"selection.json")
    require(isinstance(state,dict) and set(state)=={"active","previous"},"invalid activation record")
    for name in state.values():
        if name is not None:
            checked_name(name)
    require(state["active"]!=state["previous"] or state["active"] is None,
            "invalid activation history")
    require(state["active"] is not None or state["previous"] is None,"missing active generation")
    return state


def generation(root,name):
    return checked_path(root/"generations"/checked_name(name),"directory")


def verified_prefix(directory):
    receipt=read_json(directory/"receipt.json")
    require(isinstance(receipt,dict) and set(receipt)=={"minor","library_sha256","manifest_sha256"}
            and DIGEST.fullmatch(receipt["library_sha256"]) and DIGEST.fullmatch(receipt["manifest_sha256"])
            and type(receipt["minor"]) is int and 0<=receipt["minor"]<=999,"invalid generation receipt")
    prefix=checked_path(directory/"sdk","directory")
    abi=module(ROOT/"Scripts/qualify-sdk-abi.py","sdk_install_abi")
    library=abi.installed_artifact(prefix)
    require(library.is_relative_to(prefix),"installed SDK library escaped its prefix")
    require(abi.fingerprint(library)[1]==receipt["library_sha256"],"installed SDK library checksum mismatch")
    return prefix,library,receipt


def load_verified(root,name,probe_dir):
    prefix,library,receipt=verified_prefix(generation(root,name))
    env=dict(os.environ)
    env["PYTHONPATH"]=os.pathsep.join(filter(None,(str(ROOT),env.get("PYTHONPATH"))))
    result=subprocess.run([sys.executable,str(ROOT/"Scripts/qualify-sdk-abi.py"),
                           "--pinned-install-tree",str(receipt["minor"]),receipt["library_sha256"],str(prefix),
                           "--legacy-probe-dir",str(probe_dir)],capture_output=True,text=True,timeout=120,env=env)
    require(result.returncode==0,"installed SDK native probe failed: "+(result.stdout+result.stderr)[:2048])
    reports=json.loads(result.stdout)
    require(len(reports)==1 and reports[0].get("legacy_runtime_client")
            and reports[0].get("sha256")==receipt["library_sha256"],"installed SDK native evidence missing")
    return {"generation":name,"prefix":str(prefix),"library":str(library),"native":reports[0]}


def install(root,name,assets,expected,probe_dir):
    release=module(ROOT/"Scripts/Validation/qualify-sdk-release.py","sdk_install_release")
    pin=release.expectation(*expected)
    target=root/"generations"/checked_name(name)
    require(not target.exists() and not target.is_symlink(),"generation already exists")
    with tempfile.TemporaryDirectory(prefix=".stage-",dir=root) as scratch:
        staged=Path(scratch)/"generation"
        staged.mkdir()
        inputs=Path(scratch)/"sealed-inputs"
        inputs.mkdir()
        archive,manifest=release.names()
        for filename,limit in ((archive,release.ARCHIVE_LIMIT),(manifest,release.MANIFEST_LIMIT)):
            source=assets/filename
            require(source.is_file() and not source.is_symlink() and 0<source.stat().st_size<=limit,
                    "unexpected SDK asset type or size")
            total=0
            with source.open("rb") as original,(inputs/filename).open("xb") as sealed:
                for block in iter(lambda:original.read(1024*1024),b""):
                    total+=len(block)
                    require(total<=limit,"SDK input file grew beyond the size limit")
                    sealed.write(block)
        result=release.verify(inputs,pin,staged/"sdk",probe_dir)
        native=result["native"]
        atomic_json(staged/"receipt.json",{"minor":pin[3],"manifest_sha256":pin[2],"library_sha256":native["sha256"]})
        verified_prefix(staged)
        os.rename(staged,target)
        sync_directory(target.parent)
    return {"generation":name,"selected":False,"native":native}


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("store",type=Path)
    commands=parser.add_subparsers(dest="command",required=True)
    commands.add_parser("init")
    commands.add_parser("status")
    add=commands.add_parser("install")
    add.add_argument("name")
    add.add_argument("assets",type=Path)
    add.add_argument("--asset",nargs=4,required=True,metavar=("TAG","REVISION","MANIFEST_SHA256","ABI_MINOR"))
    commands.add_parser("activate").add_argument("name")
    commands.add_parser("rollback")
    commands.add_parser("verify")
    commands.add_parser("resolve")
    for name in ("activate","rollback","verify","install"):
        commands.choices[name].add_argument("--probe-dir",type=Path,required=True)
    commands.add_parser("deactivate").add_argument("--confirm",action="store_true",required=True)
    remove=commands.add_parser("remove")
    remove.add_argument("name")
    remove.add_argument("--confirm",action="store_true",required=True)
    args=parser.parse_args(argv)
    # Keep the caller's final path component visible for symlink rejection.
    try:
        root=args.store.parent.resolve(strict=True)/args.store.name
        if args.command=="init":
            initialize(root)
            result={"initialized":True}
        else:
            checked_path(root,"directory")
            checked_path(root/".store","file")
            require((root/".store").stat().st_size==len(MARKER) and (root/".store").read_bytes()==MARKER,
                    "not an initialized SDK store")
            checked_path(root/"generations","directory")
            with locked(root):
                state=selection(root)
                active,previous=state["active"],state["previous"]
                if args.command=="status":
                    result=state
                elif args.command=="install":
                    result=install(root,args.name,args.assets,args.asset,args.probe_dir)
                elif args.command in ("activate","rollback","verify"):
                    name=args.name if args.command=="activate" else previous if args.command=="rollback" else active
                    require(name is not None,"no selected generation")
                    result=load_verified(root,name,args.probe_dir)
                    if args.command!="verify" and name!=active:
                        atomic_json(root/"selection.json",{"active":name,"previous":active})
                elif args.command=="resolve":
                    require(active is not None,"no selected generation")
                    prefix,library,_=verified_prefix(generation(root,active))
                    result={"generation":active,"prefix":str(prefix),"library":str(library)}
                elif args.command=="deactivate":
                    atomic_json(root/"selection.json",{"active":None,"previous":None})
                    result={"active":None,"previous":None}
                else:
                    name=checked_name(args.name)
                    require(name not in (active,previous),"cannot remove the active or rollback generation")
                    directory=generation(root,name)
                    verified_prefix(directory)
                    with tempfile.TemporaryDirectory(prefix=".remove-",dir=root) as trash:
                        retired=Path(trash)/"generation"
                        os.rename(directory,retired)
                        sync_directory(directory.parent)
                        shutil.rmtree(retired)
                    result={"removed":name}
        print(json.dumps(result,sort_keys=True))
        return 0
    except (OSError,ValueError,TypeError,KeyError,AttributeError,subprocess.SubprocessError,tarfile.TarError) as error:
        parser.exit(1,f"SDK lifecycle refused: {error}\n")


if __name__=="__main__":
    if sys.version_info<(3,10) or not hasattr(tarfile,"data_filter"):
        sys.exit("SDK installation requires patched Python 3.10+ with tarfile extraction filters")
    raise SystemExit(main())
