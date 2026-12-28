"""Read-only batch runner. Works with either installed silu executable."""
import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("folder",type=Path)
    ap.add_argument("output",type=Path)
    ap.add_argument("--rules",required=True,type=Path)
    ap.add_argument("--semantics",type=Path)
    ap.add_argument("--engine",default="silu")
    args=ap.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    command=[args.engine,"audit"]
    switches=["--rules",str(args.rules)]
    if args.semantics:switches.extend(["--semantics",str(args.semantics)])
    paths=sorted(p for p in args.folder.iterdir() if p.is_file() and not p.is_symlink() and p.suffix.lower() in {".zip",".ai",".eps",".pdf",".svg",".png",".jpg",".jpeg",".webp"})
    if not paths:ap.error("No designs found")
    failed=False
    for i,p in enumerate(paths,1):
        target=args.output/(p.name+".report.json")
        if target.resolve().parent!=args.output.resolve():raise ValueError("Invalid report path")
        try:
            result=subprocess.run(command+[str(p),*switches],capture_output=True,timeout=90)
            report=json.loads(result.stdout if result.returncode in (0,2) else result.stderr)
            if result.returncode not in (0,2):report={"error":report}
        except (subprocess.TimeoutExpired,ValueError) as exc:report={"error":type(exc).__name__}
        with p.open("rb") as f:
            report["sourceHash"]=hashlib.file_digest(f,"sha256").hexdigest()
        payload=json.dumps(report,ensure_ascii=False,sort_keys=True,indent=2).encode()
        if target.exists():
            if target.read_bytes()!=payload:raise FileExistsError(f"Changed input or policy. Choose a new report folder for {target.name}")
        else:
            with target.open("xb") as f:f.write(payload)
        state=report.get("decision","error")
        print(i,len(paths),p.name,state,flush=True)
        failed |= state!="approved"
    sys.exit(2 if failed else 0)
if __name__=="__main__":main()
