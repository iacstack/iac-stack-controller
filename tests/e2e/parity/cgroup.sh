#!/usr/bin/env bash
# Optional higher-resolution Kind sampling. Match only Pod UIDs in this benchmark at export.
set -euo pipefail
: "${LAB:?}" "${D:?}"
[[ $LAB =~ ^iacstack-rfc005-007-[a-z0-9-]+$ && $(kubectl config current-context) == "kind-$LAB" ]]
docker exec -i "$LAB-control-plane" bash -s >"$D/usage.tsv" <<'INNER'
set -u
base=/sys/fs/cgroup/kubelet.slice/kubelet-kubepods.slice
[[ -d "$base" ]] || exit 1
shopt -s nullglob
for ((i=0;i<120;i++)); do
  now=$EPOCHREALTIME
  for dir in "$base"/*-pod*.slice "$base"/*.slice/*-pod*.slice; do
    [[ -r $dir/memory.current && -r $dir/cpu.stat ]] || continue
    uid=${dir##*-pod}
    uid=${uid%.slice}
    read -r field cpu < "$dir/cpu.stat" || continue
    [[ $field == usage_usec ]] || continue
    read -r bytes < "$dir/memory.current" || continue
    printf '%s\t%s\t%s\t%s\n' "$now" "${uid//_/-}" "$cpu" "$bytes"
  done
  sleep 1
done
INNER
kubectl -n iacstack-execution get pods -o json | python3 -B -c '
from pathlib import Path
import json,os,sys
d=Path(os.environ["D"])
pods={p["metadata"]["uid"]:p["metadata"]["name"] for p in json.load(sys.stdin)["items"]
      if p["metadata"]["name"].startswith("compose-burst-")}
rows=[]
previous={}
for line in (d/"usage.tsv").read_text().splitlines():
    ts,uid,cpu,memory=line.split()
    if uid not in pods:
        continue
    ts,cpu=float(ts),int(cpu)
    if uid in previous:
        t,v=previous[uid]
        if cpu>=v and ts>t:
            rows.append(dict(pod=pods[uid],ts=ts,dt=ts-t,cpu_m=round((cpu-v)/(ts-t)/1000,2),
                             current_mib=round(int(memory)/1048576,2)))
    previous[uid]=ts,cpu
assert rows
(d/"benchmark"/"runner-cgroups.json").write_text(json.dumps(rows,indent=2)+"\n")
print(len(rows),"intervals",len({r["pod"] for r in rows}),"pods with at least two samples")
'
