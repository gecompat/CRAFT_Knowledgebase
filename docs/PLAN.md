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

## Semantic knowledge and controlled learning

Plan for entities and relationships that retain source revision, time validity, uncertainty and access rules. Entity resolution should distinguish synonyms, competing identities and uncertain matches. A shared term or relationship must not disclose a protected entity through search, stored context or an exported result. Graph-based retrieval and schema or storage choices need separate evidence and approval.

Plan to describe structured data in terms a person can use. Tables, columns, relationships, measures, queries and documented procedures need provenance, permitted uses and the meaning of their results. The CRAFT platform owns source access and action authorization. The semantic description grants no database access or authority to run a procedure.

In early work, establish scoped source access, separate derivation and release grants, revocation and dependable evidence. Then assess private suggestions and reviewed sharing. Adaptive ranking and automatic changes to skills, tools or workflows need a later, separately assessed stage with quality checks, budget limits and rollback. A change to a source, conflicting evidence or a deadline may qualify for a CRAFT notification only within the configured observation scope. Its result remains subject to access checks when delivered and reopened.

Working context from another client can refer to permitted project knowledge through CRAFT. Keep temporary working context, project memory and accepted knowledge distinct. Across independently operated installations, share or search only explicitly permitted material under each installation's identity, trust and access policy. This is separate from sharing compute resources inside one installation.

## Optional knowledge integrations

Knowledgebase owns the review, release and withdrawal of the lessons it manages. The system responsible for a source remains authoritative for its original, revision, source metadata and source permissions. Keep a stable source reference, provenance and revision with each derived statement. Resolve accessible external originals at their source. When CRAFT accepts an original and no reliable external copy remains, retention belongs to the responsible CRAFT source module.

Prefer the smallest suitable integration. A library, an existing service or a connected knowledge application can supply a defined retrieval or processing function with replaceable providers. The local Knowledgebase workflow can operate without an additional application. Check the interfaces, license terms, operating costs and treatment of protected inputs and results before choosing a provider.

An external application may consume Knowledgebase lookup or reviewed lessons through an authorized CRAFT interface. Apply current identity, scope, source validity and release checks on every request. Scope grants by operation and direction. Reading a source, deriving a lesson and releasing it each require their own permission. Writing back to an external system or importing a change into Knowledgebase requires a separately authorized operation in the receiving system. Follow the [review and withdrawal rules](ACCESS.md#review-and-withdrawal) and control how external consumers handle changes and withdrawals. Verify conflict and retry handling before enabling writes in both directions. These are design requirements for future integrations.
