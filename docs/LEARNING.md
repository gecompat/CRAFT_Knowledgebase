# Review a private lesson

Use the trusted Python interface with synthetic material. The application authenticates
the caller and selects the exact actor, domain, customer, purpose and data class.
Only an authorized operator can configure a scope. Never forward a client-supplied
scope, origin, policy or review decision without independent authorization.

## Try a private suggestion

After installing the package, run this example in Python. It requires no network,
model or persistent store.

```python
from craft_knowledge.core import Knowledge
from craft_knowledge.learning import Learning, Scope
from craft_knowledge.store import Store

store = Store()
kb = Knowledge(store)
kb.grant("alex", "maintenance", "north", "read", "write", "derive", "share")
source = kb.add("alex", "maintenance", "north", "Frozen intake",
                source="manual", revision="v1")
lessons = Learning(store, knowledge=kb)
scope = Scope("alex", "maintenance", "north", "support", "fact")
lessons.configure(scope)
key = lessons.observe(scope, "visit-a", source, "Check the valve model", term="valve")
assert lessons.list(scope, term="VALVE")[0]["status"] == "pending"
lessons.review(scope, key, "accept")
assert lessons.approved(scope, key) == "Check the valve model"
draft = lessons.propose(scope, key, "operations", "south")
assert draft
```

The last step creates a pending draft. Follow the [access guide](ACCESS.md) for
the separate human release decision. A target reader cannot use this draft yet.

Keep both objects on the same store. Supply the actual source claim ID so learning
can check its revision, scope, read access and derivation rights. The application
can add a single-origin `permitted(scope, origin)` callback, which must return
exactly `True`. For multiple origins use the same
[`External` provider](ACCESS.md#external-permissions) for all external checks.
Include a `(scope, origin)` tuple for each allowed learning origin in its
immutable result. A standalone `Learning(store)` scope accepts only trusted
application-vetted inputs and cannot issue release proposals.

An observation, review, private lookup or proposal uses one time, one exact
learning scope and one set of source decisions. Changes during projection
apply on the next call. Every independently scheduled job obtains its own
decision when it starts, including after a retry or restart. A later lookup
checks the then-current revision and rights again. Review and publication
are separate actions. Run no model or network work inside a store callback.

## Choose a learning mode

Call `configure` only after a grant. It replaces the full policy for that exact
scope and enables learning. Omitted settings revert to their defaults.

| Mode | Result of an eligible observation |
| --- | --- |
| `manual` | Ignore it unless a person explicitly requests the entry with `explicit=True`. |
| `assisted` (default) | Create a private suggestion for review. |
| `automatic` | Keep an unambiguous entry privately. No automatic release or rule execution. |

Pass a stable event ID and a root source revision for each authorized observation.
Use the same root for repeated answers derived from one source. Only send a
permitted lesson to `observe`. Keep raw prompts and conversations out of the
lesson. No text extraction or model training runs in this interface.

- `list(scope, term=...)` returns the scoped glossary and related items. The
  application assigns a consistent term to related statements, questions and outcomes.
  Terms use normalized case and spaces. A term in another domain stays separate.
- A `gap` stays open until a matching statement is accepted. A `failure` and a later
  `success` remain separate, linked observations. Put the reason in the lesson.
  A `rule` is a private suggestion. An `exception` always requires review.
- Different claims about the same term trigger a conflict even across independent
  sources. Review is conservative. The module cannot detect semantic equivalence.
  A correction with `replaces=key` and the same term retains the old wording as
  superseded. No historical answer is rewritten.
- Identical observations for the same term and kind group by normalized text and
  preserve distinct roots. The number of observations never implies confirmation.
  An additional root requires fresh review. Only an accepted single-source
  statement may become a release proposal.
- `review(scope, key, "reject")` removes the suggestion. Event fingerprints and
  fingerprints of rejected or forgotten content prevent automatic replay in the
  same scope. They do not detect paraphrases. Protect these records as private data.

## Control recording, retention and deletion

Recording defaults to off. When explicitly enabled, call
`record(scope, event, origin, content)` before observing the lesson with the same
event ID. `stop(scope)` stops new learning and acceptance, preserves existing
knowledge and leaves the separate recording policy unchanged. To also disable
recording, install a policy with recording off before stopping.

| Retention key | Default days | Material |
| --- | ---: | --- |
| `recording` | 30 | Explicitly permitted interactions |
| `proposal` | 90 | Unaccepted suggestions, including unresolved questions |
| `diagnostic` | 30 | Outcome codes by profile |
| `resource` | 180 | Numeric resource counts by profile |

Pass overrides such as `days={"proposal": 14}` to `configure`. Reads filter expired
entries. The operator must call `purge()` regularly to remove expired data from
the current store, including inactive scopes. Accepted and automatically retained
items stay until explicitly removed. The pilot retains minimal replay markers
for the lifetime of the scope. Protect or dispose of old backups separately.

- Losing source access hides the private lesson. An independently approved
  release can remain available under its own grant.
- A correction or conflict suspends the affected release and lookup skills.
  Changing the source revision also invalidates the old private projection.
- `forget(scope, key)` erases a lesson, its linked recordings and its dependent
  releases and skills. `forget_origin(scope, origin)` includes mixed-origin lessons.
  Removing the source with `Knowledge.forget` removes its linked learning records
  across scopes in the same transaction. These operations cannot recall copies
  already delivered to other parties.

## Simulate research without sending data

`simulate(scope, profile, outcome, external_allowed=True)` evaluates a supplied
test outcome. It never submits a query. `strict` (default) only uses internal
hits. With explicit permission, `knowledge_first` simulates an external step
after a genuine miss. `open` also allows simulation after an internal hit.
Access denials never trigger fallback. All unsuccessful outcomes return
`unavailable`.

Keep `diagnostics(scope)` restricted to trusted operators. It distinguishes
missing material, denied access, OCR or search errors, ignored evidence and
unsupported answers. Exposing these distinctions to a reader could disclose
protected material.
