#!/usr/bin/env bash
set -euo pipefail
ns=iacstack-quickstart
web=${1:?Pass the web Stack name}
read -r state url page < <(kubectl get iacstack "$web" -n "$ns" \
  -o jsonpath='{.status.outputPublication.state} {.status.outputs.endpoint} {.spec.inputs.page}{"\n"}')
[[ $state == Fresh && $url == http://iacstack-demo.iacstack-quickstart.svc:80/ ]]
[[ $page == Hello || $page == Ola ]]
kubectl port-forward -n "$ns" service/iacstack-demo 18080:80 --address 127.0.0.1 >forward.log 2>&1 &
pid=$!
trap 'kill "$pid" 2>/dev/null || true' EXIT
for attempt in {1..30}; do
  kill -0 "$pid"
  grep -q 'Forwarding from 127.0.0.1:18080' forward.log && break
  sleep 1
done
grep -q 'Forwarding from 127.0.0.1:18080' forward.log
code=$(curl --noproxy '*' -sS --max-time 10 -o response.txt -w '%{http_code}' http://127.0.0.1:18080/)
[[ $code == 200 ]]
printf '%s' "$page" | cmp - response.txt
printf '%s HTTP %s %s\n' "$url" "$code" "$page"
