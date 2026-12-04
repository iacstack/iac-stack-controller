#!/usr/bin/env python3
"""Extract fixed diagnostic labels from private CloudFormation evidence."""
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


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as src:
        messages = summarize(json.load(src))
    print("\n".join(messages or ["- No classified CloudFormation failures were recorded."]))
