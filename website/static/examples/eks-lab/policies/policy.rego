package iacstack.aws_review

import rego.v1

default decision := "Deny"

bucket_types := {"aws_s3_bucket", "aws_s3_bucket_public_access_block"}

mutations := [change |
    some change in input.plan.resource_changes
    change.change.actions != ["no-op"]
    change.change.actions != ["read"]
]

unsafe_bucket if {
    some change in input.plan.resource_changes
    change.type in {"aws_s3_bucket_policy", "aws_s3_bucket_acl"}
    change.change.after != null
}

unsafe_bucket if {
    some change in input.plan.resource_changes
    change.type == "aws_s3_bucket_public_access_block"
    change.change.after != null
    some field in {"block_public_acls", "ignore_public_acls", "block_public_policy", "restrict_public_buckets"}
    object.get(change.change.after, field, false) != true
}

private_bucket_creation if {
    count(mutations) == 2
    every change in mutations {
        change.type in bucket_types
        change.change.actions == ["create"]
    }
    some bucket in mutations
    bucket.type == "aws_s3_bucket"
    some block in mutations
    block.type == "aws_s3_bucket_public_access_block"
    not unsafe_bucket
}

external_flow_log if {
    is_array(data.external_flow_logs)
    count(data.external_flow_logs) > 0
}

name_only(change) if {
    change.type == "aws_vpc"
    change.change.actions == ["update"]
    before := change.change.before
    after := change.change.after
    before.tags.Name != after.tags.Name
    object.remove(before, {"tags", "tags_all"}) == object.remove(after, {"tags", "tags_all"})
    object.remove(before.tags, {"Name"}) == object.remove(after.tags, {"Name"})
    object.remove(before.tags_all, {"Name"}) == object.remove(after.tags_all, {"Name"})
}

vpc_drift_name_only if {
    count(mutations) == 1
    name_only(mutations[0])
    count(input.plan.resource_drift) == 1
    name_only(input.plan.resource_drift[0])
    input.plan.resource_drift[0].address == mutations[0].address
    input.plan.resource_drift[0].change.before.tags.Name == mutations[0].change.after.tags.Name
    input.plan.resource_drift[0].change.after.tags.Name == mutations[0].change.before.tags.Name
}

decision := "AutoApply" if {
    input.scenario == "s3"
    input.operation == "apply"
    private_bucket_creation
}

decision := "AutoApply" if {
    input.scenario == "vpc"
    input.operation == "apply"
    not external_flow_log
    vpc_drift_name_only
}

decision := "RequireApproval" if {
    input.scenario == "vpc"
    input.operation == "apply"
    external_flow_log
}

decision := "RequireApproval" if {
    input.scenario == "vpc"
    input.operation == "apply"
    not external_flow_log
    count(mutations) > 0
    not vpc_drift_name_only
    every change in mutations {
        change.type in {"aws_vpc", "aws_flow_log"}
    }
}

decision := "RequireApproval" if {
    input.operation == "destroy"
    input.scenario in {"s3", "vpc"}
    count(mutations) > 0
    every change in mutations {
        change.change.actions == ["delete"]
    }
}

decision := "NoChanges" if {
    input.operation == "apply"
    input.scenario in {"s3", "vpc"}
    is_array(input.plan.resource_changes)
    count(mutations) == 0
    not unsafe_bucket
    not external_flow_log
}