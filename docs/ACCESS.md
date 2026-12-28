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

Each ordinary read fixes a time and a verified collection generation.
SQLite resolves the exact grant and selects eligible records, matching the
original revision and the statement. A concurrent change takes effect on
the next call. A key, session or previous response grants no continuing access.

## External permissions

For externally managed cases, supply both checks on every `Knowledge`
instance. The trusted application must use one consistent authority snapshot.

- `guard(actor, domain, customer, source, revision)` checks the caller's
  right to the original. It applies to case records, dependent notes and
  preparation and approval of a release.
- `current(source, revision)` checks whether the revision remains valid. It
  applies even to released lessons. It must not grant access to the original.

For multiple sources use one `External` instance for both checks and any
[learning permission](LEARNING.md) check. Its provider returns a fresh
`frozenset` of allowed argument tuples once per call. Obtain the entire set
atomically. For example, the following fictional policy allows one reader to
use a particular original and confirms a second original for released lessons.

```python
from craft_knowledge.core import Knowledge
from craft_knowledge.selection import External
from craft_knowledge.store import Store

def decisions():
    return frozenset({
        ("guide", "first"),
        ("manual", "second"),
        ("reader", "maintenance", "north", "guide", "first"),
    })

rights = External(decisions)
client = Knowledge(Store(), guard=rights, current=rights)
```

Simple Boolean callbacks are for a single source revision only. Only literal
`True` permits use. Omit checks only when the local store itself is the
authority. Providers run during admission and must be fast, read-only and
independent of the locked store. Never supply a sequence of live checks that
can mix decisions from different times.

The CRAFT adapter uses a separate single-use binding for its SQL request.
It marks the knowledge identity and generation before application admission,
confirms both before selection and uses the SQL cutoff throughout. A mismatch
rejects the request. The adapter can check a separately approved release's
origin without granting case access. Only the trusted adapter may construct
this binding. Delivery restrictions and physical source integrity still apply.

### Bounded delivery

For applications that need to hold the knowledge decision through output,
capture `store.basis()` before application admission. Construct the
request-specific `Knowledge` with that basis, the admission cutoff and the
usual source checks. Use `prepare_search` or `prepare_open` with the same
arguments as `search` or `open`.

Under the application's final authority and source protections, call
`prepared.deliver(write, clock=live_clock, max_duration=seconds)`. Use a
live clock in the same time domain as admission. The handoff compares the
store identity, generation and issuer against the witnessed snapshot and
requires the entire declared duration to fit before the earliest finite
deadline among the selected claims and their sources. The callback receives
the usual search list or lookup dictionary. It must complete its synchronous
handoff within the supplied positive duration. A prepared result allows one
delivery attempt. Retry by admitting a fresh request.

The trusted application takes its authority and catalog locks before the
knowledge store and witness. The callback must avoid reopening these stores,
waiting for a writer or deferring output until after it returns. Keep source
integrity checks and protection against file replacement in the application.
If the store or witness is busy, delivery fails before calling the writer.
Trusted adapters with their own selection and deadline checks can use
`with store.pin_read(expected_basis):` to hold just the witnessed revision.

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
Items already expired at admission are excluded. Crossing a deadline during a
read leaves its response intact. Call `Knowledge.purge()` to remove
expired items and linked data from the current store.

The optional trusted `on_expiry` callback reports selected finite deadlines.
Keep these values private and discard them with the request. For a check
before delivery, use the bounded delivery methods above. Ordinary reads
preserve their admission snapshot, including when a deadline passes during
the read.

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
