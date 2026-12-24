"""Actual opt-in Grafana/Prometheus/rules, namespace-local notification sink."""

import base64
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import secrets
import select
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
import yaml

from run import require
from lab import wait as until


def wait(probe, message, timeout):
    try:
        return until(probe, timeout)
    except AssertionError as exc:
        raise AssertionError(message) from exc


IMAGES = {
    "prometheus": "prom/prometheus:v3.17.0@sha256:a6f2ddb4d32d78318cb4b13444db5bc15121785be19b74599ae1067a9a20761c",
    "grafana": "grafana/grafana:13.4.0@sha256:0dcf4655bb133fe9f477dadc16c89b28d3da234b4598221ea693c391ac0d68b2",
    "alertmanager": "prom/alertmanager:v0.35.1@sha256:4e3d029e69c7f61dd53a2b31a3dc427a2b81736cffca185c0854075e07969e36",
    "receiver": "python:3.14-alpine@sha256:9d944bbbe74e157fd2489f44c5217fdf29c5edde90a11f1a99626570ae0ce193",
}


@contextmanager
def forward(q, ns, service, port):
    process = subprocess.Popen(
        ["kubectl", "-n", ns, "port-forward", "--address=127.0.0.1", "service/" + service, ":" + str(port)],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        require(select.select([process.stdout], [], [], 30)[0], "Observation port-forward timed out")
        import re

        match = re.search(r"127\.0\.0\.1:([0-9]+)", process.stdout.readline())
        require(match, "Observation port-forward did not bind loopback")
        yield "http://127.0.0.1:" + match[1]
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)


def api(origin, path, payload=None, password=None):
    headers = {"Content-Type": "application/json"}
    if password:
        headers["Authorization"] = "Basic " + base64.b64encode(("admin:" + password).encode()).decode()
    request = urllib.request.Request(
        origin + path, headers=headers, data=None if payload is None else json.dumps(payload).encode()
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as reply:
            raw = reply.read()
            try:
                value = json.loads(raw)
            except ValueError:
                value = raw.decode()
            return reply.status, value
    except urllib.error.HTTPError as error:
        return error.code, {}


def evaluated_rules(loaded, expected_alerts):
    rows = [r for g in loaded["data"]["groups"] for r in g["rules"]]
    actual = {r["name"] for r in rows if r["type"] == "alerting"}
    require(expected_alerts and expected_alerts.issubset(actual), "Candidate product alerts not loaded")
    require(
        all(r.get("health") in {"unknown", "ok"} and not r.get("lastError") for r in rows),
        "Actual rule evaluation error",
    )
    return all(r["health"] == "ok" for r in rows)


def known_readable(samples, expected=2):
    try:
        return len(samples) == expected and all(float(row["value"][1]) == 1 for row in samples)
    except (KeyError, TypeError, ValueError):
        return False


def observe(q):
    ns = q.lab.ns + "-obs"
    q.namespace(ns)
    labels = q.labels

    def obj(kind, name, api="v1", **fields):
        return dict(
            apiVersion=api, kind=kind, metadata={"name": name, "namespace": ns, "labels": labels}, **fields
        )

    def cm(name, data):
        return obj("ConfigMap", name, data=data)

    def service(name, port):
        return obj(
            "Service",
            name,
            spec={
                "type": "ClusterIP",
                "selector": {"app.kubernetes.io/name": name},
                "ports": [{"name": "http", "port": port}],
            },
        )

    def deployment(
        name,
        port,
        args=None,
        mounts=None,
        env=None,
        uid=65534,
        memory="256Mi",
        cpu="250m",
        command=None,
        token=False,
    ):
        container = {
            "name": name,
            "image": IMAGES[name],
            "ports": [{"containerPort": port}],
            "resources": {
                "requests": {"cpu": "50m", "memory": "64Mi"},
                "limits": {"cpu": cpu, "memory": memory},
            },
            "securityContext": {
                "allowPrivilegeEscalation": False,
                "readOnlyRootFilesystem": True,
                "capabilities": {"drop": ["ALL"]},
            },
        }
        if args:
            container["args"] = args
        if command:
            container["command"] = command
        if env:
            container["env"] = env
        volumes = []
        for name_, path, source in mounts or []:
            volumes.append({"name": name_, **source})
            container.setdefault("volumeMounts", []).append(
                {"name": name_, "mountPath": path, "readOnly": "configMap" in source}
            )
        ready = {
            "prometheus": "/-/ready",
            "alertmanager": "/-/ready",
            "grafana": "/api/health",
            "receiver": "/healthz",
        }[name]
        container["readinessProbe"] = {
            "httpGet": {"path": ready, "port": port},
            "initialDelaySeconds": 3,
            "periodSeconds": 5,
        }
        return obj(
            "Deployment",
            name,
            "apps/v1",
            spec={
                "replicas": 1,
                "selector": {"matchLabels": {"app.kubernetes.io/name": name}},
                "template": {
                    "metadata": {"labels": labels | {"app.kubernetes.io/name": name}},
                    "spec": {
                        "serviceAccountName": "observability",
                        "automountServiceAccountToken": token,
                        "securityContext": {
                            "runAsNonRoot": True,
                            "runAsUser": uid,
                            "runAsGroup": uid,
                            "fsGroup": uid,
                            "seccompProfile": {"type": "RuntimeDefault"},
                        },
                        "containers": [container],
                        "volumes": volumes,
                    },
                },
            },
        )

    asset = q.candidate / "examples/observability"
    rules = (asset / "prometheus-rules.yaml").read_bytes()
    dashboard_bytes = (asset / "grafana-dashboard.json").read_bytes()
    dashboard = json.loads(dashboard_bytes)
    expected_alerts = {
        r["alert"] for g in yaml.safe_load(rules)["groups"] for r in g["rules"] if "alert" in r
    }
    password = secrets.token_urlsafe(36)
    config = {
        "global": {"scrape_interval": "15s", "evaluation_interval": "15s"},
        "rule_files": ["/etc/prometheus/rules/product.yaml", "/etc/prometheus/rules/delivery-probe.yaml"],
        "alerting": {"alertmanagers": [{"static_configs": [{"targets": ["alertmanager:9093"]}]}]},
        "scrape_configs": [
            {
                "job_name": "iacstack-controller",
                "honor_labels": True,
                "kubernetes_sd_configs": [{"role": "pod", "namespaces": {"names": [q.lab.ns]}}],
                "relabel_configs": [
                    {
                        "source_labels": ["__meta_kubernetes_pod_label_app"],
                        "regex": "iacstack-controller",
                        "action": "keep",
                    },
                    {
                        "source_labels": ["__meta_kubernetes_pod_container_port_name"],
                        "regex": "metrics",
                        "action": "keep",
                    },
                    {"source_labels": ["__meta_kubernetes_pod_name"], "target_label": "pod"},
                    {"target_label": "cluster", "replacement": q.owner},
                ],
            }
        ],
    }
    routing = {
        "route": {
            "receiver": "local-only",
            "group_by": ["cluster", "job", "alertname"],
            "group_wait": "1s",
            "group_interval": "5s",
            "repeat_interval": "1h",
        },
        "receivers": [
            {
                "name": "local-only",
                "webhook_configs": [{"url": "http://receiver:8080/alerts", "send_resolved": True}],
            }
        ],
    }
    probe = {
        "groups": [
            {
                "name": "kind-local-delivery-proof-only",
                "rules": [
                    {
                        "alert": "IaCStackKindDeliveryProbe",
                        "expr": "vector(1)",
                        "for": "5s",
                        "labels": {"fixture": "local-delivery-only", "severity": "info"},
                    }
                ],
            }
        ]
    }
    discovery = {
        "apiVersion": "rbac.authorization.k8s.io/v1",
        "kind": "Role",
        "metadata": {"name": "v050-observability-discovery", "namespace": q.lab.ns, "labels": labels},
        "rules": [{"apiGroups": [""], "resources": ["pods"], "verbs": ["get", "list", "watch"]}],
    }
    binding = {
        "apiVersion": "rbac.authorization.k8s.io/v1",
        "kind": "RoleBinding",
        "metadata": discovery["metadata"],
        "roleRef": {
            "apiGroup": "rbac.authorization.k8s.io",
            "kind": "Role",
            "name": discovery["metadata"]["name"],
        },
        "subjects": [{"kind": "ServiceAccount", "name": "observability", "namespace": ns}],
    }
    q.apply(
        obj("ServiceAccount", "observability"),
        discovery,
        binding,
        obj("Secret", "grafana-admin", type="Opaque", stringData={"password": password}),
        cm("prometheus-config", {"prometheus.yaml": yaml.safe_dump(config)}),
        cm(
            "prometheus-rules", {"product.yaml": rules.decode(), "delivery-probe.yaml": yaml.safe_dump(probe)}
        ),
        cm("alertmanager-config", {"alertmanager.yaml": yaml.safe_dump(routing)}),
        cm("receiver-code", {"receiver.py": (Path(__file__).parent / "receiver.py").read_text()}),
    )
    for name, port in [("prometheus", 9090), ("grafana", 3000), ("alertmanager", 9093), ("receiver", 8080)]:
        q.apply(service(name, port))
    q.apply(
        deployment(
            "prometheus",
            9090,
            args=[
                "--config.file=/etc/prometheus/prometheus.yaml",
                "--storage.tsdb.path=/prometheus",
                "--storage.tsdb.retention.time=2h",
                "--storage.tsdb.retention.size=256MB",
            ],
            mounts=[
                ("config", "/etc/prometheus", {"configMap": {"name": "prometheus-config"}}),
                ("rules", "/etc/prometheus/rules", {"configMap": {"name": "prometheus-rules"}}),
                ("data", "/prometheus", {"emptyDir": {"sizeLimit": "512Mi"}}),
            ],
            memory="1024Mi",
            cpu="1000m",
            token=True,
        ),
        deployment(
            "alertmanager",
            9093,
            args=[
                "--config.file=/etc/alertmanager/alertmanager.yaml",
                "--storage.path=/alertmanager",
                "--cluster.listen-address=",
            ],
            mounts=[
                ("config", "/etc/alertmanager", {"configMap": {"name": "alertmanager-config"}}),
                ("data", "/alertmanager", {"emptyDir": {}}),
            ],
        ),
        deployment(
            "receiver",
            8080,
            command=["python", "-B", "/app/receiver.py"],
            mounts=[("code", "/app", {"configMap": {"name": "receiver-code"}})],
            memory="64Mi",
            cpu="100m",
        ),
        deployment(
            "grafana",
            3000,
            uid=472,
            mounts=[
                ("data", "/var/lib/grafana", {"emptyDir": {"sizeLimit": "512Mi"}}),
                ("logs", "/var/log/grafana", {"emptyDir": {}}),
                ("tmp", "/tmp", {"emptyDir": {}}),
            ],
            memory="768Mi",
            cpu="500m",
            env=[
                {
                    "name": "GF_SECURITY_ADMIN_PASSWORD",
                    "valueFrom": {"secretKeyRef": {"name": "grafana-admin", "key": "password"}},
                }
            ]
            + [
                {"name": k, "value": v}
                for k, v in {
                    "GF_AUTH_ANONYMOUS_ENABLED": "true",
                    "GF_AUTH_ANONYMOUS_ORG_ROLE": "Viewer",
                    "GF_USERS_ALLOW_SIGN_UP": "false",
                    "GF_ANALYTICS_REPORTING_ENABLED": "false",
                    "GF_ANALYTICS_CHECK_FOR_UPDATES": "false",
                    "GF_ANALYTICS_CHECK_FOR_PLUGIN_UPDATES": "false",
                    "GF_PLUGINS_PREINSTALL_DISABLED": "true",
                }.items()
            ],
        ),
    )
    for name in IMAGES:
        q.k(ns, "rollout", "status", "deployment/" + name, "--timeout=240s", timeout=260)
    q.k(
        ns,
        "exec",
        "deployment/prometheus",
        "--",
        "promtool",
        "check",
        "rules",
        "/etc/prometheus/rules/product.yaml",
    )
    queries = []
    with (
        forward(q, ns, "prometheus", 9090) as prom,
        forward(q, ns, "grafana", 3000) as grafana,
        forward(q, ns, "receiver", 8080) as sink,
    ):

        def query(expr):
            code, response = api(prom, "/api/v1/query?" + urllib.parse.urlencode({"query": expr}))
            require(
                code == 200 and response.get("status") == "success", "Prometheus rejected candidate query"
            )
            return response["data"]["result"]

        scope = '{cluster="' + q.owner + '",job="iacstack-controller"}'
        for signal in ("up", "iacstack_resource_health_available", "iacstack_run_request_health_available"):
            wait(
                lambda: known_readable(query(signal + scope)),
                "Both candidate replicas not known readable: " + signal,
                180,
            )
        count = query(
            'count(count by(namespace,stack)(iacstack_stack_state{cluster="'
            + q.owner
            + '",job="iacstack-controller"}))'
        )
        require(count and float(count[0]["value"][1]) > 0, "Actual fleet metrics missing")
        engine = query(
            'count(count by(namespace,stack)(iacstack_execution_engine{engine="'
            + q.driver
            + '",cluster="'
            + q.owner
            + '"}))'
        )
        require(engine and float(engine[0]["value"][1]) >= 1, "No " + q.driver + " engine series")

        def healthy():
            code, loaded = api(prom, "/api/v1/rules")
            require(code == 200, "Rule API unavailable")
            return evaluated_rules(loaded, expected_alerts)

        # The reference group has interval 1m. Successful discovery and a
        # first scrape can precede that group's initial evaluation.
        wait(healthy, "Rules never completed a successful evaluation", 135)
        datasource = {
            "name": "Kind candidate Prometheus",
            "uid": "iacstack-kind-prometheus",
            "type": "prometheus",
            "access": "proxy",
            "url": "http://prometheus:9090",
            "isDefault": True,
        }
        require(
            api(grafana, "/api/datasources", datasource, password)[0] in {200, 201},
            "Grafana datasource creation failed",
        )
        dashboard.pop("__inputs", None)
        dashboard["id"] = None

        def replace(value):
            if isinstance(value, dict):
                return {k: replace(v) for k, v in value.items()}
            if isinstance(value, list):
                return [replace(v) for v in value]
            if isinstance(value, str):
                return value.replace("${DS_PROMETHEUS}", "iacstack-kind-prometheus")
            return value

        imported = replace(dashboard)
        require(
            api(grafana, "/api/dashboards/db", {"dashboard": imported, "overwrite": True}, password)[0]
            == 200,
            "Native dashboard import failed",
        )
        require(
            api(grafana, "/api/dashboards/uid/" + imported["uid"])[0] == 200,
            "Anonymous viewer cannot read imported dashboard",
        )
        require(
            api(
                grafana, "/api/datasources", datasource | {"name": "must-be-denied", "uid": "must-be-denied"}
            )[0]
            in {401, 403},
            "Anonymous Viewer could write datasource",
        )
        now = int(time.time() * 1000)
        for panel in imported["panels"]:
            targets = []
            for source in panel.get("targets", []):
                target = dict(source)
                expr = target["expr"].replace("$__rate_interval", "1m")
                for key, value in {
                    "cluster": q.owner,
                    "job": "iacstack-controller",
                    "namespace": ".*",
                    "stack": ".*",
                }.items():
                    expr = expr.replace("$" + key, value)
                result = query(expr)
                target.update(
                    expr=expr,
                    datasource={"type": "prometheus", "uid": "iacstack-kind-prometheus"},
                    intervalMs=15000,
                    maxDataPoints=300,
                )
                targets.append(target)
                queries.append({"panelID": panel["id"], "refID": target["refId"], "seriesCount": len(result)})
            if targets:
                code, response = api(
                    grafana,
                    "/api/ds/query",
                    {"queries": targets, "from": str(now - 3600000), "to": str(now)},
                    password,
                )
                require(
                    code == 200
                    and all(
                        not response["results"][x["refId"]].get("error")
                        and response["results"][x["refId"]].get("status", 200) < 400
                        for x in targets
                    ),
                    "Grafana candidate query failed",
                )
        require(queries, "Dashboard had no native queries")
        wait(
            lambda: (value := api(sink, "/events"))[0] == 200
            and any(
                a.get("labels", {}).get("alertname") == "IaCStackKindDeliveryProbe"
                for event in value[1]["events"]
                for a in event["alerts"]
            ),
            "No local-only Alertmanager delivery",
            120,
        )
    summary = {
        "stacks": int(count[0]["value"][1]),
        q.driver: int(engine[0]["value"][1]),
        "dashboardSHA256": hashlib.sha256(dashboard_bytes).hexdigest(),
        "rulesSHA256": hashlib.sha256(rules).hexdigest(),
        "queries": queries,
        "productRulesLoaded": len(expected_alerts),
        "localFixtureDelivery": "PASS",
        "externalDestinations": 0,
        "services": "ClusterIP only",
        "limitsMemoryMi": 2112,
        "browserVisualAcceptance": "NOT_RUN",
        "freshUnknownMissingSemantics": "Kind/PromQL matrix remains separate; API query success alone is not semantic acceptance",
        "images": IMAGES,
    }
    (q.lab.output / "observability.json").write_text(json.dumps(summary, indent=2) + "\n")
