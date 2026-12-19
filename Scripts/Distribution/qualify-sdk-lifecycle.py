#!/usr/bin/env python3
"""Exercise real isolated install, failed update, upgrade, rollback and removal."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent


def require(value,message):
    if not value:
        raise RuntimeError(message)


def gate(old,new,probe,old_pins,new_pins):
    with tempfile.TemporaryDirectory(prefix="sdk-lifecycle-") as tmp:
        # Darwin exposes its temporary root through /var -> /private/var.
        # The installed SDK probe returns an absolute canonical library path.
        # Compare against the same filesystem identity before enforcing containment.
        sandbox=Path(tmp).resolve(strict=True)
        root=sandbox/"managed sdk"
        outside=sandbox/"application-data"
        outside.mkdir()
        customer=outside/"user-project.db"
        original=b"third-party application persistence\x00\xff"
        customer.write_bytes(original)
        pointer=root/"selection.json"

        def invoke(*args, fails=False, reason=""):
            result=subprocess.run([sys.executable,str(HERE/"sdk-install.py"),str(root),*map(str,args)],
                                  capture_output=True,text=True,timeout=150)
            if fails:
                require(result.returncode!=0 and reason in result.stderr,
                        f"{args[0]} did not refuse expected failure: {result.stdout} {result.stderr}")
                return
            require(result.returncode==0,f"{args[0]} failed: {result.stdout} {result.stderr}")
            return json.loads(result.stdout)

        def selected(name, sha):
            resolved=invoke("resolve")
            require(resolved["generation"]==name,"wrong active generation")
            runtime=invoke("verify","--probe-dir",probe)
            library=Path(resolved["library"])
            require(runtime["native"]["sha256"]==sha and runtime["native"]["legacy_runtime_client"]
                    and Path(runtime["library"])==library and library.is_relative_to(root)
                    and customer.read_bytes()==original,"wrong independent runtime or data changed")
            return {"generation":name,"sha256":sha,"library":str(library.relative_to(root)),
                    "legacy_runtime_client":runtime["native"]["legacy_runtime_client"]}

        invoke("init")
        installed=invoke("install","original",old,"--asset",*old_pins,"--probe-dir",probe)
        require(invoke("status")=={"active":None,"previous":None},"install selected the SDK implicitly")
        old_sha=installed["native"]["sha256"]
        invoke("activate","original","--probe-dir",probe)
        first=selected("original",old_sha)
        stable=pointer.read_bytes()
        corrupted=sandbox/"damaged-update"
        shutil.copytree(new,corrupted)
        archives=list(corrupted.glob("sdk-*.tar.gz"))
        require(len(archives)==1 and archives[0].stat().st_size>512,"release archive unavailable for corruption control")
        with archives[0].open("r+b") as stream:
            stream.seek(333)
            byte=stream.read(1)
            stream.seek(333)
            stream.write(bytes((byte[0]^1,)))
        invoke("install","damaged",corrupted,"--asset",*new_pins,"--probe-dir",probe,fails=True,
               reason="release archive digest mismatch")
        require(pointer.read_bytes()==stable and not (root/"generations"/"damaged").exists(),
                "failed installation changed active selection or left a generation")
        failed=selected("original",old_sha)
        installed=invoke("install","upgrade",new,"--asset",*new_pins,"--probe-dir",probe)
        new_sha=installed["native"]["sha256"]
        require(new_sha!=old_sha and pointer.read_bytes()==stable,"staging modified the active installation")
        invoke("activate","upgrade","--probe-dir",probe)
        upgraded=selected("upgrade",new_sha)
        invoke("remove","upgrade","--confirm",fails=True,reason="active or rollback generation")
        invoke("remove","original","--confirm",fails=True,reason="active or rollback generation")
        invoke("rollback","--probe-dir",probe)
        rolled_back=selected("original",old_sha)
        invoke("deactivate","--confirm")
        invoke("remove","upgrade","--confirm")
        invoke("remove","original","--confirm")
        require(not list((root/"generations").iterdir()) and customer.read_bytes()==original,
                "uninstall left a managed generation or changed user data")
        invoke("resolve",fails=True,reason="no selected generation")
        return {"passed":True,"installed":first,"failed_update_kept":failed,"upgraded":upgraded,
                "rolled_back":rolled_back,"removed_generations":2,
                "preserved_data_sha256":hashlib.sha256(customer.read_bytes()).hexdigest()}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("old_assets",type=Path)
    parser.add_argument("new_assets",type=Path)
    parser.add_argument("legacy_probe_dir",type=Path)
    parser.add_argument("--old",nargs=4,required=True)
    parser.add_argument("--new",nargs=4,required=True)
    args=parser.parse_args()
    try:
        report=gate(args.old_assets,args.new_assets,args.legacy_probe_dir,args.old,args.new)
    except (OSError,RuntimeError,ValueError,TypeError,KeyError,subprocess.SubprocessError) as error:
        parser.exit(1,f"SDK lifecycle qualification failed: {error}\n")
    print(json.dumps(report,sort_keys=True))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
