#!/usr/bin/env python3
"""Render or install the EKS lab's one-time bootstrap using the AWS CLI."""
import argparse
import copy
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import unquote

REPO = "iacstack/iac-stack-controller"
REPO_ID = "1476867410"
OWNER_ID = "362765972"
ENVIRONMENT = "aws-e2e"
PROVIDER = "token.actions.githubusercontent.com"
TAG = "IaCStackLab"
TAG_VALUE = "eks-e2e"
PREFIX = "iacstack-eks-e2e/"
ROLE_NAMES = {kind: f"iacstack-e2e-{kind}" for kind in (
    "github", "eks-cluster", "eks-node", "runner", "artifact"
)}
ECR_REPOSITORY = "iacstack-e2e"
OWNER_TAG = {"Key": TAG, "Value": TAG_VALUE}
SLR = {
    "AWSServiceRoleForAmazonEKS": "eks.amazonaws.com",
    "AWSServiceRoleForAmazonEKSNodegroup": "eks-nodegroup.amazonaws.com",
    "AWSServiceRoleForAutoScaling": "autoscaling.amazonaws.com",
}

def statement(sid, actions, resources="*", conditions=None):
    row = {"Sid": sid, "Effect": "Allow", "Action": actions, "Resource": resources}
    if conditions:
        row["Condition"] = conditions
    return row

def policy(*statements):
    return {"Version": "2012-10-17", "Statement": list(statements)}

def trust(service, actions, condition=None):
    row = {"Effect": "Allow", "Principal": {"Service": service}, "Action": actions}
    if condition:
        row["Condition"] = condition
    return policy(row)

def make_configuration(args):
    account, region, bucket = args.account, args.region, args.bucket
    roles = {k: f"arn:aws:iam::{account}:role/{v}" for k, v in ROLE_NAMES.items()}
    aws_regional = f"{region}:{account}"
    eks = f"arn:aws:eks:{aws_regional}"
    ec2 = f"arn:aws:ec2:{aws_regional}"
    cfn = f"arn:aws:cloudformation:{aws_regional}:stack/iacstack-e2e-*/*"
    ecr = f"arn:aws:ecr:{aws_regional}:repository/{ECR_REPOSITORY}"
    bucket_arn = f"arn:aws:s3:::{bucket}"
    # New GitHub repositories use an immutable owner/repository subject format.
    # Accept either exact default encoding, always enforcing both immutable IDs.
    owner, repo_name = REPO.split("/")
    role_claims = {f"{PROVIDER}:{k}": v for k, v in {
        "aud": "sts.amazonaws.com",
        "sub": [f"repo:{owner}@{OWNER_ID}/{repo_name}@{REPO_ID}:environment:{ENVIRONMENT}",
                f"repo:{REPO}:environment:{ENVIRONMENT}"],
        "repository_id": REPO_ID, "repository_owner_id": OWNER_ID,
        "actor_id": args.actor_id, "ref": [f"refs/heads/{b}" for b in args.branch],
    }.items()}
    gh_trust = policy({
        "Effect": "Allow",
        "Principal": {"Federated": f"arn:aws:iam::{account}:oidc-provider/{PROVIDER}"},
        "Action": "sts:AssumeRoleWithWebIdentity",
        "Condition": {"StringEquals": role_claims},
    })
    regional = {"StringEquals": {"aws:RequestedRegion": region}}
    requested = {"StringEquals": {
        "aws:RequestedRegion": region, f"aws:RequestTag/{TAG}": TAG_VALUE,
    }}
    owned = {"StringEquals": {f"aws:ResourceTag/{TAG}": TAG_VALUE}}
    def obj(suffix):
        return f"{bucket_arn}/{PREFIX}*/{suffix}"

    def list_prefixes(*suffixes):
        return {"StringLike": {"s3:prefix": [f"{PREFIX}*/{s}" for s in suffixes]}}

    ec2_vpc, ec2_subnet, ec2_igw, ec2_routes, ec2_sg = (
        f"{ec2}:{k}/*" for k in (
            "vpc", "subnet", "internet-gateway", "route-table", "security-group"
        )
    )
    net = [ec2_vpc, ec2_subnet, ec2_igw, ec2_routes]
    scoped_eks = [
        f"{eks}:cluster/iacstack-e2e-*",
        *[f"{eks}:{k}/iacstack-e2e-*/*" for k in (
            "nodegroup", "addon", "access-entry", "podidentityassociation",
        )],
    ]
    def pod_trust(service_account, namespace):
        return trust("pods.eks.amazonaws.com", ["sts:AssumeRole", "sts:TagSession"], {
            "StringEquals": {
                "aws:RequestTag/kubernetes-service-account": service_account,
            },
            "StringLike": {
                "aws:RequestTag/eks-cluster-arn": scoped_eks[0],
                "aws:RequestTag/kubernetes-namespace": namespace,
            },
        })

    gh = policy(
        statement("LabStack", ["cloudformation:CreateStack", "cloudformation:DeleteStack",
                   "cloudformation:DescribeStacks", "cloudformation:DescribeStackEvents",
                   "cloudformation:DescribeStackResources", "cloudformation:ListStackResources",
                   "cloudformation:GetTemplate"], cfn),
        statement("LabTemplateAndDiscovery", [
            "cloudformation:ValidateTemplate", "ec2:DescribeAvailabilityZones", "ec2:DescribeImages",
            "ec2:DescribeInstanceTypes", "ec2:DescribeVpcs", "ec2:DescribeVpcAttribute",
            "ec2:DescribeSubnets", "ec2:DescribeSubnetAttribute", "ec2:DescribeRouteTables",
            "ec2:DescribeInternetGateways", "ec2:DescribeSecurityGroups", "ec2:DescribeSecurityGroupRules",
            "ec2:DescribeNetworkInterfaces", "ec2:DescribeInstances", "ec2:DescribeNatGateways",
            "ec2:DescribeVolumes", "ec2:DescribeTags", "ec2:DescribeInstanceStatus",
            "ec2:DescribeDhcpOptions", "ec2:DescribeNetworkAcls", "ec2:DescribeVpcEndpoints",
            "eks:DescribeAddonVersions", "eks:DescribeAddonConfiguration",
            "eks:DescribeClusterVersions", "eks:ListClusters",
            "elasticloadbalancing:DescribeLoadBalancers",
        ], conditions=regional),
        statement("CreateTaggedNetwork", ["ec2:CreateVpc", "ec2:CreateSubnet",
                   "ec2:CreateInternetGateway", "ec2:CreateRouteTable"], net, requested),
        statement("CreateInLabVpc", ["ec2:CreateSubnet", "ec2:CreateRouteTable"], ec2_vpc, owned),
        statement("ModifyLabNetwork", [
            "ec2:DeleteVpc", "ec2:ModifyVpcAttribute", "ec2:ModifySubnetAttribute",
            "ec2:AttachInternetGateway", "ec2:DetachInternetGateway", "ec2:DeleteInternetGateway",
            "ec2:DeleteSubnet", "ec2:AssociateRouteTable", "ec2:DisassociateRouteTable",
            "ec2:CreateRoute", "ec2:DeleteRoute", "ec2:ReplaceRoute", "ec2:DeleteRouteTable",
        ], net, owned),
        statement("TagNetworkAtCreation", "ec2:CreateTags", net, {"StringEquals": {
            "ec2:CreateAction": ["CreateVpc", "CreateSubnet", "CreateInternetGateway", "CreateRouteTable"],
        }}),
        statement("DeleteOrphanLabSecurityGroup", "ec2:DeleteSecurityGroup", ec2_sg, owned),
        statement("CreateTaggedEKS", "eks:CreateCluster", "*", requested),
        statement("ManageNamedEKS", [
            "eks:CreateNodegroup", "eks:DeleteNodegroup", "eks:DescribeNodegroup",
            "eks:DescribeCluster", "eks:DeleteCluster", "eks:UpdateClusterConfig", "eks:DescribeUpdate",
            "eks:CreateAddon", "eks:DescribeAddon", "eks:DeleteAddon", "eks:UpdateAddon", "eks:ListAddons",
            "eks:ListNodegroups", "eks:CreatePodIdentityAssociation", "eks:DescribePodIdentityAssociation",
            "eks:DeletePodIdentityAssociation", "eks:UpdatePodIdentityAssociation", "eks:ListPodIdentityAssociations",
            "eks:ListAccessEntries", "eks:DescribeAccessEntry", "eks:ListAssociatedAccessPolicies",
            "eks:TagResource", "eks:ListTagsForResource",
        ], scoped_eks),
        statement("ManageOwnLabAccessEntry", ["eks:CreateAccessEntry", "eks:AssociateAccessPolicy",
                   "eks:DisassociateAccessPolicy", "eks:DeleteAccessEntry"], scoped_eks,
                  {"StringEquals": {"eks:principalArn": roles["github"]}}),
        # Troubleshooting can read only the pre-created lab roles.
        statement("ReadLabRoles", ["iam:GetRole", "iam:ListRolePolicies",
                   "iam:GetRolePolicy", "iam:ListAttachedRolePolicies"], list(roles.values())),
        # CreateNodegroup checks whether its AWS service-linked role exists.
        statement("ReadEKSNodegroupServiceRole", "iam:GetRole",
                  f"arn:aws:iam::{account}:role/aws-service-role/eks-nodegroup.amazonaws.com/"
                  "AWSServiceRoleForAmazonEKSNodegroup"),
        statement("PassEKSInfraRoles", "iam:PassRole", [roles["eks-cluster"], roles["eks-node"]], {
            "StringEquals": {"iam:PassedToService": ["eks.amazonaws.com", "ec2.amazonaws.com"]},
        }),
        statement("PassPodRoles", "iam:PassRole", [roles["runner"], roles["artifact"]], {
            "StringEquals": {"iam:PassedToService": "pods.eks.amazonaws.com"},
        }),
        statement("RegistryLogin", "ecr:GetAuthorizationToken", conditions=regional),
        statement("PushTestImages", [
            "ecr:BatchCheckLayerAvailability", "ecr:BatchGetImage", "ecr:GetDownloadUrlForLayer",
            "ecr:CompleteLayerUpload", "ecr:DescribeImages", "ecr:DescribeRepositories",
            "ecr:InitiateLayerUpload", "ecr:PutImage", "ecr:UploadLayerPart",
        ], ecr),
        statement("LabBucketLocation", "s3:GetBucketLocation", bucket_arn),
        statement("ListLabSubpaths", ["s3:ListBucket", "s3:ListBucketVersions"], bucket_arn,
                  list_prefixes("session.json", "state/*", "evidence/*", "artifacts/*")),
        statement("SessionMetadata", ["s3:GetObject", "s3:PutObject"], obj("session.json")),
        statement("ReadStateForAssertions", ["s3:GetObject", "s3:GetObjectVersion"], obj("state/*")),
        statement("KeepPrivateTestEvidence", ["s3:GetObject", "s3:PutObject"], obj("evidence/*")),
    )
    s3_data = ["s3:GetObject", "s3:PutObject", "s3:AbortMultipartUpload", "s3:ListMultipartUploadParts"]
    runner = policy(
        statement("LabBucketLocation", "s3:GetBucketLocation", bucket_arn),
        statement("ListRunnerSubpaths", "s3:ListBucket", bucket_arn, list_prefixes("state/*", "artifacts/*", "workspace/*")),
        statement("StateArtifactsAndWorkspace", s3_data, [obj("state/*"), obj("artifacts/*"), obj("workspace/*")]),
        statement("ReleaseTerraformLock", "s3:DeleteObject", obj("state/*.tflock")),
        statement("DescribeTestNetwork", ["ec2:DescribeVpcs", "ec2:DescribeSecurityGroups",
                   "ec2:DescribeSecurityGroupRules", "ec2:DescribeTags"], conditions=regional),
        # AWS provider checks attached ENIs before deleting a security group.
        statement("DescribeInterfacesBeforeDestroy", "ec2:DescribeNetworkInterfaces", conditions=regional),
        statement("CreateTaggedTestSecurityGroup", "ec2:CreateSecurityGroup", ec2_sg, requested),
        statement("SecurityGroupInLabVpc", "ec2:CreateSecurityGroup", ec2_vpc, owned),
        statement("TagGroupAtCreation", "ec2:CreateTags", ec2_sg, {
            "StringEquals": {"ec2:CreateAction": "CreateSecurityGroup"},
        }),
        statement("ManageLabTestSecurityGroup", ["ec2:DeleteSecurityGroup",
                   "ec2:AuthorizeSecurityGroupIngress", "ec2:AuthorizeSecurityGroupEgress",
                   "ec2:RevokeSecurityGroupIngress", "ec2:RevokeSecurityGroupEgress",
                   "ec2:CreateTags", "ec2:DeleteTags"], ec2_sg, owned),
        statement("TagTestRuleAtCreation", "ec2:CreateTags", f"{ec2}:security-group-rule/*", {
            "StringEquals": {"ec2:CreateAction": ["AuthorizeSecurityGroupIngress", "AuthorizeSecurityGroupEgress"]},
        }),
    )
    artifact = policy(
        statement("LabBucketLocation", "s3:GetBucketLocation", bucket_arn),
        statement("ListArtifactSubpaths", "s3:ListBucket", bucket_arn, list_prefixes("artifacts/*")),
        statement("ReadPublishedEvidence", ["s3:GetObject", "s3:GetObjectVersion"], obj("artifacts/*")),
    )
    # Avoid writing state to the same bucket name if it was later recreated in
    # another account. GetBucketLocation and object actions use the owner key.
    for identity_policy in (gh, runner, artifact):
        for entry in identity_policy["Statement"]:
            actions = entry["Action"]
            if isinstance(actions, str):
                actions = [actions]
            if all(action.startswith("s3:") for action in actions):
                conditions = entry.setdefault("Condition", {}).setdefault("StringEquals", {})
                conditions["s3:ResourceAccount"] = account

    trusts = {
        "github": gh_trust,
        "eks-cluster": trust("eks.amazonaws.com", "sts:AssumeRole"),
        "eks-node": trust("ec2.amazonaws.com", "sts:AssumeRole"),
        "runner": pod_trust(args.runner_sa, args.runner_namespace_glob),
        "artifact": pod_trust(args.argo_server_sa, args.argo_namespace),
    }
    attachments = {
        "eks-cluster": ["AmazonEKSClusterPolicy"],
        "eks-node": ["AmazonEKSWorkerNodePolicy", "AmazonEC2ContainerRegistryPullOnly", "AmazonEKS_CNI_Policy"],
    }
    variables = {
        "AWS_ACCOUNT_ID": account, "AWS_REGION": region, "AWS_ROLE_ARN": roles["github"],
        "EKS_CLUSTER_ROLE_ARN": roles["eks-cluster"], "EKS_NODE_ROLE_ARN": roles["eks-node"],
        "EKS_RUNNER_ROLE_ARN": roles["runner"], "EKS_ARTIFACT_ROLE_ARN": roles["artifact"],
        "EKS_LAB_BUCKET": bucket, "ECR_REPOSITORY": ECR_REPOSITORY,
        "AWS_E2E_ACTOR_ID": args.actor_id,
    }
    return {
        "trust": trusts, "inline": {"github": gh, "runner": runner, "artifact": artifact},
        "managedPolicies": attachments, "variables": variables,
    }

class AwsError(Exception):
    pass

def bootstrap(args, cfg):
    def aws(*command):
        proc = subprocess.run(["aws", *command, "--profile", args.profile, "--region", args.region,
                               "--output", "json", "--no-cli-pager"], capture_output=True, text=True)
        if proc.returncode:
            raise AwsError(proc.stderr.strip())
        return json.loads(proc.stdout) if proc.stdout.strip() else None

    def existing(command, not_found):
        try:
            return aws(*command)
        except AwsError as error:
            if re.search(r"\((" + not_found + r")\)", str(error)):
                return None
            raise

    actual = aws("sts", "get-caller-identity")
    if actual["Account"] != args.account:
        raise AwsError("AWS profile did not resolve to --account. No changes made.")

    with tempfile.TemporaryDirectory(prefix="iacstack-e2e-bootstrap-") as directory:
        def doc(name, value):
            path = Path(directory) / f"{name}.json"
            path.write_text(json.dumps(value))
            return "file://" + str(path)

        if args.github_trust_only:
            # Update just the trust of the existing lab role. Never recreate the
            # role or change its permissions, and refuse unexpected trust drift.
            name = ROLE_NAMES["github"]
            role = aws("iam", "get-role", "--role-name", name)["Role"]
            if role["Path"] != "/" or OWNER_TAG not in role.get("Tags", []):
                raise AwsError(f"Refusing to update unmanaged IAM role: {name}")
            current = role["AssumeRolePolicyDocument"]
            if isinstance(current, str):
                current = json.loads(unquote(current))
            wanted = cfg["trust"]["github"]
            ref_key = f"{PROVIDER}:ref"

            def without_ref(document):
                result = copy.deepcopy(document)
                conditions = result["Statement"][0]["Condition"]["StringEquals"]
                refs = conditions.pop(ref_key)
                return result, refs

            try:
                current_base, current_refs = without_ref(current)
                wanted_base, wanted_refs = without_ref(wanted)
            except (TypeError, KeyError, IndexError) as error:
                raise AwsError("Unexpected GitHub trust structure; review it manually. No changes made.") from error
            if current_base != wanted_base:
                raise AwsError("GitHub trust differs beyond the branch list; review it manually. No changes made.")
            if isinstance(current_refs, str):
                current_refs = [current_refs]
            if not isinstance(current_refs, list) or not all(
                isinstance(ref, str) and ref.startswith("refs/heads/") and exact_branch(ref.removeprefix("refs/heads/"))
                for ref in current_refs
            ):
                raise AwsError("Current branch restriction is not an exact allowlist. No changes made.")
            if set(current_refs) != set(wanted_refs):
                aws("iam", "update-assume-role-policy", "--role-name", name,
                    "--policy-document", doc("github-trust", wanted))
            return

        bucket = args.bucket
        try:
            aws("s3api", "head-bucket", "--bucket", bucket, "--expected-bucket-owner", args.account)
            bucket_missing = False
        except AwsError as error:
            if not re.search(r"\((404|NotFound|NoSuchBucket)\)", str(error)):
                raise
            bucket_missing = True
        if bucket_missing:
            location = ("--create-bucket-configuration", f"LocationConstraint={args.region}") if args.region != "us-east-1" else ()
            aws("s3api", "create-bucket", "--bucket", bucket,
                "--object-ownership", "BucketOwnerEnforced", *location)
            aws("s3api", "put-public-access-block", "--bucket", bucket, "--expected-bucket-owner", args.account,
                "--public-access-block-configuration",
                "BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true")
            aws("s3api", "put-bucket-versioning", "--bucket", bucket, "--expected-bucket-owner", args.account,
                "--versioning-configuration", "Status=Enabled")
            aws("s3api", "put-bucket-encryption", "--bucket", bucket, "--expected-bucket-owner", args.account,
                "--server-side-encryption-configuration", doc("s3-encryption", {
                    "Rules": [{"ApplyServerSideEncryptionByDefault": {"SSEAlgorithm": "AES256"}}],
                }))
            aws("s3api", "put-bucket-lifecycle-configuration", "--bucket", bucket, "--expected-bucket-owner",
                args.account, "--lifecycle-configuration", doc("s3-lifecycle", {"Rules": [{
                    "ID": "ExpireLabSessionData", "Status": "Enabled", "Filter": {"Prefix": PREFIX},
                    "Expiration": {"Days": 14}, "NoncurrentVersionExpiration": {"NoncurrentDays": 14},
                    "AbortIncompleteMultipartUpload": {"DaysAfterInitiation": 2},
                }]}))
        else:
            def bucket_call(operation):
                return aws("s3api", operation, "--bucket", bucket, "--expected-bucket-owner", args.account)

            location = (bucket_call("get-bucket-location") or {}).get("LocationConstraint") or "us-east-1"
            public = bucket_call("get-public-access-block")["PublicAccessBlockConfiguration"]
            version = bucket_call("get-bucket-versioning").get("Status")
            algorithm = bucket_call("get-bucket-encryption")["ServerSideEncryptionConfiguration"]["Rules"][0][
                "ApplyServerSideEncryptionByDefault"]["SSEAlgorithm"]
            rules = bucket_call("get-bucket-ownership-controls")["OwnershipControls"]["Rules"]
            if (location != args.region or not all(public.values()) or version != "Enabled"
                or algorithm != "AES256" or not any(r["ObjectOwnership"] == "BucketOwnerEnforced" for r in rules)):
                raise AwsError("Existing bucket must use this region, all public access blocks, versioning, SSE-S3 and BucketOwnerEnforced.")
            status = existing(("s3api", "get-bucket-policy-status", "--bucket", bucket,
                               "--expected-bucket-owner", args.account), "NoSuchBucketPolicy")
            if status and status["PolicyStatus"]["IsPublic"]:
                raise AwsError("Existing bucket policy is public. Refusing to reuse it.")

        gh_provider_arn = f"arn:aws:iam::{args.account}:oidc-provider/{PROVIDER}"
        gh_provider = existing(("iam", "get-open-id-connect-provider", "--open-id-connect-provider-arn",
                                gh_provider_arn), "NoSuchEntity")
        if gh_provider is None:
            aws("iam", "create-open-id-connect-provider", "--url", f"https://{PROVIDER}",
                "--client-id-list", "sts.amazonaws.com")
        elif "sts.amazonaws.com" not in gh_provider["ClientIDList"]:
            raise AwsError("Existing GitHub OIDC provider does not allow sts.amazonaws.com; review it manually.")

        for name, service in SLR.items():
            if existing(("iam", "get-role", "--role-name", name), "NoSuchEntity") is None:
                aws("iam", "create-service-linked-role", "--aws-service-name", service)

        registry = existing(("ecr", "describe-repositories", "--registry-id", args.account,
                             "--repository-names", ECR_REPOSITORY), "RepositoryNotFoundException")
        if registry is None:
            aws("ecr", "create-repository", "--repository-name", ECR_REPOSITORY,
                "--image-tag-mutability", "IMMUTABLE",
                "--image-scanning-configuration", "scanOnPush=true", "--tags", json.dumps([OWNER_TAG]))
            aws("ecr", "put-lifecycle-policy", "--registry-id", args.account,
                "--repository-name", ECR_REPOSITORY, "--lifecycle-policy-text", doc("ecr-lifecycle", {
                    "rules": [{"rulePriority": 1, "description": "Expire disposable CI images after 14 days",
                               "selection": {"tagStatus": "any", "countType": "sinceImagePushed",
                                             "countUnit": "days", "countNumber": 14},
                               "action": {"type": "expire"}}],
                }))
        else:
            resource = registry["repositories"][0]
            tags = aws("ecr", "list-tags-for-resource", "--resource-arn", resource["repositoryArn"])["tags"]
            if resource["imageTagMutability"] != "IMMUTABLE" or not any(
                t["Key"] == TAG and t["Value"] == TAG_VALUE for t in tags
            ):
                raise AwsError("Refusing to reuse existing ECR repository without the IaCStackLab tag and immutable tags.")

        # Install the GitHub role last so prerequisites exist before a dispatch can assume it.
        for key in ["eks-cluster", "eks-node", "runner", "artifact", "github"]:
            name = ROLE_NAMES[key]
            max_duration = 7200 if key == "github" else 3600
            wanted = doc(f"{key}-trust", cfg["trust"][key])
            current = existing(("iam", "get-role", "--role-name", name), "NoSuchEntity")
            if current is None:
                aws("iam", "create-role", "--role-name", name, "--assume-role-policy-document", wanted,
                    "--tags", json.dumps([OWNER_TAG]), "--max-session-duration", str(max_duration))
            else:
                if current["Role"]["Path"] != "/" or OWNER_TAG not in current["Role"].get("Tags", []):
                    raise AwsError(f"Refusing to replace unmanaged IAM role: {name}")
                expected_inline = {"IaCStackEKSLab"} if key in cfg["inline"] else set()
                got_inline = set(aws("iam", "list-role-policies", "--role-name", name)["PolicyNames"])
                expected_managed = {
                    f"arn:aws:iam::aws:policy/{n}" for n in cfg["managedPolicies"].get(key, [])
                }
                attached = aws("iam", "list-attached-role-policies", "--role-name", name)
                got_managed = {p["PolicyArn"] for p in attached["AttachedPolicies"]}
                if got_inline - expected_inline or got_managed - expected_managed:
                    raise AwsError(f"Refusing to update role with unexpected policies: {name}")
                aws("iam", "update-assume-role-policy", "--role-name", name,
                    "--policy-document", wanted)
                if current["Role"]["MaxSessionDuration"] != max_duration:
                    aws("iam", "update-role", "--role-name", name, "--max-session-duration", str(max_duration))
            for name_of_policy in cfg["managedPolicies"].get(key, []):
                aws("iam", "attach-role-policy", "--role-name", name,
                    "--policy-arn", f"arn:aws:iam::aws:policy/{name_of_policy}")
            if key in cfg["inline"]:
                aws("iam", "put-role-policy", "--role-name", name, "--policy-name", "IaCStackEKSLab",
                    "--policy-document", doc(f"{key}-permissions", cfg["inline"][key]))

def exact_branch(value):
    return (
        re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._/-]*", value) is not None
        and not value.startswith("refs/")
        and ".." not in value and "//" not in value
        and not value.endswith(("/", "."))
    )

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--account", required=True, help="Explicit 12-digit AWS lab account ID")
    parser.add_argument("--region", required=True)
    parser.add_argument("--bucket", required=True, help="Dedicated private S3 bucket for this lab")
    parser.add_argument("--actor-id", required=True, help="Numeric GitHub account ID of David")
    parser.add_argument("--branch", action="append", help="Exact allowed branch; repeat to extend")
    parser.add_argument("--runner-sa", default="iacstack-e2e-runner")
    parser.add_argument("--runner-namespace-glob", default="iacstack-e2e-*")
    parser.add_argument("--argo-server-sa", default="argo-workflows-server")
    parser.add_argument("--argo-namespace", default="argo-workflows")
    parser.add_argument("--profile", help="Named AWS CLI profile, required with --apply")
    parser.add_argument("--github-trust-only", action="store_true",
                        help="Render/update only the branch list in the existing GitHub role trust")
    parser.add_argument("--apply", action="store_true", help="Without this flag, output JSON without calling AWS")
    args = parser.parse_args()
    if args.github_trust_only and not args.branch:
        parser.error("--github-trust-only requires the complete, exact --branch allowlist")
    args.branch = list(dict.fromkeys(args.branch or ["test/alpha3-eks-homologation"]))
    if not re.fullmatch(r"[0-9]{12}", args.account):
        parser.error("invalid AWS account ID")
    if not re.fullmatch(r"[a-z]{2}-[a-z]+-[0-9]+", args.region) or args.region.startswith("cn-"):
        parser.error("expected a commercial AWS region")
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,61}[a-z0-9]", args.bucket):
        parser.error("expected a 3–63 character bucket name without dots")
    if not re.fullmatch(r"[1-9][0-9]*", args.actor_id or ""):
        parser.error("bootstrap requires a numeric --actor-id")
    if any(not exact_branch(b) for b in args.branch):
        parser.error("branches must be exact names without a refs/ prefix or wildcards")
    for value in [args.runner_sa, args.argo_server_sa, args.argo_namespace]:
        if not re.fullmatch(r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?", value):
            parser.error("expected Kubernetes DNS label for service account or namespace")
    if not re.fullmatch(r"iacstack-e2e-[a-z0-9-]*\*?", args.runner_namespace_glob):
        parser.error("runner namespaces must use the iacstack-e2e- prefix")
    if args.apply and not args.profile:
        parser.error("--apply requires --profile")
    cfg = make_configuration(args)
    if args.apply:
        try:
            bootstrap(args, cfg)
        except (AwsError, FileNotFoundError) as error:
            print(error, file=sys.stderr)
            return 1
        if args.github_trust_only:
            print("GitHub role trust branch allowlist verified or updated.")
        else:
            print(json.dumps(cfg["variables"], indent=2))
    else:
        print(json.dumps(cfg["trust"]["github"] if args.github_trust_only else cfg, indent=2))
    return 0

if __name__ == "__main__":
    sys.exit(main())
