"""Cross-process authority is represented by distinct SQLite connections."""
import os
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile
import unittest

from cryptography.exceptions import InvalidTag

from craft_knowledge.store import Store


class Persistence(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="knowledge-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.live = self.root / "live"
        self.path = self.root / "source"
        self.target = self.root / "recovered"
        self.db = Store.create(self.path, self.live)
        self.key = os.urandom(32)

    def test_isolation_and_failed_update(self):
        for db in (self.db, Store()):
            db.update(lambda state: state.update(note="one"))
            state = db.read()
            state["note"] = "two"
            with self.assertRaises(ValueError):
                db.update(lambda row: row.update(invalid=float("inf")))
            self.assertEqual(db.generation(), 1)
            self.assertEqual(db.read(), {"note": "one"})

    def test_unchanged_maintenance_preserves_the_latest_snapshot(self):
        from craft_knowledge.core import Knowledge
        from craft_knowledge.learning import Learning, Scope
        for db in (Store(), self.db):
            learning = Learning(db)
            scope = Scope("reader", "service", "north", "training", "fact")
            learning.configure(scope)
            learning.stop(scope)
            version = db.generation()
            if db is self.db:
                checkpoint = db.export(self.key)
            Knowledge(db).purge()
            learning.purge()
            self.assertIsNone(learning.observe(scope, "event", "source", "Skipped"))
            self.assertEqual(db.generation(), version)
        recovered = Store.restore(self.target, self.live, checkpoint, self.key)
        self.assertEqual(recovered.read(), self.db.read())

    def test_atomic_concurrent_writes(self):
        def increment(_):
            db = Store.open(self.path, self.live)
            db.update(lambda s: s.update(n=s.get("n", 0)+1))

        with ThreadPoolExecutor(4) as pool:
            list(pool.map(increment, range(16)))
        self.assertEqual(self.db.read(), {"n": 16})
        self.assertEqual(self.db.generation(), 16)

    def test_retired_items_cannot_return_after_loss(self):
        self.db.update(lambda s: s.update(note="obsolete"))
        first = self.db.export(self.key)
        self.db.update(lambda s: s.clear())
        last = self.db.export(self.key)
        self.path.unlink()
        with self.assertRaises(PermissionError):
            Store.restore(self.target, self.live, first, self.key)
        self.assertFalse(self.target.exists())
        recovered = Store.restore(self.target, self.live, last, self.key)
        self.assertEqual(recovered.read(), {})
        self.assertEqual(recovered.generation(), 2)

    def test_wrong_key_damage_missing_and_foreign_witness(self):
        data = self.db.export(self.key)
        with self.assertRaises(InvalidTag):
            Store.restore(self.target, self.live, data, os.urandom(32))
        with self.assertRaises(InvalidTag):
            Store.restore(self.target, self.live, bytes([data[0] ^ 1])+data[1:], self.key)
        witness = self.root / "foreign"
        with self.assertRaises(sqlite3.OperationalError):
            Store.restore(self.target, witness, data, self.key)
        self.assertFalse(witness.exists())
        self.assertFalse(self.target.exists())
        Store.create(self.root / "other", witness)
        with self.assertRaises(PermissionError):
            Store.restore(self.target, witness, data, self.key)
        self.assertFalse(self.target.exists())

    def test_stale_copy_stops_readers_and_writers(self):
        data = self.db.export(self.key)
        restored = Store.restore(self.target, self.live, data, self.key)
        restored.update(lambda state: state.update(revoked=True))
        with self.assertRaises(PermissionError):
            self.db.read()
        with self.assertRaises(PermissionError):
            self.db.update(lambda state: state.clear())
        with self.assertRaises(FileExistsError):
            Store.restore(self.target, self.live, data, self.key)
        self.assertEqual(restored.read(), {"revoked": True})
