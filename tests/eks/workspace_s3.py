"""Test-only hand-off adapter: use workflow-private S3 artifacts instead of a PVC.

The checked-in teaching examples remain explicit Argo YAML and unchanged.
No AWS credentials or configurable shell commands are embedded here.
"""
from copy import deepcopy


def convert(workflow, bucket, region, prefix):
    """Change only workspace transport. Mutates and returns the workflow document."""
    spec = workflow["spec"]
    claims = spec.pop("volumeClaimTemplates")
    if len(claims) != 1 or claims[0]["metadata"]["name"] != "workspace":
        raise ValueError("Unexpected workflow PVC; review the EKS transport adapter")
    spec.pop("volumeClaimGC", None)
    spec.setdefault("volumes", []).append({"name": "workspace", "emptyDir": {}})
    templates = {template["name"]: template for template in spec["templates"]}

    def location(name):
        return {
            "name": name,
            "path": "/workspace",
            "s3": {
                "bucket": bucket,
                "endpoint": f"s3.{region}.amazonaws.com",
                "region": region,
                "key": f"{prefix}/workspace/{{{{workflow.uid}}}}/{name}.tgz",
                "useSDKCreds": True,
            },
        }

    def produce(template, name):
        template.setdefault("outputs", {}).setdefault("artifacts", []).append(location(name))

    def consume(template, name):
        # Argo initializes the artifact-backed directory before the main container.
        # Don't also mount the generic emptyDir on that exact path.
        container = template["container"]
        container["volumeMounts"] = [m for m in container["volumeMounts"] if m["name"] != "workspace"]
        template.setdefault("inputs", {}).setdefault("artifacts", []).append(location(name))

    produce(templates["validate"], "validated")
    consume(templates["plan"], "validated")
    produce(templates["plan"], "planned")
    for name in ("opa", "checkov"):
        if name in templates:
            consume(templates[name], "planned")

    apply_bundle = "planned"
    if "check-plan-bundle" in templates:
        # The adoption example seals the workspace before human approval; its
        # verification and Apply must read the sealed bundle, not the first copy.
        prototype = templates["check-plan-bundle"]
        seal = deepcopy(prototype)
        seal["name"] = "seal-workspace"
        consume(seal, "planned")
        produce(seal, "sealed")
        consume(prototype, "sealed")
        spec["templates"].append(seal)
        matches = [step for group in templates["review"]["steps"] for step in group
                   if step["name"] == "seal-plan-bundle" and step["template"] == "check-plan-bundle"]
        if len(matches) != 1:
            raise ValueError("Adoption seal gate changed; review the EKS transport adapter")
        matches[0]["template"] = seal["name"]
        apply_bundle = "sealed"
    consume(templates["apply"], apply_bundle)
    return workflow
