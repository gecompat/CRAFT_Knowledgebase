"""Private, scope-bound learning. No publication, model or external search client."""

from copy import deepcopy
from dataclasses import astuple, dataclass
from hashlib import sha256
import json
import time
from unicodedata import normalize
from uuid import uuid4

from .selection import Bound, InconsistentAccess, capture, learning_state


def _text(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("A nonempty string is required")
    return value


def _canonical(value):
    return " ".join(normalize("NFKC", value).casefold().split())


def _digest(*values):
    return sha256(json.dumps(values, separators=(",", ":")).encode()).hexdigest()


@dataclass(frozen=True)
class Scope:
    """An exact application-issued learning grant selector. No wildcards."""

    actor: str
    domain: str
    customer: str
    purpose: str
    data_class: str

    def __post_init__(self):
        for value in astuple(self):
            if _text(value) != value.strip() or value == "*":
                raise ValueError("Invalid scope")

    @property
    def key(self):
        return _digest(*astuple(self))


_DAYS = {"recording": 30, "proposal": 90, "diagnostic": 30, "resource": 180}
_OUTCOMES = {"hit", "missing", "denied", "ocr_error", "search_error",
             "ignored_evidence", "unsupported_answer"}
_KINDS = {"statement", "gap", "failure", "success", "exception", "rule"}
_CLAIMS = {"statement", "rule", "exception"}


def _expire(bucket, now):
    days = bucket["policy"]["days"]
    bucket["logs"] = [log for log in bucket["logs"]
                      if now < log["at"] + days[log["kind"]] * 86400]
    for key, item in list(bucket["items"].items()):
        if not item["retained"] and (
                now >= item["at"] + days["proposal"] * 86400):
            _remove(bucket, key)


def _remove(bucket, key, db=None):
    """Erase content, suppress replay, and sever references to the forgotten item."""
    item = bucket["items"].pop(key)
    if item.get("releases"):
        from .core import _erase
        for release in item["releases"]:
            if release in db["claims"]:
                _erase(db, release)
    bucket["blocked"][_digest(item["kind"], _canonical(item["text"]))] = True
    bucket["logs"] = [log for log in bucket["logs"] if log.get("event") not in item["events"]]
    for other in bucket["items"].values():
        if key in other["related"]:
            other["related"].remove(key)


def _forget_claims(state, removed):
    """Run inside the source deletion transaction, including inactive scopes."""
    for bucket in state.get("learning", {}).values():
        if not bucket.get("linked"):
            continue
        for key, item in list(bucket["items"].items()):
            if removed.intersection(item["origins"]):
                _remove(bucket, key, state["core"])
            else:
                item["releases"] = [ref for ref in item["releases"] if ref not in removed]
        bucket["logs"] = [entry for entry in bucket["logs"] if entry.get("origin") not in removed]


def _suspend(state, item, status):
    item["status"] = status
    if item.get("releases"):
        from .core import _invalidate
        db = state["core"]
        keys = {key for key in item["releases"] if key in db["claims"]
                and db["claims"][key]["status"] != "withdrawn"}
        _invalidate(db, keys, "review")


class Learning:
    """Trusted application API. Provide current authorization for each source revision."""

    def __init__(self, store, *, clock=None, permitted=None, knowledge=None):
        if knowledge is not None and (knowledge.store is not store or knowledge.basis is not None):
            raise ValueError("A common store and independent learning admission are required")
        self.store = store
        self.clock = clock if clock is not None else (knowledge.clock if knowledge else time.time)
        self.permitted = permitted
        self.knowledge = knowledge

    @staticmethod
    def _bind(data, now):
        state = Bound(data, now)
        if "core" in state:
            state["core"] = Bound(state["core"], now)
        return state

    def _update(self, operation):
        def execute(data):
            now, allowed = capture(self.clock, self.knowledge, self.permitted)
            state = self._bind(data, now)
            state.external = allowed
            if "core" in state:
                state["core"].external = allowed
            result = operation(state)
            data.update(state)
            return result
        return self.store.update(execute)

    def configure(self, scope, *, mode="assisted", recording=False, research="strict",
                  days=None):
        """Install an exact policy after the application has authorized this use."""
        if mode not in {"manual", "assisted", "automatic"} or type(recording) is not bool:
            raise ValueError("Invalid learning policy")
        if research not in {"strict", "knowledge_first", "open"}:
            raise ValueError("Invalid research mode")
        retention = {**_DAYS, **({} if days is None else days)}
        if retention.keys() != _DAYS.keys() or any(
                type(n) is not int or n < 1 for n in retention.values()):
            raise ValueError("Invalid retention")
        policy = dict(mode=mode, recording=recording, research=research, days=retention,
                      enabled=True)

        def install(state):
            bucket = state.setdefault("learning", {}).setdefault(scope.key, {
                "linked": self.knowledge is not None, "policy": policy, "items": {},
                "blocked": {}, "seen": {}, "logs": []})
            if bucket["linked"] != (self.knowledge is not None):
                raise PermissionError("Incompatible learning scope")
            now = state.now
            # Extending retention cannot bring back an already expired item.
            _expire(bucket, now)
            bucket["policy"] = policy
            _expire(bucket, now)

        self._update(install)

    def _bucket(self, state, scope):
        bucket = state.get("learning", {}).get(scope.key)
        if bucket is None or bucket["linked"] != (self.knowledge is not None):
            raise PermissionError("No learning scope")
        _expire(bucket, state.now)
        return bucket

    def _allowed(self, state, scope, origin, revision=None):
        try:
            if self.knowledge is not None:
                db = state["core"]
                row = db["claims"][origin]
                if row["scope"] != [scope.domain, scope.customer]:
                    return False
                if revision is not None and row["revision"] != revision:
                    return False
                self.knowledge._source(db, scope.actor, row, "derive")
            return state.allows(self.permitted, scope, origin)
        except InconsistentAccess:
            raise
        except Exception:
            return False

    def _visible(self, state, scope, item):
        return all(self._allowed(state, scope, source, rev)
                   for source, rev in item["origins"].items())

    def _checked_read(self, scope, project):
        (now, allowed), raw = self.store._at(
            lambda: capture(self.clock, self.knowledge, self.permitted))
        state = learning_state(raw, scope, self.knowledge is not None, now)
        state.external = allowed
        if "core" in state:
            state["core"].external = allowed
        return project(state, self._bucket(state, scope))

    def _item(self, state, bucket, scope, key):
        item = bucket["items"].get(key)
        if not item or not self._visible(state, scope, item):
            raise PermissionError("Unavailable")
        return item

    def stop(self, scope):
        """Stop new learning and reviews, preserving the separate recording setting."""
        def change(state):
            self._bucket(state, scope)["policy"]["enabled"] = False
        self._update(change)

    def purge(self):
        """Physically prune expired content in all scopes, including inactive ones."""
        def sweep(state):
            now = state.now
            for bucket in state.get("learning", {}).values():
                _expire(bucket, now)
        self._update(sweep)

    def record(self, scope, event, origin, content):
        """Record a permitted interaction independently of private learning."""
        event_id = _digest(scope.key, _text(event))
        _text(origin)
        _text(content)

        def capture(state):
            bucket = self._bucket(state, scope)
            if not bucket["policy"]["recording"] or not self._allowed(state, scope, origin):
                return False
            captured = bucket.setdefault("captured", {})
            if event_id in bucket["seen"] or event_id in captured:
                return False
            captured[event_id] = True
            bucket["logs"].append(dict(kind="recording", at=state.now, event=event_id,
                                       origin=origin, content=content))
            return True

        return self._update(capture)

    def observe(self, scope, event, origin, text, *, term="", kind="statement",
                explicit=False, replaces=None):
        """Receive a permitted derived lesson. The origin identifies the root revision."""
        event_id = _digest(scope.key, _text(event))
        _text(origin)
        if kind not in _KINDS or not isinstance(term, str) or type(explicit) is not bool:
            raise ValueError("Invalid observation")
        topic = _canonical(term)
        if (kind in {"gap", "exception"} or replaces is not None) and not topic:
            raise ValueError("A topic is required")
        claim = _canonical(_text(text))
        fingerprint = _digest(kind, claim)

        def add(state):
            bucket = self._bucket(state, scope)
            policy = bucket["policy"]
            if not policy["enabled"] or not self._allowed(state, scope, origin):
                return None
            if policy["mode"] == "manual" and not explicit:
                return None
            if event_id in bucket["seen"]:
                return None
            if fingerprint in bucket["blocked"]:
                bucket["seen"][event_id] = True
                return None
            items = bucket["items"]
            revision = state["core"]["claims"][origin]["revision"] if bucket["linked"] else None
            if replaces is not None:
                previous = self._item(state, bucket, scope, replaces)
                if previous["term"] != topic or previous["status"] == "superseded":
                    raise ValueError("Invalid correction")
                if _canonical(previous["text"]) == claim:
                    raise ValueError("Correction requires changed content")
            bucket["seen"][event_id] = True
            matches = [(key, old) for key, old in items.items()
                       if old["term"] == topic and old["status"] != "superseded"
                       and self._visible(state, scope, old)]
            # Resolve repeats before changing any other statement. Storage order
            # is unrelated to the user's review history.
            matches.sort(key=lambda pair: pair[1]["sequence"])
            for key, old in matches:
                if old["kind"] == kind and _canonical(old["text"]) == claim:
                    if replaces is not None:
                        raise ValueError("Review the existing alternative")
                    old["events"].append(event_id)
                    if origin not in old["origins"]:
                        old["origins"][origin] = revision
                        if old["status"] in {"accepted", "automatic"}:
                            _suspend(state, old, "pending")
                    return key
            related = []
            conflict = False
            if topic:
                for key, old in matches:
                    related.append(key)
                    if kind in _CLAIMS and old["kind"] in _CLAIMS:
                        conflict = True
                        _suspend(state, old, "conflict")
            if replaces is not None:
                _suspend(state, previous, "superseded")
            status = "automatic" if policy["mode"] == "automatic" else "pending"
            if kind == "gap":
                status = "gap"
            elif conflict or replaces is not None or kind == "exception":
                status = "conflict"
            key = uuid4().hex
            items[key] = dict(text=text, kind=kind, term=topic, origins={origin: revision},
                              releases=[],
                              sequence=len(bucket["seen"]),
                              retained=status == "automatic",
                              events=[event_id], status=status, at=state.now, related=related)
            return key

        return self._update(add)

    def review(self, scope, key, decision):
        if decision not in {"accept", "reject"}:
            raise ValueError("Invalid decision")

        def decide(state):
            bucket = self._bucket(state, scope)
            item = self._item(state, bucket, scope, key)
            if decision == "reject":
                _remove(bucket, key, state.get("core"))
                return
            if not bucket["policy"]["enabled"] or item["status"] in {"superseded", "gap"}:
                raise PermissionError("Cannot accept this item")
            item["status"] = "accepted"
            item["retained"] = True
            for other_key, other in bucket["items"].items():
                if key not in other["related"] and other_key not in item["related"]:
                    continue
                if not self._visible(state, scope, other):
                    continue
                if other["status"] == "gap" and item["kind"] == "statement":
                    other["status"] = "superseded"
                elif (other["status"] in {"accepted", "automatic"}
                      and item["kind"] in _CLAIMS and other["kind"] in _CLAIMS):
                    _suspend(state, other, "conflict")

        self._update(decide)

    def list(self, scope, *, term=None):
        """Private glossary and review queue. Never emit inaccessible references."""
        def project(state, bucket):
            permitted = ((key, item) for key, item in bucket["items"].items()
                         if self._visible(state, scope, item)
                         and (term is None or item["term"] == _canonical(term)))
            visible = dict(sorted(permitted, key=lambda pair: pair[1]["sequence"]))
            return [dict(key=key, text=item["text"], term=item["term"], kind=item["kind"],
                         status=item["status"], origins=list(item["origins"]),
                         related=[k for k in item["related"] if k in visible])
                    for key, item in visible.items()]

        return self._checked_read(scope, project)

    def approved(self, scope, key):
        """Only human-reviewed private text can be submitted to a separate sharing review."""
        def project(state, bucket):
            item = self._item(state, bucket, scope, key)
            if item["status"] != "accepted":
                raise PermissionError("Human review required")
            return item["text"]

        return self._checked_read(scope, project)

    def propose(self, scope, key, domain, customer):
        """Bind one reviewed abstraction to one current source for separate review."""
        def draft(state):
            bucket = self._bucket(state, scope)
            item = self._item(state, bucket, scope, key)
            if (self.knowledge is None or item["status"] != "accepted"
                    or len(item["origins"]) != 1 or item["kind"] != "statement"):
                raise PermissionError("A reviewed single-source statement is required")
            origin, = item["origins"]
            release = self.knowledge._propose(state["core"], scope.actor, origin,
                                              domain, customer, item["text"])
            item["releases"].append(release)
            return release

        return self._update(draft)

    def forget(self, scope, key):
        def erase(state):
            bucket = self._bucket(state, scope)
            if key in bucket["items"]:
                _remove(bucket, key, state.get("core"))
        self._update(erase)

    def forget_origin(self, scope, origin):
        """Conservatively remove even mixed-origin observations and their recordings."""
        def erase(state):
            bucket = self._bucket(state, scope)
            for key, item in list(bucket["items"].items()):
                if origin in item["origins"]:
                    _remove(bucket, key, state.get("core"))
            bucket["logs"] = [log for log in bucket["logs"] if log.get("origin") != origin]
        self._update(erase)

    def simulate(self, scope, profile, outcome, *, external_allowed=False, units=0):
        """Internal diagnosis. Never disclose a denied hit or initiate network access."""
        if outcome not in _OUTCOMES or type(units) is not int or units < 0:
            raise ValueError("Invalid search observation")
        profile_id = _digest(_text(profile))

        def log(state):
            bucket = self._bucket(state, scope)
            mode = bucket["policy"]["research"]
            now = state.now
            simulated = (external_allowed is True and
                         ((outcome == "missing" and mode != "strict") or
                          (outcome == "hit" and mode == "open")))
            bucket["logs"].extend([
                dict(kind="diagnostic", at=now, profile=profile_id, outcome=outcome,
                     simulated=simulated),
                dict(kind="resource", at=now, profile=profile_id, units=units)])
            return "internal" if outcome == "hit" else "unavailable"

        return self._update(log)

    def diagnostics(self, scope):
        """Restricted operator view. Never attach these results to user responses."""
        return self._checked_read(scope, lambda _, bucket: [
            deepcopy(log) for log in bucket["logs"] if log["kind"] != "recording"])
