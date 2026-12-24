---
title: Event-driven and OnDemand
description: Translate external events into authenticated, deduplicated and governed OnDemand requests.
weight: 50
---

Infrastructure automation sometimes needs to respond to a change rather than wait for a periodic check. A webhook, an alert, another application or an event transport can signal an authorized operation, such as installing a monitoring agent on a newly available host. IaC Stack does not subscribe to the event source natively: an external adapter translates the event into a Kubernetes API request.

[![External events or alerts enter an authenticated adapter, which creates an IaCStackRunRequest against a declared OnDemand stack; the workflow validates the request and verifies the operation.]({{< site-asset "media/reference-architectures/08-event-driven.en.svg" >}})]({{< site-asset "media/reference-architectures/08-event-driven.en.svg" >}})

## How the architecture works

1. The platform registers a compatible authorization-enabled workflow and an OnDemand IaCStack with base inputs and explicit `allowedOverrides`. Its creation does not run the operation; it waits for a request.
2. A trusted adapter receives the event, authenticates its source, checks enrollment and the authorized target mapping, and rejects unknown or duplicate events. It chooses an approved stack, not an arbitrary workflow, command or credential supplied by the event.
3. The adapter submits an immutable namespaced `IaCStackRunRequest`, using a stable event-derived name and the stack's current name, UID, generation and exact revision annotation. Overrides are strings constrained by declared allowlists. Use strict field validation. If a retry hits an existing request, compare the immutable spec; the name alone does not prove identical input.
4. The controller validates and reserves the request when eligible. The trusted workflow independently validates the target, applies policy and approval where appropriate, obtains technical authorization and the attempt-bound claim before mutation, performs the operation, verifies the effect and reports the outcome. Request status reflects the particular attempt; a later request uses the original base inputs plus its own permitted overrides.

Scope the adapter’s Kubernetes identity to reading the mapped stack and creating requests in its namespace. It also needs to read the existing request to compare the spec on a duplicate. Keep approval and workflow execution under separate identities.

## Example repository boundaries

| Repository | Owner and contents |
| --- | --- |
| `event-integrations` | Integration team: webhook adapter, authentication, event mapping, deduplication and delivery retry policy. |
| `operations-workflows` | Platform/operations team: approved routine, target validation and verification. |
| `payments-operations` | Squad: versioned OnDemand stack declarations and allowed inputs by environment. |

PRs govern durable declarations; events create separate runtime records. Keep deduplication beyond Kubernetes request deletion in the adapter if needed. A request may expire or be rejected before any workflow starts. Keep credentials out of payloads and overrides. Make the operation idempotent so redelivery or a workflow retry is safe.

## Trade-offs

- **Advantage:** independently tracked operations for distinct event targets, without changing the persistent desired configuration.
- **Cost:** external authentication, delivery/retry discipline, deduplication, enrollment checks and observability remain your integration's responsibility.
- **When to simplify:** if an event only requests another check of an existing intent, use the continuous reconciliation-request slot rather than an individual parameterized OnDemand request.

## Go deeper

[Individual run-request contract]({{< relref "/docs/reference/run-requests" >}}) · [OnDemand Day 2]({{< relref "/docs/tutorials/ondemand-day2" >}}) · [Reconciliation triggers]({{< relref "/docs/tutorials/reconciliation-triggers" >}}) · [Keep workflows secure]({{< relref "/docs/tutorials/secure-workflows" >}}) · [Observability]({{< relref "/docs/operations/observability" >}})
