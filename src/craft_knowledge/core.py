"""Scope-bound knowledge, reviewed releases and declarative lookup skills."""

import math
import time
import unicodedata
from uuid import uuid4


_ACTIONS = frozenset("read write derive share approve audit list inspect run".split())


def _require(condition):
    if not condition:
        raise PermissionError("Unavailable")


def _label(value):
    return isinstance(value, str) and value.strip() == value and bool(value)


def _markers(values):
    _require(isinstance(values, (tuple, list)) and all(_label(s) and _compact(s) for s in values))
    return list(values)


def _scope(domain, customer):
    _require(_label(domain) and _label(customer) and "*" not in (domain, customer))
    return [domain, customer]


def _check(db, actor, scope, *actions):
    _require(_label(actor))
    grants = db.get("grants", {}).get(actor, {}).get(scope[0], {}).get(scope[1], ())
    _require(all(action in grants for action in actions))


def _allow(callback, *args):
    if callback is None:
        return
    try:
        allowed = callback(*args) is True
    except Exception:
        allowed = False
    _require(allowed)


def _compact(text):
    # Match marked terms even across punctuation, spacing and compatibility forms.
    return "".join(c for c in unicodedata.normalize("NFKD", text).casefold() if c.isalnum())


def _screen(origin, text):
    """Conservative pilot checks. Passing does not establish anonymity."""
    _require(_label(text))
    normalized = unicodedata.normalize("NFKC", text)
    if any(c.isnumeric() or c in "@:/\\#" or unicodedata.category(c).startswith("C")
           for c in normalized):
        raise ValueError("Check identifying details")
    protected = [origin["text"], *origin["sensitive"]]
    protected.extend(v for v in (origin["source"], origin["scope"][1])
                     if len(_compact(v)) >= 3)
    clean = _compact(text)
    if not clean or any(_compact(term) in clean for term in protected):
        raise ValueError("Check identifying details")


def _record(db, key):
    _require(_label(key))
    record = db.get("claims", {}).get(key)
    _require(record is not None)
    return record


def _insert(db, data):
    key = uuid4().hex
    db.setdefault("claims", {})[key] = data
    return key


def _invalidate(db, affected, status):
    for key in affected:
        db["claims"][key]["status"] = status
    for skill in db.get("skills", {}).values():
        if skill["claim"] in affected:
            skill["active"] = False


def _erase(db, key):
    removed = {key} | {k for k, c in db["claims"].items() if c.get("parent") == key}
    for item in removed:
        del db["claims"][item]
    db["skills"] = {k: v for k, v in db.get("skills", {}).items()
                    if v["claim"] not in removed}
    return removed


class Knowledge:
    """Trusted application calls supply the authenticated actor and explicit context."""

    def __init__(self, store, guard=None, current=None, *, clock=time.time, on_expiry=None):
        self.store = store
        self.guard = guard
        self.current = current
        self.clock = clock
        self.on_expiry = on_expiry

    def _valid(self, deadline):
        return deadline is None or (type(deadline) in (float, int)
                                    and math.isfinite(deadline) and self.clock() < deadline)

    def _write(self, operation):
        return self.store.update(lambda state: operation(state.setdefault("core", {})))

    def _read(self, operation):
        # A guard may consult another store. Discard output if local policy or
        # content changed, even if a revoked permission was subsequently restored.
        generation = self.store.generation()
        db = self.store.read().get("core", {})
        deadlines = []

        def include(row):
            # Only selected results count. A source referenced directly counts once.
            if "parent" in row:
                origin = _record(db, row["parent"])
                if origin.get("expires") is not None:
                    deadlines.append(origin["expires"])
            if row.get("expires") is not None:
                deadlines.append(row["expires"])

        result = operation(db, include)
        _require(generation == self.store.generation())
        if deadlines:
            earliest = min(deadlines)
            if self.on_expiry is not None:
                _require(self._valid(earliest))
                for deadline in deadlines:
                    self.on_expiry(deadline)
                _require(generation == self.store.generation())
            # Time can cross the boundary even when the store has not changed.
            _require(self._valid(earliest))
        return result

    def grant(self, actor, domain, customer, *actions):
        """Operator only. Replace the exact grant, with no inheritance."""
        _require(_label(actor) and set(actions) <= _ACTIONS)
        _scope(domain, customer)

        def change(db):
            grants = db.setdefault("grants", {}).setdefault(actor, {}).setdefault(domain, {})
            lost = set(grants.get(customer, ())) - set(actions)
            grants[customer] = sorted(set(actions))
            if not lost.intersection({"read", "derive", "share"}):
                return
            affected = set()
            for key, row in db.get("claims", {}).items():
                if row["owner"] != actor or "parent" not in row:
                    continue
                origin = _record(db, row["parent"])
                if origin["scope"] != [domain, customer]:
                    continue
                if row["status"] == "pending" or (
                        row["kind"] == "note" and row["status"] == "active"
                        and (not row["private"] or lost.intersection({"read", "derive"}))):
                    affected.add(key)
            _invalidate(db, affected, "review")

        self._write(change)

    def require_pair(self, domain, customer, enabled=True):
        """Operator only. Require a second person for future target approvals."""
        _scope(domain, customer)
        _require(type(enabled) is bool)

        def change(db):
            db.setdefault("pairs", {}).setdefault(domain, {})[customer] = enabled

        self._write(change)

    def _source(self, db, actor, origin, *actions):
        _require(origin["kind"] == "source" and origin["status"] == "active")
        _require(self._valid(origin.get("expires")))
        _require(not origin["private"] or origin["owner"] == actor)
        _check(db, actor, origin["scope"], "read", *actions)
        _allow(self.current, origin["source"], origin["revision"])
        _allow(self.guard, actor, *origin["scope"], origin["source"], origin["revision"])

    def _visible(self, db, actor, scope, key):
        _check(db, actor, scope, "read")
        row = _record(db, key)
        _require(row["scope"] == scope and row["status"] == "active")
        _require(not row["private"] or row["owner"] == actor)
        origin = _record(db, row.get("parent", key))
        _require(origin["status"] == "active" and origin["revision"] == row["revision"])
        _require(self._valid(origin.get("expires")) and self._valid(row.get("expires")))
        if row["kind"] == "release":
            # A separately released statement does not confer source access.
            _allow(self.current, origin["source"], row["revision"])
        else:
            self._source(db, actor, origin)
        return row

    def add(self, actor, domain, customer, text, *, source, revision, private=True, sensitive=(),
            expires=None):
        scope = _scope(domain, customer)
        _require(_label(source) and _label(text) and _label(revision) and type(private) is bool)

        def create(db):
            row = dict(kind="source", owner=actor, scope=scope, text=text, status="active",
                       source=source, revision=revision, private=private, sensitive=_markers(sensitive),
                       expires=expires)
            self._source(db, actor, row, "write")
            if not private:
                _check(db, actor, scope, "share")
            return _insert(db, row)

        return self._write(create)

    def depend(self, actor, key, text, *, private=True):
        """A same-scope note that always depends on current access to the case."""
        _require(_label(text) and type(private) is bool)

        def create(db):
            origin = _record(db, key)
            self._source(db, actor, origin, "derive", "write")
            if not private:
                _check(db, actor, origin["scope"], "share")
                _require(not origin["private"])
            return _insert(db, dict(kind="note", parent=key, revision=origin["revision"],
                                    text=text, owner=actor, scope=origin["scope"],
                                    status="active", private=private))

        return self._write(create)

    def propose(self, actor, key, domain, customer, text):
        return self._write(lambda db: self._propose(db, actor, key, domain, customer, text))

    def _propose(self, db, actor, key, domain, customer, text):
        scope = _scope(domain, customer)
        origin = _record(db, key)
        self._source(db, actor, origin, "derive", "share")
        _screen(origin, text)
        return _insert(db, dict(kind="release", parent=key, revision=origin["revision"],
                                text=text, owner=actor, scope=scope,
                                status="pending", private=False))

    def _reviewable(self, db, actor, key):
        row = _record(db, key)
        _require(row["kind"] == "release" and row["status"] == "pending")
        _check(db, actor, row["scope"], "approve")
        origin = _record(db, row["parent"])
        self._source(db, actor, origin, "share")
        _require(origin["revision"] == row["revision"])
        return row, origin

    def review(self, actor, key):
        def show(db, _):
            row, origin = self._reviewable(db, actor, key)
            return dict(text=row["text"], original=origin["text"], target=list(row["scope"]),
                        revision=row["revision"])

        return self._read(show)

    def approve(self, actor, key, *, reviewed, expires=None):
        """A human must confirm the exact immutable proposal after review."""
        _require(reviewed is True)

        def release(db):
            row, origin = self._reviewable(db, actor, key)
            self._source(db, row["owner"], origin, "derive", "share")
            domain, customer = row["scope"]
            if db.get("pairs", {}).get(domain, {}).get(customer):
                _require(actor != row["owner"])
            _screen(origin, row["text"])
            _require(self._valid(expires))
            row.update(status="active", reviewer=actor, expires=expires)
            return key

        return self._write(release)

    def trace(self, actor, key):
        """Source-side provenance only. Never include it in the target projection."""
        def show(db, _):
            row = _record(db, key)
            origin = _record(db, row.get("parent", key))
            self._source(db, actor, origin, "audit")
            _require(not row["private"] or actor == row["owner"])
            return dict(source=origin["source"], revision=row["revision"], owner=row["owner"],
                        reviewer=row.get("reviewer"), status=row["status"], kind=row["kind"])

        return self._read(show)

    def correct(self, actor, key, text, *, revision, sensitive=()):
        """Replace the source statement. Reuse requires a fresh review."""
        _require(_label(text) and _label(revision))

        def replace(db):
            row = _record(db, key)
            previous = [*row.get("previous", []), row["revision"]]
            _require(row["owner"] == actor and revision not in previous)
            updated = dict(row, revision=revision, previous=previous, text=text,
                           sensitive=sorted(set(row.get("sensitive", ())).union(_markers(sensitive))))
            self._source(db, actor, updated, "write")
            if not updated["private"]:
                _check(db, actor, updated["scope"], "share")
            affected = {k for k, item in db["claims"].items()
                        if item.get("parent") == key and item["status"] != "withdrawn"}
            _invalidate(db, affected | {key}, "review")
            db["claims"][key] = updated

        self._write(replace)

    def withdraw(self, actor, key):
        def revoke(db):
            row = _record(db, key)
            if row["kind"] == "release":
                _check(db, actor, row["scope"], "approve")
            else:
                _require(row["owner"] == actor)
                _check(db, actor, row["scope"], "write")
            affected = {k for k, item in db["claims"].items() if item.get("parent") == key}
            _invalidate(db, affected | {key}, "withdrawn")

        self._write(revoke)

    def forget(self, actor, key):
        """Erase a record and its dependent releases, drafts and skills."""
        from .learning import _forget_claims

        def erase(state):
            db = state.get("core", {})
            row = _record(db, key)
            if row["kind"] == "release":
                _check(db, actor, row["scope"], "approve")
            else:
                _require(row["owner"] == actor)
                _check(db, actor, row["scope"], "write")
            _forget_claims(state, _erase(db, key))

        self.store.update(erase)

    def purge(self):
        """Operator maintenance. Remove expired records, skills and linked observations."""
        from .learning import _forget_claims

        def prune(state):
            db = state.get("core", {})
            claims = db.get("claims", {})
            for key, row in list(claims.items()):
                if key in claims and not self._valid(row.get("expires")):
                    _forget_claims(state, _erase(db, key))

        self.store.update(prune)

    def open(self, actor, domain, customer, key):
        scope = _scope(domain, customer)

        def show(db, include):
            row = self._visible(db, actor, scope, key)
            include(row)
            return dict(key=key, text=row["text"])

        return self._read(show)

    def search(self, actor, domain, customer, query):
        scope = _scope(domain, customer)
        _require(_label(query))

        def find(db, include):
            _check(db, actor, scope, "read")
            results = []
            for key in db.get("claims", {}):
                try:
                    row = self._visible(db, actor, scope, key)
                except PermissionError:
                    continue
                if query.casefold() in row["text"].casefold():
                    include(row)
                    results.append(dict(key=key, text=row["text"]))
            return results

        return self._read(find)

    def add_skill(self, actor, key, name, *, confidential=False):
        """Create an immutable lookup definition with a new version identifier."""
        _require(_label(name) and type(confidential) is bool)

        def create(db):
            scope = _record(db, key)["scope"]
            _check(db, actor, scope, "write")
            self._visible(db, actor, scope, key)
            skill = uuid4().hex
            db.setdefault("skills", {})[skill] = dict(name=name, claim=key, active=True,
                                                      confidential=confidential)
            return skill

        return self._write(create)

    def _lookup(self, db, actor, scope, key, action):
        _check(db, actor, scope, action)
        _require(_label(key))
        skill = db.get("skills", {}).get(key)
        _require(skill and skill["active"])
        claim = self._visible(db, actor, scope, skill["claim"])
        return skill, claim

    def skills(self, actor, domain, customer):
        scope = _scope(domain, customer)

        def menu(db, include):
            _check(db, actor, scope, "list", "read")
            results = []
            for key in db.get("skills", {}):
                try:
                    skill, claim = self._lookup(db, actor, scope, key, "list")
                except PermissionError:
                    continue
                include(claim)
                label = "Restricted lookup" if skill["confidential"] else skill["name"]
                results.append(dict(key=key, name=label))
            return results

        return self._read(menu)

    def skill(self, actor, domain, customer, key):
        scope = _scope(domain, customer)

        def inspect(db, include):
            skill, claim = self._lookup(db, actor, scope, key, "inspect")
            _require(not skill["confidential"])
            include(claim)
            return dict(key=key, name=skill["name"], claim=skill["claim"])

        return self._read(inspect)

    def run_skill(self, actor, domain, customer, key):
        scope = _scope(domain, customer)

        def run(db, include):
            _, claim = self._lookup(db, actor, scope, key, "run")
            include(claim)
            return dict(key=key, text=claim["text"])

        return self._read(run)
