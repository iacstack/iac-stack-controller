#!/usr/bin/env python3
"""Extract fixed diagnostic labels from private AWS lab evidence."""
import json
import re
import sys

COMPONENTS = {
    "AWS::EKS::Nodegroup": "EKS node group",
    "AWS::EKS::Cluster": "EKS cluster",
    "AWS::EKS::Addon": "EKS add-on",
    "AWS::EC2::VPC": "VPC",
    "AWS::EC2::Subnet": "subnet",
    "AWS::EC2::Route": "route",
}
# These identifiers are already public in the lab's bootstrap or AWS docs.
ROLES = (
    "iacstack-e2e-github", "iacstack-e2e-eks-cluster", "iacstack-e2e-eks-node",
    "iacstack-e2e-runner", "iacstack-e2e-artifact", "AWSServiceRoleForAmazonEKS",
    "AWSServiceRoleForAmazonEKSNodegroup", "AWSServiceRoleForAutoScaling",
)
ROLE = re.compile(
    r"(?:on resource\s*:\s*|SLR\s*:\s*|(?:for|on)\s+)(?:role\s+)?"
    r"""["'\x60]?(?:arn:aws:iam::[0-9]{12}:role/|/)?(?:[A-Za-z0-9+=,.@_-]+/)*("""
    + "|".join(map(re.escape, ROLES)) + r")(?![A-Za-z0-9+=,.@_/-])"
)
ACTIONS = ("iam:GetRole", "iam:PassRole", "iam:CreateServiceLinkedRole")
STATUS = ("CREATE_FAILED", "UPDATE_FAILED", "DELETE_FAILED")


def summarize(document):
    lines = set()
    for row in document.get("StackEvents", []):
        if row.get("ResourceStatus") not in STATUS:
            continue
        reason = row.get("ResourceStatusReason") or ""
        if re.search(r"resource creation cancell?ed", reason, re.I):
            continue
        component = COMPONENTS.get(row.get("ResourceType"), "CloudFormation resource")
        result = "failure not classified; details remain private"
        if re.search(r"not authorized|AccessDenied|denied|does not have permission|insufficient", reason, re.I) or any(a in reason for a in ACTIONS):
            action = next((a for a in ACTIONS if a in reason), None)
            if action:
                target = ROLE.search(reason)
                label = f" for `{target.group(1)}`" if target else " (target not on the public allowlist)"
                result = f"`{action}` denied{label}"
            else:
                result = "AWS authorization denied; details remain private"
        elif "not allowed in publicAccessCidrs" in reason:
            result = "EKS rejected the API endpoint CIDR"
        elif "NodeCreationFailure" in reason:
            result = "NodeCreationFailure: instances did not join the cluster"
        elif "AsgInstanceLaunchFailures" in reason:
            result = "AsgInstanceLaunchFailures: Auto Scaling could not launch an instance"
        lines.add(f"- {component} (`{row['ResourceStatus']}`): {result}")
    return sorted(lines)


SUITE_FAILURES = (
    ("Expected exactly one disposable security group with no traffic permitted",
     "The test did not find exactly one tagged security group with no ingress or egress."),
    ("State is not encrypted and versioned", "The state encryption/versioning assertion failed."),
    ("runner-read ec2:DescribeNetworkInterfaces FAIL", "Runner preflight: DescribeNetworkInterfaces read failed."),
    ("runner-read ec2:DescribeVpcs FAIL", "Runner preflight: DescribeVpcs read failed."),
    ("runner-read ec2:DescribeSecurityGroups FAIL", "Runner preflight: DescribeSecurityGroups read failed."),
    ("runner-read s3:GetBucketLocation FAIL", "Runner preflight: GetBucketLocation read failed."),
    ("State lock leaked", "The test found an S3 state lock after the workflow completed."),
    ("AWS resources created before approval", "A tagged AWS resource existed before approval."),
    ("IaCStack destroy left an AWS security group", "The destroy workflow left a tagged security group."),
    ("IaCStack destroy did not finish", "The destroy workflow did not finish."),
    ("compose-aws-state: reached terminal state before managed gate",
     "The AWS-state workflow finished before opening the approval gate."),
    ("compose-aws-state: expected Ready; received", "The AWS-state workflow did not reach Ready."),
    ("Managed gate compose-aws-state", "The AWS-state approval gate did not become available."),
)
AWS_CODES = ("AccessDenied", "UnauthorizedOperation", "NoSuchKey", "InvalidClientTokenId")


POD_FAILURES = (
    ("Policy Gate evaluation failed; no deploy decision.", "The Policy Gate CLI failed before producing a deploy decision."),
    ("invalid deployment action", "The Policy Gate adapter rejected an invalid deployment action."),
    ("Error acquiring the state lock", "The IaC engine could not acquire the state lock."),
    ("Error releasing the state lock", "The IaC engine could not release the state lock."),
    ("Saved plan is stale", "The saved plan was rejected because the state changed."),
    ("Saved plan does not match the given state", "The saved plan did not match the current state."),
    ("Inconsistent dependency lock file", "The provider dependency lock file differed from the saved plan."),
    ("Failed to load plugin schemas", "The IaC engine could not load a provider schema."),
    ("Error deleting Security Group", "The AWS provider failed to delete the security group."),
    ("DependencyViolation", "AWS reported an EC2 dependency violation."),
    ("UnauthorizedOperation", "AWS reported UnauthorizedOperation."),
    ("AccessDenied", "AWS reported AccessDenied."),
    ("DeleteSecurityGroup", "The pod log references the EC2 DeleteSecurityGroup operation."),
    ("claim rejeitado pela intenção vigente", "The IaCStack CLI rejected the authorization claim."),
    ("prazo para obter o claim expirou", "The IaCStack CLI authorization claim timed out."),
    ("não foi possível confirmar o claim", "The IaCStack CLI could not confirm its authorization claim."),
    ("Destroy complete!", "The IaC engine reported destroy complete."),
    ("No changes. No objects need to be destroyed.", "The destroy verification plan had no remaining objects."),
    ("NoCredentialProviders", "The provider did not find AWS credentials."),
    ("Failed to load artifact", "Argo failed to load an artifact."),
    ("NoSuchKey", "An expected S3 object was not found."),
    ("failed to open the state file", "The IaC engine failed to open the state file."),
)


POD_DENIED_ACTIONS = (
    "DescribeNetworkInterfaces", "DeleteNetworkInterface", "DetachNetworkInterface",
    "DeleteSecurityGroup", "DescribeSecurityGroups", "DescribeSecurityGroupRules",
    "RevokeSecurityGroupIngress", "RevokeSecurityGroupEgress", "DescribeTags",
    "CreateSecurityGroup", "CreateTags", "DeleteTags",
)


def summarize_pods(log):
    # Publish only fixed diagnostic phrases; never copy pod stdout/stderr to the public summary.
    findings = [f"- {label}" for token, label in POD_FAILURES if token.casefold() in log.casefold()]
    for name in POD_DENIED_ACTIONS:
        action = re.escape(name)
        sdk = rf"operation error EC2:\s*{action}\b[^\r\n]{{0,512}}?\b(?:UnauthorizedOperation|AccessDenied)\b"
        denied = rf"not authorized to perform:\s*ec2:{action}\b"
        if re.search(sdk, log, re.I) or re.search(denied, log, re.I):
            findings.append(f"- AWS denied `ec2:{name}`.")
    return findings or ["- Failed pod logs were found, but no known failure signature matched."]


def summarize_suite(log):
    findings = [label for needle, label in SUITE_FAILURES if needle in log]
    findings += [f"AWS error code: `{code}`" for code in AWS_CODES
                 if re.search(r"\(" + code + r"\)|\bcode\s*[:=]\s*" + code + r"\b", log)]
    return ["- " + label for label in findings] or ["- No allowlisted suite failure was identified."]


SAFE_STEPS = ("opa", "checkov", "plan", "approval", "apply", "checkout", "prepare", "initialize", "report",
              "export-plan", "workspace", "validate", "destroy", "run", "main")
SAFE_REASONS = (
    ("ErrImagePull", "Kubernetes reported an image pull failure."),
    ("ImagePullBackOff", "Kubernetes reported an image pull backoff."),
    ("FailedScheduling", "Kubernetes reported a pod scheduling failure."),
    ("OOMKilled", "Kubernetes reported a container killed due to memory pressure."),
    ("AccessDenied", "AWS reported AccessDenied."),
    ("UnauthorizedOperation", "AWS reported UnauthorizedOperation."),
    ("NoCredentialProviders", "The workload could not find AWS credentials."),
    ("exec format error", "A container failed with an executable format error."),
)


def workflow_operation(workflow):
    for parameter in workflow.get("spec", {}).get("arguments", {}).get("parameters", []):
        if parameter.get("name") != "intent":
            continue
        try:
            request = json.loads(parameter.get("value", ""))
        except (TypeError, ValueError):
            return None
        intent = request.get("intent") if isinstance(request, dict) else None
        operation = intent.get("operation") if isinstance(intent, dict) else None
        return operation if operation in ("apply", "destroy") else None
    return None


def summarize_workload(document):
    lines = set()
    for pod in document.get("pods", {}).get("items", []):
        labels = pod.get("metadata", {}).get("labels", {})
        step = labels.get("tekton.dev/pipelineTask")
        if step not in ("plan", "apply") or not labels.get("tekton.dev/pipelineRun"):
            continue
        for entry in pod.get("status", {}).get("containerStatuses", []):
            term = entry.get("state", {}).get("terminated", {})
            code = term.get("exitCode")
            if entry.get("name") == "step-main" and code:
                category = {1: "generic", 2: "configuration", 126: "permission",
                            127: "missing executable", 137: "killed", 143: "termination"}.get(code, "other")
                lines.add(f"- Tekton {step} failed ({category}).")
            elif entry.get("name") == "step-main" and code == 0:
                lines.add(f"- Tekton {step} completed.")
    for workflow in document.get("workflows", {}).get("items", []):
        status = workflow.get("status", {})
        if status.get("phase") not in ("Failed", "Error"):
            continue
        for node in status.get("nodes", {}).values():
            if node.get("phase") not in ("Failed", "Error") or node.get("type") not in ("Pod", "Container"):
                continue
            step = node.get("templateName")
            if step not in SAFE_STEPS:
                step = "other"
            operation = workflow_operation(workflow)
            prefix = f"The `{operation}` workflow" if operation else "A workflow"
            lines.add(f"- {prefix} container failed in step `{step}`.")
    # Match fixed conditions in metadata, but never emit the underlying text.
    raw = json.dumps(document)
    lines.update("- " + label for token, label in SAFE_REASONS if token in raw)
    return sorted(lines) or ["- No allowlisted workload failure was identified."]


# Match private text to fixed labels. Never interpolate the matched log line,
# a supplied path, an AWS account, a digest, an endpoint, or a token.
SESSION_SIGNATURES = (
    (r"(?:INSTALLATION|UPGRADE) FAILED:", "Helm failed installing or upgrading Argo."),
    (r"computed checksum did not match|FAILED open or read", "The Argo chart integrity check did not pass."),
    (r"curl: \((?:6|7|22|28|35|60)\)", "The session reported an HTTP, DNS, or TLS download failure."),
    (r"timed out waiting for the condition|exceeded its progress deadline",
     "A Kubernetes rollout or readiness wait timed out."),
    (r"no space left on device", "The build runner reported insufficient disk space."),
    (r"toomanyrequests|ratelimitexceeded|429 Too Many Requests", "A container registry reported rate limiting."),
    (r"failed to push|error pushing", "The Docker build reported a registry push failure."),
    (r"no matching manifest|exec format error", "The container image or executable did not match the platform."),
    (r"Run-scoped ECR tag already exists", "The ECR tag already existed for this run; the harness refused to reuse it."),
    (r"one or more workspace version deletions", "S3 reported a failed workspace version deletion."),
    (r"Transient workspace objects still remain", "The workspace check still found eligible object versions."),
)

SESSION_AWS_OPERATIONS = (
    "ListObjectVersions", "DeleteObjects", "GetAuthorizationToken",
    "ListPodIdentityAssociations", "CreatePodIdentityAssociation", "DescribePodIdentityAssociation",
    "DescribeImages", "BatchGetImage", "InitiateLayerUpload", "CompleteLayerUpload", "PutImage",
)

PREPARE_PHASES = {
    "candidate-source": "frozen candidate source checks",
    "pod-identity": "Argo Pod Identity",
    "argo-chart": "Argo chart download and integrity",
    "argo-tls": "Argo TLS preparation",
    "argo-rollout": "Argo install and rollout",
    "registry-login": "private ECR login",
    "controller-image": "controller image preparation",
    "terraform-image": "Terraform runner image preparation",
    "tofu-image": "OpenTofu runner image preparation",
    "terminal-cli": "candidate CLI extraction and smoke test",
    "policy-gate-image": "Policy Gate derivative image preparation",
}


def summarize_session(log):
    findings = [
        label for pattern, label in SESSION_SIGNATURES if re.search(pattern, log, re.I)
    ]
    for phase, label in PREPARE_PHASES.items():
        if re.search(rf"^\[eks\] prepare-stage={phase} status=FAIL$", log, re.M):
            findings.append(f"Preparation failed during {label}.")
    for operation in SESSION_AWS_OPERATIONS:
        # DescribeImages may report ImageNotFoundException in the expected
        # before-build check. Report only authorization failures here.
        aws_cli = rf"\((?:AccessDenied(?:Exception)?|UnauthorizedOperation|Forbidden|403)\)\s+when calling the {operation}\s+operation"
        if re.search(aws_cli, log, re.I):
            findings.append(f"AWS authorization failed during `{operation}`.")
    return ["- " + label for label in findings] or ["- No allowlisted session error was identified."]


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as src:
        mode = sys.argv[2] if len(sys.argv) > 2 else "cloudformation"
        if mode == "suite":
            messages = summarize_suite(src.read())
        elif mode == "pods":
            messages = summarize_pods(src.read())
        elif mode == "session":
            messages = summarize_session(src.read())
        elif mode == "status":
            messages = summarize_workload(json.load(src))
            # Only these static classification labels go to the diagnostic step log.
            for message in messages:
                if message.startswith("- Tekton ") or any(message == "- " + v for _, v in SAFE_REASONS):
                    print(message, file=sys.stderr)
        else:
            messages = summarize(json.load(src))
    print("\n".join(messages or ["- No classified CloudFormation failures were recorded."]))
