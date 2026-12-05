package iacstack.engine_test

import rego.v1

subject := data.iacstack.engine
fixture(typ, address, after) := {"type": typ, "address": address, "change": {"actions": ["create"], "after": after}}
ec2 := fixture("aws_instance", "aws_instance.vm", {"associate_public_ip_address": false})
db := fixture("aws_db_instance", "aws_db_instance.db", {"publicly_accessible": true})
private_db := fixture("aws_db_instance", "aws_db_instance.db", {"publicly_accessible": false})
subnet := fixture("aws_subnet", "aws_subnet.example", {"map_public_ip_on_launch": true})
kind := fixture("kubernetes_config_map_v1", "kubernetes_config_map_v1.example", {"data": {"message": "hello"}})
deny_kind := fixture("kubernetes_config_map_v1", "kubernetes_config_map_v1.example", {"data": {"message": "deny-me"}})
destroy_kind := {"type": kind.type, "address": kind.address, "change": {"actions": ["delete"], "after": null}}

make_input(profiles, changes, op) := {
	"profiles": profiles,
	"changes": changes,
	"operation": op,
	"exitCode": 2,
	"byType": {k: [c | some c in changes; c.type == k] | some item in changes; k := item.type},
}

test_ec2_only_skips_unrelated_modules if {
	i := make_input(["baseline", "compute", "network", "database", "storage"], [ec2], "apply")
	subject.gate == "AutoApply" with input as i
	r := subject.results with input as i
	r.network.decision == "NotApplicable"
	r.database.decision == "NotApplicable"
	r.storage.decision == "NotApplicable"
}

test_stacks_can_compose_multiple_profiles if {
	i := make_input(["compute", "database"], [ec2, private_db], "apply")
	subject.gate == "AutoApply" with input as i
}

test_database_rule_cannot_be_bypassed_by_compute if {
	i := make_input(["compute", "database"], [ec2, db], "apply")
	subject.gate == "Deny" with input as i
}

test_network_rule_applies_if_subnet_is_in_plan if {
	i := make_input(["compute", "network"], [ec2, subnet], "apply")
	subject.gate == "Deny" with input as i
}

test_unknown_profile_stops_even_without_changes if {
	i := object.union(make_input(["unknown"], [], "apply"), {"exitCode": 0})
	subject.gate == "Error" with input as i
}

test_missing_module_is_error if {
	i := make_input(["missing"], [ec2], "apply")
	subject.gate == "Error" with input as i with data.iacstack_profiles as {"missing": ["not-installed"]}
}

test_no_scope_does_not_grant_coverage if {
	i := make_input(["database", "network", "storage"], [ec2], "apply")
	subject.gate == "Deny" with input as i
}

test_pci_gate_applies_only_to_pci if {
	subject.gate == "RequireApproval" with input as make_input(["pci"], [ec2], "apply")
	subject.gate == "AutoApply" with input as make_input(["non-pci"], [ec2], "apply")
}

test_shared_module_deduplicated if {
	r := subject.results with input as make_input(["baseline", "pci"], [ec2], "apply")
	count(r) == 6
}

test_kind_applies_or_blocks if {
	subject.gate == "AutoApply" with input as make_input(["baseline", "kind"], [kind], "apply")
	subject.gate == "Deny" with input as make_input(["baseline", "kind"], [deny_kind], "apply")
}

test_destroy_requests_approval if {
	subject.gate == "RequireApproval" with input as make_input(["baseline", "kind"], [destroy_kind], "destroy")
}

test_noop_requires_valid_profile if {
	i := object.union(make_input(["baseline", "kind"], [], "apply"), {"exitCode": 0})
	subject.gate == "NoChanges" with input as i
}
