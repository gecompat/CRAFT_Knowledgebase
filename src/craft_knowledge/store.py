"""Small trusted-operator store. Never expose raw snapshots to end users."""

from contextlib import ExitStack, closing, contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
from threading import RLock
from uuid import uuid4


_FORMAT = b"craft-knowledge-v1"
_LIMIT = 16 * 1024 * 1024


def _pack(value):
    raw = json.dumps(value, allow_nan=False, sort_keys=True, ensure_ascii=False,
                     separators=(",", ":")).encode()
    if len(raw) > _LIMIT:
        raise ValueError("Pilot state exceeds the size limit")
    return raw


class Store:
    """In memory by default. Persistent stores require a separate live witness.

    Every write advances the witness in the same SQLite transaction. Always
    protect it separately from exports and keep it outside any restored tree.
    """

    def __init__(self):
        self._lock = RLock()
        self._delivery_active = False
        self._paths = None
        self._row = (uuid4().hex, 0, b"{}")

    @classmethod
    def create(cls, path, witness):
        return cls._initialize(path, witness, None)

    @classmethod
    def open(cls, path, witness):
        instance = cls()
        instance._paths = (Path(path).resolve(strict=True), Path(witness).resolve(strict=True))
        instance.read()
        return instance

    @classmethod
    def _initialize(cls, path, witness, restored):
        instance = cls()
        path, witness = Path(path).resolve(), Path(witness).resolve()
        if path == witness:
            raise ValueError("Separate witness required")
        instance._paths = (path, witness)
        created = []
        try:
            for dest in ([path, witness] if restored is None else [path]):
                os.close(os.open(dest, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
                created.append(dest)
            with instance._transaction() as db:
                db.execute("CREATE TABLE state (identity TEXT, generation INTEGER, payload BLOB)")
                identity, generation, raw = restored or instance._row
                if restored is None:
                    db.execute("CREATE TABLE live.expected (identity TEXT, generation INTEGER, digest BLOB)")
                    db.execute("INSERT INTO live.expected VALUES (?,?,?)",
                               (identity, generation, sha256(raw).digest()))
                db.execute("INSERT INTO state VALUES (?,?,?)", (identity, generation, raw))
                instance._checked(db)
        except BaseException:
            for dest in created:
                dest.unlink(missing_ok=True)
            raise
        return instance

    @contextmanager
    def _transaction(self, *, timeout=5.0, read_only=False):
        path, witness = self._paths
        with closing(sqlite3.connect(path.as_uri() + "?mode=rw", uri=True,
                                     isolation_level=None, timeout=timeout)) as db:
            db.execute("ATTACH DATABASE ? AS live", (witness.as_uri() + "?mode=rw",))
            for name in ("main", "live"):
                if db.execute(f"PRAGMA {name}.journal_mode").fetchone()[0] != "delete":
                    raise ValueError("Rollback journals required for atomic writes")
                db.execute(f"PRAGMA {name}.synchronous=FULL")
            db.execute("BEGIN IMMEDIATE")
            if read_only:
                db.execute("PRAGMA query_only=ON")
                yield db
                db.rollback()
            else:
                yield db
                db.commit()

    @staticmethod
    def _checked(db):
        (identity, generation, raw), = db.execute("SELECT * FROM main.state").fetchall()
        if db.execute("SELECT * FROM live.expected").fetchall() != [
                (identity, generation, sha256(raw).digest())]:
            raise PermissionError("The live witness does not confirm this state")
        return identity, generation, raw

    @contextmanager
    def _pinned_row(self, *, delivery=False):
        with ExitStack() as stack:
            if not self._lock.acquire(blocking=not delivery):
                raise PermissionError("Delivery unavailable")
            stack.callback(self._lock.release)
            if self._delivery_active:
                raise RuntimeError("The delivery callback cannot re-enter the store")
            if self._paths is None:
                yield self._row
            else:
                try:
                    db = stack.enter_context(self._transaction(timeout=0, read_only=True) if delivery
                                             else self._transaction())
                except sqlite3.OperationalError as exc:
                    if not delivery:
                        raise
                    raise PermissionError("Delivery unavailable") from exc
                yield self._checked(db)

    def _capture(self, operation):
        with self._pinned_row() as row:
            return operation(*row)

    def _snapshot(self):
        return self._capture(lambda *row: row)

    @staticmethod
    def _basis(row):
        identity, generation, raw = row
        with closing(sqlite3.connect(":memory:")) as db:
            issuer, = db.execute("SELECT json_extract(?, '$.craft_issuer')", (raw.decode(),)).fetchone()
        return identity, generation, issuer

    def basis(self):
        """A trusted adapter compares identity, generation and issuer across admission."""
        return self._basis(self._snapshot())

    @contextmanager
    def pin_read(self, expected):
        """Hold exactly one checked basis throughout a trusted, synchronous delivery."""
        if (type(expected) is not tuple or len(expected) != 3 or type(expected[0]) is not str
                or type(expected[1]) is not int or (expected[2] is not None and type(expected[2]) is not str)):
            raise PermissionError("Changed during admission")
        with self._pinned_row(delivery=True) as row:
            if self._basis(row) != expected:
                raise PermissionError("Changed during admission")
            self._delivery_active = True
            try:
                yield
            finally:
                self._delivery_active = False

    def _at(self, clock, expected=None):
        def capture(identity, generation, raw):
            if expected is not None and (identity, generation) != expected[:2]:
                raise PermissionError("Changed during admission")
            return clock(), raw
        return self._capture(capture)

    def read(self):
        return json.loads(self._snapshot()[2])

    def generation(self):
        return self._snapshot()[1]

    def update(self, operation):
        with self._lock:
            if self._delivery_active:
                raise RuntimeError("The delivery callback cannot re-enter the store")
            if self._paths is None:
                identity, generation, raw = self._row
                state = json.loads(raw)
                result = operation(state)
                if generation != self._row[1]:
                    raise RuntimeError("Nested change")
                payload = _pack(state)
                if payload != raw:
                    self._row = identity, generation + 1, payload
                return result
            with self._transaction() as db:
                _, generation, raw = self._checked(db)
                state = json.loads(raw)
                result = operation(state)
                payload = _pack(state)
                if payload == raw:
                    return result
                db.execute("UPDATE main.state SET generation=?, payload=?", (generation+1, payload))
                db.execute("UPDATE live.expected SET generation=?, digest=?",
                           (generation+1, sha256(payload).digest()))
            return result

    def export(self, key):
        """Return a protected checkpoint for an operator holding an external key."""
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        if self._paths is None:
            raise ValueError("A live witness is required for recovery")
        identity, generation, raw = self._snapshot()
        nonce = os.urandom(12)
        header = bytes.fromhex(identity) + generation.to_bytes(8, "big")
        return header + nonce + AESGCM(key).encrypt(nonce, raw, _FORMAT + header)

    @classmethod
    def restore(cls, path, witness, blob, key):
        """Restore only the current generation, only to a new destination."""
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        if not isinstance(blob, bytes) or not 52 <= len(blob) <= _LIMIT + 52:
            raise ValueError("Invalid checkpoint")
        raw = AESGCM(key).decrypt(blob[24:36], blob[36:], _FORMAT + blob[:24])
        payload = json.loads(raw)
        if not isinstance(payload, dict) or _pack(payload) != raw:
            raise ValueError("Invalid checkpoint")
        return cls._initialize(path, witness, (blob[:16].hex(), int.from_bytes(blob[16:24], "big"), raw))
