package iacstack
import rego.v1

default decision := "Deny"
decision := "NoChanges" if {
  input.operation == "apply"
  input.plan_exit == 0
  input.mode in {"auto", "manual"}
}
decision := "RequireApproval" if {
  input.operation == "destroy"
  input.mode in {"auto", "manual"}
}
decision := "RequireApproval" if {
  input.operation == "apply"
  input.plan_exit == 2
  input.deletes == 0
  input.mode == "manual"
}
decision := "AutoApply" if {
  input.operation == "apply"
  input.plan_exit == 2
  input.deletes == 0
  input.mode == "auto"
}