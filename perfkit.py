"""PowerBridge developer performance tools. Explicit project roots, no background jobs."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import time
import devkit

def snapshot(root, limit=1000):
    if not 1 <= limit <= 4000:
        raise ValueError("limit must be 1..4000")
    result={}
    skipped=0
    for rel in devkit.candidates(root):
        if len(result)>=limit:
            return {"files":result,"limited":True,"skipped":skipped}
        try:
            p=devkit.file_path(root,rel)
            raw=devkit.bounded_bytes(p)
            result[rel]=hashlib.sha256(raw).hexdigest()
        except (ValueError,OSError,UnicodeError):
            skipped+=1
    return {"files":result,"limited":False,"skipped":skipped}

def changes(before,after):
    a,b=before["files"],after["files"]
    return {"added":sorted(b.keys()-a.keys()),"removed":sorted(a.keys()-b.keys()),
            "changed":sorted(k for k in a.keys()&b.keys() if a[k]!=b[k]),
            "incomplete":bool(before.get("limited") or after.get("limited") or before.get("skipped") or after.get("skipped"))}

def benchmark(root,query):
    start=time.perf_counter()
    result=devkit.search(root,query,20)
    seconds=time.perf_counter()-start
    encoded=json.dumps(result,ensure_ascii=True,separators=(",",":")).encode()
    return {"search_seconds":round(seconds,6),"json_bytes":len(encoded),
            "matches":len(result["matches"]),"files_scanned":result["scanned"],
            "limited":result["limited"],"note":"Bytes, not measured model tokens."}

def git_diff_summary(root):
    exe=shutil.which("git")
    if not exe: raise ValueError("Git unavailable")
    p=subprocess.run([exe,"--no-optional-locks","-C",str(devkit.root_path(root)),
        "diff","--no-ext-diff","--no-textconv","--numstat","HEAD","--"],
        capture_output=True,encoding="utf-8",errors="replace",timeout=15)
    if p.returncode: raise ValueError("Git diff failed")
    rows=[]
    for line in p.stdout.splitlines()[:200]:
        parts=line.split("\t",2)
        if len(parts)==3: rows.append({"added":parts[0],"deleted":parts[1],"path":parts[2][:300]})
    return {"files":rows,"limited":len(p.stdout.splitlines())>200,"includes_untracked":False}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--root",required=True)
    s=p.add_subparsers(dest="action",required=True)
    q=s.add_parser("snapshot");q.add_argument("output");q.add_argument("--limit",type=int,default=1000)
    q=s.add_parser("changes");q.add_argument("before");q.add_argument("after")
    q=s.add_parser("benchmark");q.add_argument("query")
    s.add_parser("diff-summary")
    a=p.parse_args()
    try:
        if a.action=="snapshot":
            result=snapshot(a.root,a.limit)
            with Path(a.output).open("x",encoding="utf-8") as out: json.dump(result,out)
            result={"files":len(result["files"]),"limited":result["limited"],"skipped":result["skipped"]}
        elif a.action=="changes":
            def load(path):
                p=Path(path)
                if p.stat().st_size>4*1024*1024: raise ValueError("Snapshot too large")
                return json.loads(p.read_text(encoding="utf-8"))
            result=changes(load(a.before),load(a.after))
        elif a.action=="benchmark": result=benchmark(a.root,a.query)
        else: result=git_diff_summary(a.root)
        print(json.dumps(result,ensure_ascii=True,separators=(",",":")))
        return 0
    except (ValueError,OSError,KeyError,TypeError,subprocess.SubprocessError) as exc:
        print(json.dumps({"error":type(exc).__name__,"message":str(exc)[:200]}))
        return 1
if __name__=="__main__": raise SystemExit(main())
