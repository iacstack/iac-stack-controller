"""Policy-constrained provider ports. The caller supplies its own JSON transport."""
from governed import fingerprint, require


class Power:
    def __init__(self, call, inventory, validate_fence):
        self.call, self.inventory, self.validate_fence = call, inventory, validate_fence

    def read(self, reg):
        cfg = self.inventory[reg.binding]
        require(reg.target == cfg["vm"] and reg.action in ("start", "stop")
                and reg.expected == {"start": "running", "stop": "stopped"}[reg.action], "Scope")
        if reg.recipe == "aws-cli":
            region = ["--region", cfg["region"]]
            account = self.call(["aws", "sts", "get-caller-identity", *region])
            require(account["Account"] == cfg["account"], "Account")
            data = self.call(["aws", "ec2", "describe-instances", "--instance-ids", reg.target, *region])
            rows = [i for r in data["Reservations"] for i in r["Instances"]]
            require(len(rows) == 1 and rows[0]["InstanceId"] == reg.target and
                    any(t.get("Key") == "iacstack-enrollment" and t.get("Value") == cfg["tag"]
                        for t in rows[0].get("Tags", [])), "Enrollment")
            state = rows[0]["State"]["Name"]
        else:
            require(reg.recipe == "azure-cli", "Provider")
            sub = ["--subscription", cfg["subscription"]]
            who = self.call(["az", "account", "show", *sub])
            require(who["tenantId"] == cfg["tenant"] and who["id"] == cfg["subscription"], "Subscription")
            info = self.call(["az", "vm", "show", "--show-details", "--name", reg.target,
                              "--resource-group", cfg["group"], *sub])
            expected = ("/subscriptions/" + cfg["subscription"] + "/resourceGroups/" + cfg["group"]
                        + "/providers/Microsoft.Compute/virtualMachines/" + reg.target)
            require(info["id"].casefold() == expected.casefold() and info["vmId"] == cfg["uid"], "VM")
            state = {"VM running": "running", "VM stopped": "stopped"}.get(info["powerState"])
        require(state in ("running", "stopped"), "Unsettled")
        return state

    def prepare(self, reg):
        return fingerprint([self.inventory[reg.binding], reg.action, reg.version])

    def matches(self, reg, artifact):
        return artifact == self.prepare(reg)

    def apply(self, reg, artifact, fence):
        require(self.matches(reg, artifact) and self.read(reg) != reg.expected, "Changed")
        cfg = self.inventory[reg.binding]
        require(self.validate_fence(reg, artifact, fence), "LeaseLost")
        if reg.recipe == "aws-cli":
            self.call(["aws", "ec2", reg.action + "-instances", "--instance-ids", reg.target,
                       "--region", cfg["region"]])
        else:
            self.call(["az", "vm", reg.action, "--name", reg.target, "--resource-group", cfg["group"],
                       "--subscription", cfg["subscription"]])
