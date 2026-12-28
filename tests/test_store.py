"""Cross-process authority is represented by distinct SQLite connections."""
import os
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, closing
from pathlib import Path
import tempfile
from threading import Event
from time import monotonic, time
import unittest

from cryptography.exceptions import InvalidTag

from craft_knowledge.store import Store
from craft_knowledge.core import Knowledge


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

    def test_persistent_change_while_reading_and_reopening(self):
        scope = ("reader", "maintenance", "north")
        author = Knowledge(self.db)
        author.grant(*scope, "read", "write")
        key = author.add(*scope, "Valve", source="guide", revision="first")
        selected, resume = Event(), Event()

        def wait(*args):
            selected.set()
            return resume.wait(6)

        reader = Knowledge(Store.open(self.path, self.live), guard=wait)
        with ThreadPoolExecutor(1) as pool:
            result = pool.submit(reader.open, *scope, key)
            try:
                self.assertTrue(selected.wait(5))
                author.grant(*scope)
            finally:
                resume.set()
            self.assertEqual(result.result(5)["text"], "Valve")
        reopened = Knowledge(Store.open(self.path, self.live))
        with self.assertRaises(PermissionError):
            reopened.open(*scope, key)
        author.grant(*scope, "read")
        self.assertEqual(reopened.open(*scope, key)["text"], "Valve")

    def test_combined_admission_rejects_reuse_mixed_generations_and_store_swaps(self):
        scope = ("reader", "maintenance", "north")
        actor = Knowledge(self.db)
        actor.grant(*scope, "read", "write")
        basis = self.db.basis()
        key = actor.add(*scope, "Valve", source="guide", revision="first")
        with self.assertRaises(PermissionError):
            Knowledge(self.db, basis=basis).open(*scope, key)
        other = Store()
        other.update(lambda data: data.update(self.db.read()))
        with self.assertRaises(PermissionError):
            Knowledge(other, basis=basis).open(*scope, key)
        client = Knowledge(self.db, basis=self.db.basis())
        self.assertEqual(client.open(*scope, key)["text"], "Valve")
        with self.assertRaises(PermissionError):
            client.open(*scope, key)
        with self.assertRaises(PermissionError):
            client.grant(*scope)

    def test_delivery_holds_both_databases_until_the_bounded_writer_returns(self):
        scope = ("reader", "maintenance", "north")
        author = Knowledge(self.db)
        author.grant(*scope, "read", "write")
        key = author.add(*scope, "Valve", source="guide", revision="first")
        operator = Knowledge(Store.open(self.path, self.live))
        prepared = Knowledge(self.db, basis=self.db.basis()).prepare_open(*scope, key)
        writing, release, revoking = Event(), Event(), Event()

        def writer(result):
            writing.set()
            self.assertTrue(release.wait(5))
            return result

        def revoke():
            revoking.set()
            operator.grant(*scope)

        with ThreadPoolExecutor(2) as pool:
            response = pool.submit(prepared.deliver, writer, clock=time, max_duration=10)
            with ExitStack() as readers:
                try:
                    self.assertTrue(writing.wait(5))
                    for path, query in ((self.path, "SELECT generation FROM state"),
                                        (self.live, "SELECT generation FROM expected")):
                        contender = readers.enter_context(closing(sqlite3.connect(path, timeout=0)))
                        with self.assertRaisesRegex(sqlite3.OperationalError, "locked"):
                            contender.execute("BEGIN IMMEDIATE")
                        contender.execute("BEGIN")
                        contender.execute(query).fetchall()
                    withdrawal = pool.submit(revoke)
                    self.assertTrue(revoking.wait(5))
                    self.assertFalse(withdrawal.done())
                finally:
                    release.set()
                self.assertEqual(response.result(5), {"key": key, "text": "Valve"})
            withdrawal.result(5)
        reopened = Knowledge(Store.open(self.path, self.live))
        with self.assertRaises(PermissionError):
            reopened.open(*scope, key)

    def test_delivery_denies_a_new_generation_or_an_unconfirmed_witness(self):
        scope = ("reader", "maintenance", "north")
        author = Knowledge(self.db)
        author.grant(*scope, "read", "write")
        key = author.add(*scope, "Valve", source="guide", revision="first")
        prepared = Knowledge(self.db, basis=self.db.basis()).prepare_search(*scope, "Valve")
        Knowledge(Store.open(self.path, self.live)).grant(*scope)
        with self.assertRaises(PermissionError):
            prepared.deliver(self.fail, clock=time, max_duration=1)
        author.grant(*scope, "read")
        prepared = Knowledge(self.db, basis=self.db.basis()).prepare_open(*scope, key)
        with closing(sqlite3.connect(self.live)) as db, db:
            db.execute("UPDATE expected SET digest=zeroblob(32)")
        with self.assertRaises(PermissionError):
            prepared.deliver(self.fail, clock=time, max_duration=1)

    def test_read_pin_checks_issuer_and_releases_after_a_failed_writer(self):
        for db in (self.db, Store()):
            db.update(lambda state: state.update(craft_issuer="issuer"))
            before = self.path.read_bytes(), self.live.read_bytes()
            identity, generation, _ = db.basis()
            with self.assertRaises(PermissionError), db.pin_read((identity, generation, "other")):
                self.fail("An unrelated issuer acquired the pin")
            with self.assertRaises(OSError), db.pin_read(db.basis()):
                for operation in (db.read, lambda: db.update(lambda state: state.clear())):
                    with self.assertRaises(RuntimeError):
                        operation()
                raise OSError("Synthetic writer failure")
            self.assertEqual(db.generation(), generation)
            self.assertEqual((self.path.read_bytes(), self.live.read_bytes()), before)
            db.update(lambda state: state.update(note="after delivery"))
            self.assertEqual(db.read()["note"], "after delivery")

    def test_delivery_does_not_wait_for_a_busy_store_or_witness(self):
        scope = ("reader", "maintenance", "north")
        author = Knowledge(self.db)
        author.grant(*scope, "read", "write")
        key = author.add(*scope, "Valve", source="guide", revision="first")
        for path in (self.path, self.live):
            prepared = Knowledge(self.db, basis=self.db.basis()).prepare_open(*scope, key)
            with closing(sqlite3.connect(path, timeout=0)) as rival:
                rival.execute("BEGIN IMMEDIATE")
                start = monotonic()
                with self.assertRaises(PermissionError):
                    prepared.deliver(self.fail, clock=time, max_duration=1)
                self.assertLess(monotonic() - start, 2)
        self.assertEqual(author.open(*scope, key)["text"], "Valve")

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
