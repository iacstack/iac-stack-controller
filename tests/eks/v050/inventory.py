"""Read exact owned VPC/compute after teardown; never delete a discovered remnant."""
import json
import os
from pathlib import Path
import re
import subprocess
import time

QUERIES = {
    "instances": ("describe-instances", "Reservations", "vpc-id"),
    "vpcs": ("describe-vpcs", "Vpcs", "vpc-id"),
    "subnets": ("describe-subnets", "Subnets", "vpc-id"),
    "interfaces": ("describe-network-interfaces", "NetworkInterfaces", "vpc-id"),
    "securityGroups": ("describe-security-groups", "SecurityGroups", "vpc-id"),
    "routes": ("describe-route-tables", "RouteTables", "vpc-id"),
    "gateways": ("describe-internet-gateways", "InternetGateways", "attachment.vpc-id"),
    "natGateways": ("describe-nat-gateways", "NatGateways", "vpc-id"),
}

def require(value, reason):
    if not value: raise ValueError(reason)

def owned_vpc(resources):
    values = [r["PhysicalResourceId"] for r in resources.get("StackResourceSummaries", []) if r.get("ResourceType") == "AWS::EC2::VPC"]
    require(len(values) == 1 and re.fullmatch(r"vpc-[0-9a-f]+", values[0]), "Owned CloudFormation record has no unique VPC identity")
    return values[0]

def capture(vpc, aws):
    require(re.fullmatch(r"vpc-[0-9a-f]+", vpc), "Invalid exact owned VPC")
    result = {"vpcId": vpc, "scope": "exact session CloudFormation VPC and its compute/network; not an account-wide audit"}
    for name, (operation, key, filter_name) in QUERIES.items():
        flag = "--filter" if operation == "describe-nat-gateways" else "--filters"
        response = aws(operation, flag, "Name=" + filter_name + ",Values=" + vpc)
        require(isinstance(response.get(key), list), "Inventory response unknown: " + operation)
        result[name] = response[key]
    return result

def remaining(snapshot):
    instances = [x for reservation in snapshot["instances"] for x in reservation.get("Instances", [])]
    active = [x for x in instances if x.get("State", {}).get("Name") != "terminated"]
    counts = {"activeInstances": len(active), "terminatedInstancesObserved": len(instances) - len(active)}
    for name in QUERIES:
        if name == "instances": continue
        rows = snapshot[name]
        if name == "natGateways":
            counts["deletedNatGatewaysObserved"] = sum(x.get("State") == "deleted" for x in rows)
            rows = [x for x in rows if x.get("State") != "deleted"]
        counts[name] = len(rows)
    blocked = any(value for key, value in counts.items() if key not in {"terminatedInstancesObserved", "deletedNatGatewaysObserved"})
    return counts, blocked

def exact_ids(before):
    volumes = {b["Ebs"]["VolumeId"] for r in before["instances"] for i in r.get("Instances", []) for b in i.get("BlockDeviceMappings", []) if b.get("Ebs", {}).get("VolumeId")}
    gateways = {g["InternetGatewayId"] for g in before["gateways"]}
    require(all(re.fullmatch(r"vol-[0-9a-f]+", x) for x in volumes), "Invalid recorded node-volume identity")
    require(all(re.fullmatch(r"igw-[0-9a-f]+", x) for x in gateways), "Invalid recorded gateway identity")
    return {"volumes": sorted(volumes), "gateways": sorted(gateways)}

def archived_inventory(resources, session, aws):
    """Verify scoped remnants after a previous down. Never invent pre-delete IDs."""
    require(re.fullmatch(r"[a-z][a-z0-9-]{3,23}", session), "Unexpected session")
    rows = resources["StackResourceSummaries"]
    require(all(r.get("ResourceStatus") == "DELETE_COMPLETE" for r in rows),
            "Archived stack still has non-deleted resources")
    gateways = [r["PhysicalResourceId"] for r in rows if r["ResourceType"] == "AWS::EC2::InternetGateway"]
    require(len(gateways) == 1 and re.fullmatch(r"igw-[a-f0-9]+", gateways[0]), "Missing archived gateway ID")
    snapshot = capture(owned_vpc(resources), aws)
    counts, blocked = remaining(snapshot)
    # The attached gateway query alone would miss a detached gateway.
    cluster = "iacstack-e2e-" + session
    filters = [("describe-internet-gateways", "InternetGateways", "internet-gateway-id", gateways[0]),
               ("describe-volumes", "Volumes", "tag:IaCStackSession", session),
               ("describe-volumes", "Volumes", "tag:eks:cluster-name", cluster),
               ("describe-volumes", "Volumes", "tag-key", "kubernetes.io/cluster/" + cluster)]
    for volume in exact_ids(snapshot)["volumes"]:
        filters.append(("describe-volumes", "Volumes", "volume-id", volume))
    extra = {}
    for operation, key, name, identity in filters:
        hits = aws(operation, "--filters", f"Name={name},Values={identity}").get(key)
        require(isinstance(hits, list), "Unknown archive inventory response")
        extra[name + "=" + identity] = hits
        blocked = blocked or bool(hits)
    snapshot.update(counts=counts, archivedChecks=extra, zeroInCheckedScope=not blocked,
                    preDeleteVolumeInventoryAvailable=False,
                    limitation="Detached untagged volumes without surviving mappings cannot be excluded.")
    return snapshot


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["before", "after", "archived"])
    args = parser.parse_args()
    output = Path(os.environ["EKS_TEST_OUTPUT_DIR"])
    resources = json.loads((output / "own-resources.json").read_text())
    vpc = owned_vpc(resources)
    def aws(operation, *extra, absent=None):
        process = subprocess.run(["aws", "ec2", operation, *extra, "--output", "json"], capture_output=True, text=True)
        if process.returncode:
            if absent and "(" + absent + ")" in process.stderr: return None
            raise RuntimeError("Owned-resource inventory blocked: " + operation)
        return json.loads(process.stdout)
    path = output / ("v050-inventory-" + args.stage + ".json")
    require(not path.exists(), "Refusing to overwrite a completed inventory record")
    if args.stage == "before":
        snapshot = capture(vpc, aws)
        snapshot["exactResourceIds"] = exact_ids(snapshot)
        snapshot["retention"] = {"bootstrapS3Days": 14, "bootstrapECRDays": 14, "liveLifecycleVerified": False, "reason": "No new lifecycle-read permissions requested; existing resources require separate review"}
        path.write_text(json.dumps(snapshot, indent=2) + "\n")
        return
    if args.stage == "archived":
        snapshot = archived_inventory(resources, os.environ["EKS_SESSION_ID"], aws)
        path.write_text(json.dumps(snapshot, indent=2) + "\n")
        require(snapshot["zeroInCheckedScope"], "Remnant found in archived session scope")
        return
    before = json.loads((output / "v050-inventory-before.json").read_text())
    require(before["vpcId"] == vpc, "Inventory VPC changed")
    start = time.monotonic()
    while True:
        snapshot = capture(vpc, aws)
        counts, blocked = remaining(snapshot)
        extras = {}
        for name, operation, flag, key, error in [("volumes", "describe-volumes", "--volume-ids", "Volumes", "InvalidVolume.NotFound"), ("gateways", "describe-internet-gateways", "--internet-gateway-ids", "InternetGateways", "InvalidInternetGatewayID.NotFound")]:
            rows = []
            for identity in before["exactResourceIds"][name]:
                response = aws(operation, flag, identity, absent=error)
                if response is not None:
                    require(isinstance(response.get(key), list), "Unknown exact resource response")
                    rows.extend(response[key])
            extras[name] = rows
            blocked = blocked or bool(rows)
        snapshot.update(counts=counts, exactRemaining=extras, retention=before["retention"], zeroOwnedLiveResources=not blocked, observedSeconds=round(time.monotonic() - start, 2))
        if not blocked or time.monotonic() - start >= 180:
            path.write_text(json.dumps(snapshot, indent=2) + "\n")
            require(not blocked, "Owned compute/network remains after teardown; do not broaden permissions or delete arbitrary resources")
            return
        time.sleep(15)

if __name__ == "__main__": main()
