"""Sample public Firefox CI task metadata. Python 3.9+, curl, no credentials.

Run from a checkout with: python3 v5/src/firefox.py v5/data/firedata
Task definitions and environment values are processed in memory and discarded.
No user IDs, worker names, payloads, URLs to artifacts or filenames are saved.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import threading
import time

BASE = "https://firefox-ci-tc.services.mozilla.com/api/"
BEGIN = date(2026, 12, 1)
DAYS = 21
LIMIT = 300
ID = re.compile("[A-Za-z0-9_-]{22}")
MIN_GAP = 1.0
lock = threading.Lock()
last_start = 0.


def digest(data):
    return hashlib.sha256(data).hexdigest()


def get(path, history):
    """Bounded public GET requests, no cookies, no local .curlrc or redirects."""
    global last_start
    for attempt in range(3):
        with lock:
            time.sleep(max(0., last_start + MIN_GAP - time.monotonic()))
            last_start = time.monotonic()
        proc = subprocess.run([
            "curl", "-q", "--silent", "--compressed", "--connect-timeout", "10",
            "--max-time", "45", "--max-filesize", "14000000",
            "-w", "\\n%{http_code}", BASE + path
        ], stdout=subprocess.PIPE, check=False)
        body, _, code = proc.stdout.rpartition(b"\n")
        if not proc.returncode and code == b"200":
            history.append(dict(api=path.split('/')[0], size=len(body), sha256=digest(body)))
            return json.loads(body)
        if code in (b"404", b"410"):
            raise LookupError("expired or absent public object")
        time.sleep((30 if code==b"429" else 2) * (attempt+1))
    raise OSError(f"public API error code={code!r} status={proc.returncode}")


def instant(value):
    if not value:
        return None
    return round(datetime.fromisoformat(value.replace('Z','+00:00')).timestamp()*1000)


def declared(payload):
    """Extract only explicit public producer+path pairs. No inferred dependencies."""
    refs = set()

    def add(src, name):
        if (isinstance(src,str) and ID.fullmatch(src) and isinstance(name,str)
                and name.startswith('public/') and not set('*?[]').intersection(name)):
            refs.add((src,name))

    value = (payload.get("env") or {}).get("MOZ_FETCHES", [])
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            value = []
    if isinstance(value,list):
        for obj in value:
            if isinstance(obj,dict):
                add(obj.get("task"),obj.get("artifact"))
    for obj in (payload.get("mounts") or []):
        src = obj.get("content") or {}
        if isinstance(src,dict):
            add(src.get("taskId"),src.get("artifact"))
    for obj in (payload.get("upstreamArtifacts") or []):
        for name in obj.get("paths", []):
            add(obj.get("taskId"),name)
    # Container environment images are intentionally excluded.
    return sorted(refs)


def minimal(task,status):
    taskid = status["taskId"]
    if not ID.fullmatch(taskid):
        raise ValueError("unexpected Taskcluster id")
    runs = status.get("runs",[])
    last = runs[-1] if runs else {}
    return dict(id=taskid,created=instant(task["created"]),
                scheduled=instant(last.get("scheduled")), started=instant(last.get("started")),
                resolved=instant(last.get("resolved")),deadline=instant(task["deadline"]),
                state=status["state"],runs=len(runs),deps=sorted(task.get("dependencies",[])),
                inputs=declared(task.get("payload") or {}))


def panel(day):
    hist = []
    info = dict(day=str(day),calls=hist)
    ns = "gecko.v2.mozilla-central.pushdate." + day.strftime("%Y.%m.%d")
    try:
        pushes = get('index/v1/namespaces/'+ns+'?limit=100',hist)
        leaves = sorted(p["namespace"] for p in pushes["namespaces"]
                        if re.fullmatch(re.escape(ns)+r"\.\d{14}",p["namespace"]))
        if not leaves:
            info["skip"] = "no indexed push"
            return info,[]
        node = leaves[0]
        info.update(namespace=node,overflow=bool(pushes.get("continuationToken")))
        tasks = get("index/v1/tasks/"+node+".firefox?limit=1",hist)["tasks"]
        if not tasks:
            info["skip"] = "no indexed Firefox build"
            return info,[]
        key = tasks[0]["taskId"]
        if not ID.fullmatch(key):
            raise ValueError("unexpected Firefox build id")
        gid = get("queue/v1/task/"+key,hist)["taskGroupId"]
        if not ID.fullmatch(gid):
            raise ValueError("unexpected group id")
        page = get(f"queue/v1/task-group/{gid}/list?limit={LIMIT}",hist)
        info.update(group=gid,group_expires=page["expires"],
                    truncated=bool(page.get("continuationToken")),sampled=len(page["tasks"]))
        rows = [minimal(r["task"],r["status"]) for r in page["tasks"]]
        return info,rows
    except LookupError:
        info["skip"] = "empty or expired"
        return info,[]


def anonymize(rows,ids,objects):
    def index(pool,key):
        return pool.setdefault(key,len(pool)+1)
    out = []
    for x in rows:
        out.append(dict(x,id=index(ids,x["id"]),
                        deps=[index(ids,k) for k in x["deps"]],
                        inputs=[[index(ids,k),index(objects,(k,p))] for k,p in x["inputs"]]))
    return out


def write_records(path,rows):
    with path.open("xb") as out:
        for x in rows:
            out.write((json.dumps(x,separators=(',',':'))+'\n').encode('ascii'))
    return digest(path.read_bytes())


def collect(target):
    os.umask(0o077)
    target.mkdir(parents=True,exist_ok=False)
    manifest = dict(begin=str(BEGIN),end=str(BEGIN+timedelta(days=DAYS-1)),limit=LIMIT,
                    started=datetime.now(timezone.utc).isoformat(),panels=[])
    ids,objects,seen = {},{},set()
    rows = []
    dates = [BEGIN+timedelta(days=i) for i in range(DAYS)]
    with ThreadPoolExecutor(max_workers=2) as pool:
        for info,group in pool.map(panel,dates):
            manifest['panels'].append(info)
            info["duplicates"] = 0
            for x in group:
                if x['id'] in seen:
                    info["duplicates"] += 1
                    continue
                seen.add(x['id'])
                x['day'] = info['day']
                rows.append(x)
            print(info['day'],len(group),info['duplicates'],info.get('skip',''),flush=True)
    cleaned = anonymize(rows,ids,objects)
    manifest['consumer_sha256'] = write_records(target/'firefox.jsonl',cleaned)
    manifest['consumer_count'] = len(cleaned)
    manifest['objects'] = len(objects)
    print("consumer data ready",len(cleaned),len(objects),flush=True)
    manifest['finished'] = datetime.now(timezone.utc).isoformat()
    (target/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')



if __name__ == "__main__":
    arg=argparse.ArgumentParser(description=__doc__)
    arg.add_argument("target",type=Path)
    collect(arg.parse_args().target)
