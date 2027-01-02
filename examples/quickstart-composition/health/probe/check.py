# SPDX-License-Identifier: Apache-2.0
"""Check the example Service from the Apply pod, without redirects or proxies."""
import http.client
import os
from urllib.parse import urlsplit

endpoint = os.environ["ENDPOINT"]
expected = os.environ["EXPECTED"]
if endpoint != "http://iacstack-demo.iacstack-quickstart.svc:80/" or expected not in ("Hello", "Ola"):
    raise SystemExit("Unexpected lab input")

url = urlsplit(endpoint)
conn = http.client.HTTPConnection(url.hostname, url.port, timeout=10)
try:
    conn.request("GET", url.path)
    response = conn.getresponse()
    if response.status != 200 or response.read(16) != expected.encode():
        raise SystemExit("NGINX health check failed")
    print(f"HTTP 200 {expected}")
finally:
    conn.close()
