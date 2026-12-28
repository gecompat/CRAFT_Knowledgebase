"""Use only synthetic statements and a new memory store per test."""

import json
import unittest
from unittest.mock import patch

from craft_knowledge.core import Knowledge
from craft_knowledge.selection import External
from craft_knowledge.store import Store


ORIGIN = ("repair", "alpine")
TARGET = ("safety", "valley")
AUTHOR = ("author", *ORIGIN)
READER = ("reader", *TARGET)
CASE = "The frost valve on the rare lime chassis failed."
LESSON = "Check the valve model before applying frost instructions."


class OutputValidity(unittest.TestCase):
    def setUp(self):
        self.now = 10
        self.store = Store()
        self.kb = Knowledge(self.store, clock=lambda: self.now)
        self.kb.grant(*AUTHOR, "read", "write", "share", "derive")
        self.kb.grant("reviewer", *ORIGIN, "read", "share")
        self.kb.grant("reviewer", *TARGET, "approve", "read", "write")
        self.kb.grant(*READER, "read", "list", "inspect", "run")

    def prepare(self, source_end=None, release_end=None):
        case = self.kb.add(*AUTHOR, CASE, source="case-file", revision="v1",
                           private=False, expires=source_end)
        key = self.kb.propose("author", case, *TARGET, LESSON)
        self.kb.approve("reviewer", key, reviewed=True, expires=release_end)
        lookup = self.kb.add_skill("reviewer", key, "Check")
        return {"open": (key,), "search": ("valve",), "skills": (),
                "skill": (lookup,), "run_skill": (lookup,)}

    def test_selected_deadlines_are_private_and_local_to_each_read(self):
        calls = self.prepare(20, 25.5)
        deadlines = []
        client = Knowledge(self.store, clock=lambda: self.now, on_expiry=deadlines.append)
        for name, args in calls.items():
            with self.subTest(operation=name):
                deadlines.clear()
                visible = getattr(client, name)(*READER, *args)
                self.assertEqual(deadlines, [20, 25.5])
                self.assertEqual(visible, getattr(self.kb, name)(*READER, *args))
                self.assertNotIn("expires", json.dumps(visible))

    def test_external_switch_between_two_sources_never_returns_both(self):
        x = self.kb.add(*AUTHOR, "First valve", source="x", revision="v1")
        y = self.kb.add(*AUTHOR, "Next valve", source="y", revision="v2")
        choices = iter([("x", "v1"), ("y", "v2")])

        def capture():
            origin = next(choices)
            return frozenset({origin, (*AUTHOR, *origin)})

        rights = External(capture)
        client = Knowledge(self.store, guard=rights, current=rights)
        self.assertEqual([hit["key"] for hit in client.search(*AUTHOR, "valve")], [x])
        self.assertEqual([hit["key"] for hit in client.search(*AUTHOR, "valve")], [y])
        with self.assertRaises(PermissionError):
            Knowledge(self.store, guard=lambda *_: True).search(*AUTHOR, "valve")

    def test_source_expires_after_admission(self):
        self.check_expiry(self.prepare(source_end=20))

    def test_release_expires_after_admission(self):
        self.check_expiry(self.prepare(release_end=20))

    def check_expiry(self, calls):
        for name, args in calls.items():
            with self.subTest(operation=name):
                self.now = 10
                expected = getattr(self.kb, name)(*READER, *args)

                def advance(*args):
                    self.now = 20
                    return True

                with patch.object(self.kb, "current", advance), patch.object(
                        self.kb, "clock", wraps=self.kb.clock) as clock:
                    self.assertEqual(getattr(self.kb, name)(*READER, *args), expected)
                    clock.assert_called_once_with()
                self.assertEqual(self.now, 20)
                if name in ("skills", "search"):
                    self.assertEqual(getattr(self.kb, name)(*READER, *args), [])
                else:
                    with self.assertRaises(PermissionError):
                        getattr(self.kb, name)(*READER, *args)

    def test_deadline_and_rights_changes_inside_callback_affect_next_read(self):
        key, = self.prepare(30, 20)["open"]

        def advance(deadline):
            self.now = 20

        def revoke(deadline):
            self.kb.grant(*READER)

        for callback in (advance, revoke):
            self.now = 10
            client = Knowledge(self.store, clock=lambda: self.now, on_expiry=callback)
            self.assertEqual(client.open(*READER, key)["text"], LESSON)
            with self.assertRaises(PermissionError):
                client.open(*READER, key)

    def test_no_callback_for_permanent_hidden_or_unmatched_records(self):
        calls = self.prepare()
        deadlines = []
        client = Knowledge(self.store, clock=lambda: self.now, on_expiry=deadlines.append)
        for name, args in calls.items():
            self.assertTrue(getattr(client, name)(*READER, *args))
        writer = ("reviewer", *TARGET)
        self.kb.grant(*writer, "read", "write", "share")
        hidden = self.kb.add(*writer, "Private valve", source="case", revision="v1", expires=20)
        self.kb.add_skill("reviewer", hidden, "Private lookup")
        other = self.kb.add(*writer, "Pump", source="parts", revision="v1",
                            private=False, expires=21)
        self.assertEqual(len(client.search(*READER, "valve")), 1)
        self.assertEqual(len(client.skills(*READER)), 1)
        with self.assertRaises(PermissionError):
            client.open(*READER, hidden)
        self.assertEqual(deadlines, [])
        self.assertEqual(client.open(*READER, other)["text"], "Pump")
        self.assertEqual(deadlines, [21])

    def test_prepared_delivery_reserves_time_until_the_earliest_selected_expiry(self):
        for source_end, release_end in ((20, 25), (25, 20)):
            with self.subTest(source_end=source_end, release_end=release_end):
                self.now = 10
                args = self.prepare(source_end, release_end)
                generation = self.store.generation()
                expected = self.kb.open(*READER, *args["open"])
                prepared = Knowledge(self.store, clock=lambda: self.now, basis=self.store.basis())
                delivery = prepared.prepare_open(*READER, *args["open"])
                self.now = 18
                with self.assertRaises(PermissionError):
                    delivery.deliver(self.fail, clock=lambda: self.now, max_duration=2)
                self.assertEqual(self.store.generation(), generation)

                self.now = 10
                prepared = Knowledge(self.store, clock=lambda: self.now, basis=self.store.basis())
                delivery = prepared.prepare_open(*READER, *args["open"])
                self.now = 17
                self.assertEqual(delivery.deliver(lambda result: result, clock=lambda: self.now, max_duration=2),
                                 expected)
                with self.assertRaises(PermissionError):
                    delivery.deliver(self.fail, clock=lambda: self.now, max_duration=1)

    def test_prepared_search_tracks_only_eligible_matching_results(self):
        hidden = ("hidden", *ORIGIN)
        self.kb.grant(*hidden, "read", "write")
        self.kb.add(*hidden, "Hidden valve", source="hidden", revision="v1", expires=11)
        self.kb.add(*AUTHOR, "Pump", source="pump", revision="v1", expires=12)
        key = self.kb.add(*AUTHOR, "Valve", source="valve", revision="v1")
        delivery = Knowledge(self.store, clock=lambda: self.now, basis=self.store.basis()
                             ).prepare_search(*AUTHOR, "valve")
        self.now = 15
        self.assertEqual(delivery.deliver(lambda result: result, clock=lambda: self.now, max_duration=2),
                         [{"key": key, "text": "Valve"}])
        with self.assertRaises(PermissionError):
            self.kb.prepare_search(*AUTHOR, "valve")

    def test_prepared_read_keeps_its_admitted_basis_after_the_expiry_hook(self):
        key, = self.prepare(20)["open"]

        def rebind(_deadline):
            self.kb.grant(*READER)
            client.basis = self.store.basis()

        client = Knowledge(self.store, clock=lambda: self.now, basis=self.store.basis(), on_expiry=rebind)
        delivery = client.prepare_open(*READER, key)
        with self.assertRaises(PermissionError):
            delivery.deliver(self.fail, clock=lambda: self.now, max_duration=1)


class Access(unittest.TestCase):
    def setUp(self):
        self.store = Store()
        self.allowed = {"author", "reviewer"}
        self.current = "v1"
        self.kb = Knowledge(
            self.store, guard=lambda a, d, c, s, r: a in self.allowed,
            current=lambda s, r: s == "case-file" and r == self.current,
        )
        self.kb.grant(*AUTHOR, "read", "write", "derive", "share", "audit")
        self.kb.grant("reviewer", *ORIGIN, "read", "share", "audit")
        self.kb.grant("reviewer", *TARGET, "read", "write", "approve")
        self.kb.grant(*READER, "read", "list", "inspect", "run")
        self.case = self.kb.add(*AUTHOR, CASE, source="case-file", revision="v1",
                                private=False, sensitive=["lime chassis"])

    def proposal(self):
        return self.kb.propose("author", self.case, *TARGET, LESSON)

    def release(self):
        return self.kb.approve("reviewer", self.proposal(), reviewed=True)

    def denied(self, function, *args, **kwargs):
        with self.assertRaisesRegex(PermissionError, "^Unavailable$"):
            function(*args, **kwargs)

    def test_expiry_blocks_lookups_before_cleanup(self):
        now = 15
        self.kb.clock = lambda: now
        case = self.kb.add(*AUTHOR, CASE, source="case-file", revision="v1",
                           private=False, expires=40)
        draft = self.kb.propose("author", case, *TARGET, LESSON)
        self.denied(self.kb.approve, "reviewer", draft, reviewed=True, expires=True)
        self.kb.approve("reviewer", draft, reviewed=True, expires=20)
        lookup = self.kb.add_skill("reviewer", draft, "Check")
        self.assertEqual(self.kb.run_skill(*READER, lookup)["text"], LESSON)
        now = 20
        self.denied(self.kb.run_skill, *READER, lookup)
        self.assertEqual(self.kb.search(*READER, "valve"), [])
        self.kb.purge()
        self.assertNotIn(draft, self.store.read()["core"]["claims"])
        self.assertEqual(self.kb.open(*AUTHOR, case)["text"], CASE)
        now = 40
        self.denied(self.kb.open, *AUTHOR, case)
        self.kb.purge()
        self.assertNotIn(case, self.store.read()["core"]["claims"])

    def test_scopes_are_exact_and_private_is_the_default(self):
        private = self.kb.add(*AUTHOR, "private", source="case-file", revision="v1")
        self.assertEqual(self.kb.open(*AUTHOR, private)["text"], "private")
        self.denied(self.kb.open, "reviewer", *ORIGIN, private)
        self.denied(self.kb.open, *READER, self.case)
        self.denied(self.kb.open, *READER, "missing")
        self.denied(self.kb.search, "author", "safety", "alpine", "valve")
        self.denied(self.kb.search, "author", "repair", "valley", "valve")
        self.denied(self.kb.grant, "reader", "repair", "", "read")
        self.denied(self.kb.grant, "reader", " ", "alpine", "read")
        self.denied(self.kb.grant, "reader", *ORIGIN, "other")
        self.denied(self.kb.search, "reader", *ORIGIN, "valve")
        self.kb.grant("reader", *ORIGIN, "read")
        self.assertEqual(self.kb.search("reader", *ORIGIN, "valve"), [])

    def test_approval_is_specific_to_proposal_and_target(self):
        self.kb.grant(*AUTHOR, "read", "write", "derive")
        self.denied(self.proposal)
        self.denied(self.kb.add, *AUTHOR, CASE, source="case-file", revision="v1", private=False)
        self.kb.grant(*AUTHOR, "read", "write", "share")
        self.denied(self.proposal)
        self.kb.grant(*AUTHOR, "read", "derive", "share")
        draft = self.proposal()
        self.assertEqual(self.kb.search(*READER, "valve"), [])
        self.denied(self.kb.open, *READER, draft)
        self.denied(self.kb.review, "reader", draft)
        self.denied(self.kb.approve, "author", draft, reviewed=True)
        self.denied(self.kb.approve, "reviewer", draft, reviewed=False)
        self.denied(self.kb.approve, "reviewer", draft, reviewed=1)
        self.kb.grant("author", *TARGET, "approve")
        self.kb.require_pair(*TARGET)
        self.denied(self.kb.approve, "author", draft, reviewed=True)
        self.assertEqual(self.kb.review("reviewer", draft)["original"], CASE)
        self.kb.approve("reviewer", draft, reviewed=True)
        self.denied(self.kb.approve, "reviewer", draft, reviewed=True)
        self.assertEqual(self.kb.search(*READER, "FROST"), [{"key": draft, "text": LESSON}])
        self.assertEqual(self.kb.open(*READER, draft), {"key": draft, "text": LESSON})
        self.denied(self.kb.trace, "reader", draft)
        self.denied(self.kb.trace, "author", draft)
        self.assertEqual(self.kb.trace("reviewer", draft), dict(
            source="case-file", revision="v1", owner="author", reviewer="reviewer",
            status="active", kind="release"))

    def test_review_checks_source_and_proposer_again(self):
        draft = self.proposal()
        self.allowed.remove("author")
        self.denied(self.kb.approve, "reviewer", draft, reviewed=True)
        self.allowed.add("author")
        self.kb.grant("reviewer", *ORIGIN, "read")
        self.denied(self.kb.approve, "reviewer", draft, reviewed=True)
        self.assertEqual(self.kb.search(*READER, "frost"), [])

    def test_identifying_details_do_not_reach_review(self):
        for unsafe in (CASE, "Al-pine workshop", "lime...chassis", "CASEfile",
                       "Model ８", "person@example.org", "https://example.org",
                       "model\x00name"):
            with self.subTest(unsafe=unsafe), self.assertRaises(ValueError):
                self.kb.propose("author", self.case, *TARGET, unsafe)
        self.assertEqual(len(self.store.read()["core"]["claims"]), 1)

    def test_loss_of_source_permission_differs_from_correction(self):
        note = self.kb.depend("author", self.case, "Local advice")
        released = self.release()
        skill = self.kb.add_skill("reviewer", released, "Check")
        self.allowed.clear()
        self.denied(self.kb.open, *AUTHOR, note)
        self.assertEqual(self.kb.open(*READER, released)["text"], LESSON)
        self.current = "v2"
        self.denied(self.kb.run_skill, *READER, skill)
        self.denied(self.kb.open, *READER, released)
        self.allowed.add("author")
        self.kb.correct("author", self.case, "The original report was mistaken.", revision="v2")
        self.assertEqual(self.kb.trace("author", released)["status"], "review")
        self.denied(self.kb.open, *AUTHOR, note)
        self.denied(self.kb.approve, "reviewer", released, reviewed=True)
        self.assertEqual(self.kb.search(*READER, "check"), [])
        self.assertEqual(self.kb.skills(*READER), [])
        self.denied(self.kb.run_skill, *READER, skill)

    def test_explicit_regrant_does_not_restore_stale_notes_or_approvals(self):
        note = self.kb.depend("author", self.case, "Local advice", private=False)
        released = self.release()
        draft = self.proposal()
        self.kb.grant(*AUTHOR)
        self.denied(self.kb.open, *AUTHOR, self.case)
        self.denied(self.kb.open, "reviewer", *ORIGIN, note)
        self.kb.grant(*AUTHOR, "read", "write", "derive", "share")
        self.denied(self.kb.open, *AUTHOR, note)
        self.denied(self.kb.approve, "reviewer", draft, reviewed=True)
        self.assertEqual(self.kb.open(*READER, released)["text"], LESSON)
        self.kb.withdraw("author", self.case)
        self.denied(self.kb.open, *READER, released)

    def test_correction_requires_fresh_authorization_and_unused_revision(self):
        self.denied(self.kb.correct, "author", self.case, "Update", revision="v2")
        self.current = "v2"
        self.allowed.clear()
        self.denied(self.kb.correct, "author", self.case, "Update", revision="v2")
        self.allowed.add("author")
        self.kb.correct("author", self.case, "Update", revision="v2")
        self.current = "v1"
        self.denied(self.kb.correct, "author", self.case, CASE, revision="v1")

    def test_withdrawal_denies_all_paths_and_keeps_source(self):
        released = self.release()
        skill = self.kb.add_skill("reviewer", released, "Lookup")
        self.denied(self.kb.withdraw, "reader", released)
        self.kb.withdraw("reviewer", released)
        self.assertEqual(self.kb.open(*AUTHOR, self.case)["text"], CASE)
        self.assertEqual(self.kb.search(*READER, "valve"), [])
        self.assertEqual(self.kb.skills(*READER), [])
        self.denied(self.kb.open, *READER, released)
        self.denied(self.kb.skill, *READER, skill)
        self.denied(self.kb.run_skill, *READER, skill)
        self.denied(self.kb.approve, "reviewer", released, reviewed=True)

    def test_forget_removes_content_links_and_definitions(self):
        released = self.release()
        draft = self.proposal()
        skill = self.kb.add_skill("reviewer", released, "Lookup")
        self.denied(self.kb.forget, "reader", self.case)
        self.kb.forget("author", self.case)
        saved = json.dumps(self.store.read()["core"])
        for term in (released, draft, skill, self.case, CASE, LESSON, "case-file", "Lookup"):
            self.assertNotIn(term, saved)
        self.denied(self.kb.run_skill, *READER, skill)

    def test_skill_permissions_are_independent_and_checked_live(self):
        released = self.release()
        hidden = self.kb.add_skill("reviewer", released, "Private recipe", confidential=True)
        visible = self.kb.add_skill("reviewer", released, "Check")
        menu = self.kb.skills(*READER)
        self.assertEqual(len(menu), 2)
        self.assertNotIn("Private recipe", json.dumps(menu))
        self.denied(self.kb.skill, *READER, hidden)
        self.assertEqual(self.kb.skill(*READER, visible)["claim"], released)
        self.assertEqual(self.kb.run_skill(*READER, hidden), {"key": hidden, "text": LESSON})
        self.kb.grant(*READER, "read", "list")
        self.denied(self.kb.run_skill, *READER, hidden)
        self.denied(self.kb.skill, *READER, visible)
        self.kb.grant(*READER, "read", "run")
        self.denied(self.kb.skills, *READER)
        self.assertEqual(self.kb.run_skill(*READER, visible)["text"], LESSON)
        self.kb.grant(*READER)
        self.denied(self.kb.run_skill, *READER, visible)

    def test_unknown_decisions_deny_and_concurrent_revocation_applies_next(self):
        released = self.release()
        for callback in (lambda *_: 1, lambda *_: None, lambda *_: 1 / 0):
            kb = Knowledge(self.store, current=callback)
            self.denied(kb.open, *READER, released)
            self.assertEqual(kb.search(*READER, "frost"), [])

        def revoke(*args):
            self.kb.grant(*READER)
            return True

        client = Knowledge(self.store, current=revoke)
        self.assertEqual(client.open(*READER, released)["text"], LESSON)
        self.denied(client.open, *READER, released)
