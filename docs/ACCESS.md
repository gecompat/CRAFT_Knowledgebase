# Share a lesson across two workshops

The repair team can read a case file. The safety team should see only a
reviewed lesson. Each permission is specific to one actor, domain, customer
and action. There is no wildcard, inferred membership or default customer.

The following in-memory example uses the [local package](../README.md) and
fictional records. It runs inside a trusted application. Keep the store,
policy controls and methods that accept actor IDs away from untrusted clients.

```python
from craft_knowledge.core import Knowledge
from craft_knowledge.store import Store

kb = Knowledge(Store())
repair = ("repair", "alpine")
safety = ("safety", "valley")
kb.grant("author", *repair, "read", "write", "derive", "share")
kb.grant("reviewer", *repair, "read", "audit", "share")
kb.grant("reviewer", *safety, "approve")
kb.grant("reader", *safety, "read")
kb.require_pair(*safety)

case = kb.add("author", *repair, "The frost valve on the lime chassis failed.",
              source="maintenance", revision="v1", private=False,
              sensitive=["lime chassis"])
draft = kb.propose("author", case, *safety,
                   "Check the valve model before applying frost instructions.")
assert kb.search("reader", *safety, "valve") == []
details = kb.review("reviewer", draft)
assert details["target"] == list(safety)

# In a real workflow a person must review the original, proposal and audience.
kb.approve("reviewer", draft, reviewed=True)
print(kb.open("reader", *safety, draft)["text"])
kb.withdraw("reviewer", draft)
assert kb.search("reader", *safety, "valve") == []
```

The program prints the approved instruction once. A direct lookup of the
withdrawn lesson or original case by the safety reader raises the same
`PermissionError` as a missing ID.

## Trust boundary

The caller authenticates the user, resolves the current context and enforces
the application policy. Only an authorized operator may call `grant` or
`require_pair`. A grant replaces the entire set of actions in that context.
An empty grant revokes all actions there. Treat the store, its snapshots and
source-side review data as confidential. Never send these objects to clients.

For externally managed cases, pass both callbacks to every `Knowledge`
instance. Only the literal Boolean `True` permits access.

- `guard(actor, domain, customer, source, revision)` checks the caller's live
  right to the original. It applies to case records, dependent notes and
  preparation and approval of a release.
- `current(source, revision)` checks whether the revision remains valid. It
  applies even to released lessons. It must not grant access to the original.

Omitting the callbacks is appropriate only where the store itself is the
authority, as in this synthetic example. Supply stable source IDs and
revision strings. A callback failure denies use. Local reads discard the
result if the store generation changes during processing. The application
must recheck live sessions, permissions and external revisions before delivery.
Changes across independent authorities are not a single transaction.

## Review and withdrawal

- `add` requires read and write access. Only the owner sees a private record.
  Setting `private=False` also requires share permission. A dependent note
  created with `depend` requires derive permission and remains in the source
  context. The same privacy rules apply.
- `propose` requires read, derive and share permissions on the original.
  A proposal has no effect on access in the target context. A reviewer
  needs read and share permissions on the original and approve permission
  in the target. For a private original only the owner can review it, so
  a mandatory second reviewer prevents release until an appropriately
  scoped review source exists.
- Check identifying details before approval. The pilot screens for marked
  sensitive phrases, copies of the original, longer source and customer
  labels, numbers and some contact or locator patterns. It cannot reliably
  detect paraphrases, names or identifying combinations of rare facts.
  Human review must cover these risks. Never pass `reviewed=True` on
  behalf of an automatic workflow.
- `trace` requires read and audit rights on the original. Target readers get
  only opaque identifiers and approved text. Removing original access alone
  does not cancel a separately approved lesson.
- `correct` requires the original owner, a new revision and current write
  and read permissions. Dependent records are blocked for review and old
  lookups are disabled. Releasing a correction requires a new proposal and
  approval. Previously used revisions cannot be reinstated by correcting
  the same record.
- A target approver can `withdraw` a release. The source owner with write
  access can withdraw the source and all of its dependents. `forget`
  removes the selected record, dependent records and associated skills
  from the active store and clears linked learning data. Protect and
  expire backups separately. No operation recalls copies already delivered.

## Expiration

The optional `expires` argument to `add` or `approve` is a UTC Unix timestamp
in seconds. The earlier deadline of the original and the release limits access.
Expired items are excluded at lookup. If any selected item expires during a
read, the complete result is withheld. Call `Knowledge.purge()` to remove
expired items and linked data from the current store.

An application that performs additional checks before delivery can create a
request-local `Knowledge` instance with `on_expiry=deadlines.append`, using
an empty list for each request. Statement and skill reads report each selected
source and release deadline to this trusted callback. Permanent and unmatched
items contribute no deadlines. Check the earliest reported deadline again
before delivery. Keep these values private and discard them with the request.

## Skills

`add_skill` requires write and read permissions and creates an immutable,
version-specific reference to an accessible claim. The trusted application
selects the public menu name. The only supported action is a server-side
lookup of the approved content. Skill input never runs as code.

Listing, inspecting and running require the distinct actions `list`,
`inspect` and `run` in addition to current read access. Confidential
definitions have a generic menu label and cannot be inspected. Execution
returns the skill version ID and permitted result. Correction, withdrawal
and deletion invalidate the old link even for callers holding its ID.
