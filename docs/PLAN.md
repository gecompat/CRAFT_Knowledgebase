# CRAFT Knowledgebase plan

## Current baseline

The local Python pilot supports private observations and suggestions, human review and the controlled release of source-linked lessons. The [access guide](ACCESS.md) shows that the recipient of a released lesson receives the approved text under a separate grant. The [learning guide](LEARNING.md) covers private review and source corrections. The [recovery exercise](RECOVERY.md) rejects stale collection state using an independent witness. Run the [workshop example](../README.md#try-it-locally) with synthetic data to see a shared lesson disappear after withdrawal.

## Planned work and evidence

| Proposed work | Evidence needed |
| --- | --- |
| Exercise the trusted caller contract across lookup, private learning and release review. | Synthetic cases show that two scopes stay isolated, that conflicting or withdrawn source revisions affect the next request, and that only a separately approved lesson is visible to its intended audience. |
| Extend reproducible recovery checks for supported local filesystems. | Separate Windows and Linux records cover interrupted writes, stale or missing witnesses and the continued absence of a withdrawn lesson after recovery. |
| Document how a deployment would protect the store, witness and exports. | A reviewed storage and recovery design identifies the operator's responsibilities and the evidence required before use with protected data. The current [recovery guide](RECOVERY.md#operating-limits) describes the pilot's storage limits. |

These items are proposals. Future integration, deployment and use with real records require separate approval and evidence.
