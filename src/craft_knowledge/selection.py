"""SQLite admission over one authenticated pilot generation. No shared decisions."""

from contextlib import closing
import json
import math
import sqlite3
from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class External:
    """Trusted provider of all allowed argument tuples at one instant."""

    snapshot: Callable[[], frozenset]


class InconsistentAccess(PermissionError):
    """A live single-source check cannot authorize multiple origins."""


def capture(clock, knowledge=None, permitted=None):
    callbacks = [permitted]
    if knowledge is not None:
        callbacks.extend([knowledge.current, knowledge.guard, knowledge.released])
    providers = [f for f in callbacks if isinstance(f, External)]
    allowed = None
    if providers:
        if any(f is not None and f is not providers[0] for f in callbacks):
            raise InconsistentAccess("One authority required")
        allowed = providers[0].snapshot()
        if type(allowed) is not frozenset:
            raise InconsistentAccess("Immutable decisions required")
    return instant(clock()), allowed


def instant(value):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise PermissionError("Unavailable")
    return value


_GRANTS = """
    SELECT a.value
    FROM json_each(:state, '$.core.grants') actor
    JOIN json_each(actor.value) domain JOIN json_each(domain.value) customer
    JOIN json_each(customer.value) a
    WHERE actor.key=:actor AND domain.key=:domain AND customer.key=:customer
      AND customer.type='array' AND a.type='text'
"""

_SELECTION = """
    WITH claims AS (
        SELECT key, value AS data FROM json_each(:state, '$.core.claims')
    ), visible AS (
        SELECT c.key, c.data, o.data AS origin
        FROM claims c JOIN claims o
          ON o.key=coalesce(json_extract(c.data,'$.parent'), c.key)
        WHERE json_extract(c.data,'$.scope[0]')=:domain
          AND json_extract(c.data,'$.scope[1]')=:customer
          AND json_extract(c.data,'$.status')='active'
          AND (json_type(c.data,'$.private')='false' OR json_extract(c.data,'$.owner')=:actor)
          AND json_extract(o.data,'$.kind')='source'
          AND json_extract(o.data,'$.status')='active'
          AND json_extract(o.data,'$.revision')=json_extract(c.data,'$.revision')
          AND (json_extract(c.data,'$.expires') IS NULL OR
               (json_type(c.data,'$.expires') IN ('integer','real')
                AND json_extract(c.data,'$.expires')>:now))
          AND (json_extract(o.data,'$.expires') IS NULL OR
               (json_type(o.data,'$.expires') IN ('integer','real')
                AND json_extract(o.data,'$.expires')>:now))
          AND (
            (json_extract(c.data,'$.kind')='release'
             AND json_type(c.data,'$.reviewer')='text') OR
            (json_extract(c.data,'$.kind') IN ('note','source')
             AND json_extract(o.data,'$.scope[0]')=:domain
             AND json_extract(o.data,'$.scope[1]')=:customer
             AND (json_type(o.data,'$.private')='false' OR json_extract(o.data,'$.owner')=:actor))
          )
    )
    SELECT v.key, json_extract(v.data,'$.text'), json_extract(v.origin,'$.source'),
           json_extract(v.origin,'$.revision'), json_extract(v.data,'$.kind'),
           json_extract(v.origin,'$.expires'), json_extract(v.data,'$.expires'),
           s.key, json_extract(s.value,'$.name'), json_extract(s.value,'$.confidential')
    FROM visible v
    LEFT JOIN json_each(:state,'$.core.skills') s
      ON :action!='read' AND json_extract(s.value,'$.claim')=v.key
      AND json_type(s.value,'$.active')='true'
    WHERE (:action='read' AND (:key IS NULL OR v.key=:key))
       OR (:action!='read' AND s.key IS NOT NULL AND (:key IS NULL OR s.key=:key)
           AND (:action!='inspect' OR json_type(s.value,'$.confidential')='false'))
    ORDER BY coalesce(s.key, v.key)
"""


def select(raw, now, actor, scope, action, key):
    params = dict(state=raw.decode(), now=instant(now), actor=actor, domain=scope[0],
                  customer=scope[1], action=action, key=key)
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("PRAGMA temp_store=MEMORY")
        grants = {name for name, in db.execute(_GRANTS, params)}
        if not {"read", action} <= grants:
            raise PermissionError("Unavailable")
        return db.execute(_SELECTION, params).fetchall()


def learning_state(raw, scope, linked, now):
    """Project just the selected private bucket and its origin metadata."""
    params = dict(state=raw.decode(), key=scope.key, actor=scope.actor,
                  domain=scope.domain, customer=scope.customer)
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("PRAGMA temp_store=MEMORY")
        row = db.execute("""
            SELECT value FROM json_each(:state,'$.learning')
            WHERE key=:key AND json_extract(value,'$.linked')=:linked
        """, dict(params, linked=linked)).fetchone()
        if row is None:
            raise PermissionError("No learning scope")
        state = Bound({"learning": {scope.key: json.loads(row[0])}}, now)
        if linked:
            grants = {name for name, in db.execute(_GRANTS, params)}
            records = db.execute("""
                SELECT c.key, json_remove(c.value,'$.text','$.sensitive','$.previous')
                FROM json_each(:state,'$.core.claims') c
                WHERE json_extract(c.value,'$.kind')='source'
                  AND json_extract(c.value,'$.scope[0]')=:domain
                  AND json_extract(c.value,'$.scope[1]')=:customer
                  AND c.key IN (
                      SELECT origin.key FROM json_each(:bucket,'$.items') i
                      JOIN json_each(i.value,'$.origins') origin
                  )
            """, dict(params, bucket=row[0]))
            state["core"] = Bound(dict(claims={key: json.loads(data) for key, data in records}), now)
            state["core"].grants[scope.actor, scope.domain, scope.customer] = grants
        return state


class Bound(dict):
    """Request-only decisions for application writes, review and linked learning."""

    def __init__(self, data, now):
        super().__init__(data)
        self.now = instant(now)
        self.decisions = {}
        self.grants = {}
        self.external = None
        self.bound = False
        self.origin = None

    def actions(self, actor, scope):
        key = actor, *scope
        if key not in self.grants:
            params = dict(state=json.dumps({"core": {"grants": self.get("grants", {})}}),
                          actor=actor, domain=scope[0], customer=scope[1])
            with closing(sqlite3.connect(":memory:")) as db:
                self.grants[key] = {name for name, in db.execute(_GRANTS, params)}
        return self.grants[key]

    def allows(self, callback, *args):
        if callback is None:
            return True
        if isinstance(callback, External):
            return self.external is not None and args in self.external
        if not self.bound:
            if self.origin is not None and self.origin != args[-2:]:
                raise InconsistentAccess("One authority required")
            self.origin = args[-2:]
        key = id(callback), *args
        if key not in self.decisions:
            try:
                self.decisions[key] = callback(*args) is True
            except Exception:
                self.decisions[key] = False
        return self.decisions[key]
