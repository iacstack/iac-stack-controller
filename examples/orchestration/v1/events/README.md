# Check-only event bridge

Run the integration tests from the parent directory with `python3 -B -m unittest -v test_integrations`. They use local doubles, two queue distributions and a disposable database. No event bus is needed.

Use one private database per environment. Inject a CheckClient with a scoped transport and authorization callback. The installation verifies the sender and passes the authenticated principal to Worker.receive. The routing table is keyed by principal, source and targetKey. Each entry freezes destination, namespace, name, stack UID, integrationHash, environment and, for EventBridge envelopes, busAccount and region. Do not derive authorization or the destination from the payload. Subscribe only to configuration.changed with detail version v1. The direct envelope has source, version, eventId, occurredAt, targetKey and eventType. Express time in UTC.

Acknowledge intake only after the inbox commit. Repeatedly call pump with a current UTC clock. The target must be an active Continuous stack with a compatible checker. Admission rechecks authorization, scope and the observed generation. Only get stack, create check and get check are needed. A reservation survives restart. Recovery reads the same name and compares the full spec and UID. A request receipt proves creation. Inspect the confirmed check outcome separately.

The retries after 1, 2 and 4 seconds cover transient unavailability, rate limiting and unknown delivery. Resolve dead entries using the private source record and request identity. Do not replay an ambiguous reservation. Retain deduplication data through the source replay horizon. The local limit is independent of controller admission. Protect and expire the database according to local policy.
