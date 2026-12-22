package deploy
import rego.v1

# The platform supplies context; stack inputs cannot select the environment.
denied if { input.report.summary.rules_failed > 0 }
denied if { input.report.summary.rules_indeterminate > 0 }
needs_review if {
  some rc in input.plan.resource_changes
  rc.mode == "managed"
  some action in rc.change.actions
  action in {"update", "delete"}
}
needs_review if { input.context.environment != "development" }

decision := {"action":"Deny","reason":"Required ownership checks did not pass."} if {
  denied
} else := {"action":"RequireApproval","reason":"Review changes to existing configuration before apply."} if {
  needs_review
} else := {"action":"Allow","reason":"Owned configuration can be created in development."}
