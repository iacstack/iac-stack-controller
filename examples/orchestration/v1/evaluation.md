# Evaluation protocol · 2026-12-25

No infrastructure runs in these fixtures. Record immutable versions, reviewer, environment, UTC times and redacted evidence before evaluating results. Load [measure.sql](measure.sql) into a new SQLite database. Keep one snapshot time. The tests use artificial seconds and nearest-rank quantiles. A missing denominator produces NULL. Include skipped samples and coverage gaps in the accompanying report.

## Handover and upgrade

Inventory each destination and its active readers and writers. Start with one engine and no portal or MCP. Record versions, CRD hashes, chart, CLI, runner, profile, admission and permissions. Save a sanitized comparison of legacy strings, typed inputs, queued requests, in-flight attempts, pending reviews, claims and closed receipts. Install compatible CRDs and readers first. Check preservation after each change. Upgrade one optional client at a time and repeat without it. Test valid and incompatible pairs, including old data after a controller restart. Disable incompatible writes and retain compatible readers. A lost receipt, ownership change or unknown effect stops transfer. Drain and repair forward. Never delete a CRD to roll back.

## Linux Web Server

The intended order is EC2 → agent health → Nginx ready → HTTP body verification. Only the first three need durable Continuous readiness. The final HTTP inspection returns its own receipt. A separate OnDemand task must remain Idle at registration. Keep inventory private. A dependency does not transport values.

Collect one ordered set per engine and incident. [linux_web.py](linux_web.py) checks a normalized sample with one logical receipt per step. The effect field counts provisioning and repair only. Readiness observations are separate from installation. Capture an opaque stable VM identity, unique step receipts, review proposal, final HTTP match and evidence of no second provisioning. A consistent sample alone cannot establish authenticity, causality, host health or the absence of missing events.

| Incident | Expected sequence after initial HTTP success |
|---|---|
| A | Timer detects drift in ReadOnly, target remains divergent, separate approved repair and claim, verify |
| B | One logical event after deduplication, reject proposal, new reviewed proposal and claim, verify |
| C | Block outside the window, recheck eligibility at opening, allow by policy and claim, verify |

Exercise manual review separately for C. Keep event and timer isolated before a concurrency trial. Preserve raw authorized receipts independently. A sample that omits them cannot qualify an engine.

## Capacity and adoption

For each tool, engine and placement, fix node sizes, worker count, payload size, retained requests, concurrency and resource budget. Compare dense namespaces with one per team. Record idle, warm-up and at least three independent trials at 100, 500, 1000 and 5000 stacks, plus a 10000 terminal request history. Capture 100 events spread and concentrated, then one over the limit. Distinguish translator intake from the controller queue. The local tests use 12 workers. No throughput claim follows.

Store request timings by profile and trial. Collect throughput, CPU, memory, storage, bytes, errors, throttling, conflicts, GET/LIST/WATCH and runner time per client. Record leader loss, election, attempt recovered, first safe decision and human investigation separately. Stop on duplicate risk or budget exhaustion. Compare receipt identity and effect before resuming.

For each of two new users separately measure installation, first migration and second offering, with an unassisted baseline. Record elapsed seconds, edits, assistance, repeats and maintainer interventions. Ask the user to predict first sync, identify the workflow, adapt a step and recover a failure. Repeat changed steps in a clean environment. Do not replace missing participants with fixture data.

## Review a receipt offline

The qualification.py script accepts a review type (transition, curve, platform, adoption or web) and a JSON file. [test_qualification.py](test_qualification.py) has synthetic input examples for all five types. Use anonymous identifiers and numeric seconds. A successful review means only that the supplied fields are consistent. Keep the source evidence and authorization separate.

- transition checks component inventory and digest per version, compatible readers and unchanged snapshots. Preserve a typed reader until typed records are gone.
- curve groups by engine, tool and placement. The configuration fingerprint must cover all fixed settings. Collect idle, warm-up and trial metrics independently. Retain raw timings for nearest-rank quantiles.
- platform compares reservation, workflow and claim around a leader change. Report cleanup and budget closure separately for each placement.
- web checks Payments, denied Orders, three immutable sources, a separate Idle procedure and three incident sequences with HTTP 200 plus body confirmation on the same inventory reference. A matching sample is insufficient to prove target enrollment or HTTP traffic.
- adoption checks six stage records for two distinct pseudonyms and requires the independent repeat.

A gap, incomplete sample or identity change must remain visible in the evaluation report. A new sample cannot replace a failed one.
