# Controller metrics and optional traces

The existing metrics endpoint exposes fleet-level operational signals without adding
a Kubernetes watch or another API read on the reconciliation path:

- `iacstack_waiting_executions{kind="approval|workflow"}` counts current
  unsuspended executions in the persisted waiting phase. `approval` means
  that the managed approval gate is waiting for a usable human decision.
  Argo-native or otherwise unknown waits remain `workflow`.
- `time() - iacstack_oldest_wait_timestamp_seconds{kind="approval"}` shows the age
  of the oldest **observed waiting condition**, not the exact age of an Argo node.
  The timestamp is absent if none is known. Check
  `iacstack_resource_health_available` before interpreting the fleet gauges.
- `increase(iacstack_executions_total{phase="Failed"}[30m])` counts failed terminal
  attempts, including retries. It is not a count of distinct failed stacks.
- `iacstack_cron_reservation_delay_seconds` records the time from the eligible
  cron slot to the persisted attempt reservation, not time to start in Argo.
  It does not count missed/skipped slots, interval checks, or on-demand requests.
  This histogram is process-local; it is not an audit trail. Histograms and
  counters emit only after the status update succeeds.

These new series do not label stacks, Workflows, namespaces, or request IDs.
Existing per-stack metrics are unchanged; use them only where that cardinality
fits your monitoring budget. Scrape one elected controller for fleet counts
or deduplicate replica series at query time.
