"""Private learning and retention checks with synthetic workshop examples."""

from dataclasses import replace
import json
import unittest

from craft_knowledge.core import Knowledge
from craft_knowledge.learning import Learning, Scope
from craft_knowledge.selection import External
from craft_knowledge.store import Store


DAY = 86400


class LearningTests(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.denied = set()
        self.store = Store()
        self.s = Scope("alex", "maintenance", "north", "support", "fact")
        scopes = [self.s, replace(self.s, domain="finance")]
        scopes.extend(replace(self.s, purpose=p) for p in ("manual", "assisted", "automatic"))
        origins = set("m@1 m@2 m@3 other@2 x@1 x@2 i@1 i@2 i@3 i@4 f@1".split())
        rights = External(lambda: frozenset((s, o) for s in scopes for o in origins - self.denied))
        self.learn = Learning(self.store, clock=lambda: self.now, permitted=rights)
        self.learn.configure(self.s)

    def test_external_switch_is_atomic_across_learning_sources(self):
        x = self.learn.observe(self.s, "first", "m@1", "First")
        y = self.learn.observe(self.s, "next", "m@2", "Second")
        choices = iter(["m@1", "m@2"])
        self.learn.permitted = External(lambda: frozenset({(self.s, next(choices))}))
        self.assertEqual([item["key"] for item in self.learn.list(self.s)], [x])
        self.assertEqual([item["key"] for item in self.learn.list(self.s)], [y])
        self.learn.permitted = lambda *_: True
        with self.assertRaises(PermissionError):
            self.learn.list(self.s)

    def test_exact_grant_for_each_dimension(self):
        self.learn.observe(self.s, "e1", "m@1", "One")
        for field in ("actor", "domain", "customer", "purpose", "data_class"):
            other = replace(self.s, **{field: "different"})
            with self.assertRaises(PermissionError):
                self.learn.observe(other, "e1", "m@1", "Two")
            self.learn.configure(other)
            self.assertEqual(self.learn.list(other), [])
            for invalid in ("", "*", "  ", None):
                with self.assertRaises(ValueError):
                    replace(self.s, **{field: invalid})

    def test_manual_assisted_and_automatic_do_not_publish(self):
        for mode, status in (("manual", "pending"), ("assisted", "pending"),
                             ("automatic", "automatic")):
            s = replace(self.s, purpose=mode)
            self.learn.configure(s, mode=mode)
            if mode == "manual":
                self.assertIsNone(self.learn.observe(s, "e1", "m@1", "Use a gauge"))
            key = self.learn.observe(s, "e1", "m@1", "Use a gauge", explicit=mode == "manual")
            self.assertEqual(self.learn.list(s)[0]["status"], status)
            with self.assertRaises(PermissionError):
                self.learn.approved(s, key)
            self.learn.review(s, key, "accept")
            self.assertEqual(self.learn.approved(s, key), "Use a gauge")
        self.assertNotIn("core", self.store.read())

    def test_replays_and_copies_do_not_create_independent_sources(self):
        for n in range(10):
            key = self.learn.observe(self.s, str(n), "m@1", "Use a gauge")
        self.assertIsNone(self.learn.observe(self.s, "9", "other@2", "Changed text"))
        self.assertEqual(self.learn.list(self.s)[0]["origins"], ["m@1"])
        self.assertEqual(key, self.learn.observe(self.s, "10", "x@1", "Use  a GAUGE"))
        self.assertEqual(len(self.learn.list(self.s)), 1)
        self.assertEqual(self.learn.list(self.s)[0]["origins"], ["m@1", "x@1"])
        self.learn.review(self.s, key, "reject")
        self.learn.configure(self.s, mode="automatic")
        self.assertIsNone(self.learn.observe(self.s, "11", "x@1", "use a gauge"))
        self.assertIsNone(self.learn.observe(self.s, "9", "x@1", "Changed proposal"))
        self.assertEqual(self.learn.list(self.s), [])

    def test_privacy_controls_are_independent(self):
        self.assertFalse(self.learn.record(self.s, "e1", "m@1", "Private question"))
        key = self.learn.observe(self.s, "e1", "m@1", "Use a gauge")
        self.learn.review(self.s, key, "accept")
        self.learn.configure(self.s, recording=True)
        self.learn.stop(self.s)
        self.assertTrue(self.learn.record(self.s, "e2", "m@2", "Second question"))
        self.assertIsNone(self.learn.observe(self.s, "e2", "m@2", "Do not learn", explicit=True))
        self.assertEqual(self.learn.approved(self.s, key), "Use a gauge")
        self.learn.configure(self.s, recording=False)
        self.assertFalse(self.learn.record(self.s, "e3", "m@3", "Third question"))
        state = json.dumps(self.store.read())
        self.assertIn("Second question", state)
        for text in ("Private question", "Third question", "Do not learn"):
            self.assertNotIn(text, state)
        self.learn.forget_origin(self.s, "m@2")
        self.assertNotIn("Second question", json.dumps(self.store.read()))
        self.learn.configure(self.s, recording=True)
        self.assertFalse(self.learn.record(self.s, "e2", "m@2", "Second question"))

    def test_atomic_retention_boundaries(self):
        self.learn.configure(self.s, recording=True)
        self.learn.record(self.s, "e1", "m@1", "Private question")
        self.learn.observe(self.s, "e1", "m@1", "Temporary draft")
        keep = self.learn.observe(self.s, "e2", "m@2", "Approved")
        self.learn.review(self.s, keep, "accept")
        self.learn.simulate(self.s, "exact", "hit", units=7)
        self.now = 30 * DAY
        self.learn.purge()
        self.assertNotIn("Private question", json.dumps(self.store.read()))
        self.assertEqual([x["kind"] for x in self.learn.diagnostics(self.s)], ["resource"])
        self.now = 90 * DAY
        self.assertEqual(len(self.learn.list(self.s)), 1)
        self.learn.configure(self.s, days={"proposal": 200})
        self.assertNotIn("Temporary draft", json.dumps(self.store.read()))
        self.now = 180 * DAY
        self.learn.purge()
        self.assertEqual(self.learn.diagnostics(self.s), [])
        self.assertEqual(self.learn.approved(self.s, keep), "Approved")

    def test_invalid_settings_cannot_widen_policy(self):
        for settings in (dict(mode="all"), dict(recording=1), dict(research="external"),
                         dict(days={"proposal": True}), dict(days={"unknown": 1}),
                         dict(days={"recording": -1})):
            with self.assertRaises(ValueError):
                self.learn.configure(self.s, **settings)
        self.assertFalse(self.learn.record(self.s, "e1", "m@1", "Secret"))

    def test_lost_permission_and_erasure(self):
        self.learn.configure(self.s, recording=True)
        self.learn.record(self.s, "e1", "m@1", "Private question")
        key = self.learn.observe(self.s, "e1", "m@1", "Use a gauge")
        self.learn.review(self.s, key, "accept")
        self.denied.add("m@1")
        self.assertEqual(self.learn.list(self.s), [])
        self.assertFalse(self.learn.record(self.s, "e2", "m@1", "Another"))
        self.assertIsNone(self.learn.observe(self.s, "e3", "m@1", "Another"))
        with self.assertRaises(PermissionError):
            self.learn.approved(self.s, key)
        self.learn.forget(self.s, key)
        self.denied.clear()
        for text in ("m@1", "Private question", "Use a gauge"):
            self.assertNotIn(text, json.dumps(self.store.read()))
        self.assertIsNone(self.learn.observe(self.s, "e4", "m@1", "Use a gauge"))

    def test_domain_glossary_gap_and_private_outcome_history(self):
        other = replace(self.s, domain="finance")
        self.learn.configure(other)
        self.learn.observe(other, "e1", "f@1", "Invoice number", term="ID")
        gap = self.learn.observe(self.s, "e1", "i@1", "What is ID?", term="ID", kind="gap")
        self.learn.observe(self.s, "e2", "i@2", "Fit failed", term="ID", kind="failure")
        self.learn.observe(self.s, "e3", "i@3", "Fit succeeded", term="ID", kind="success")
        answer = self.learn.observe(self.s, "e4", "i@4", "Inner diameter", term="id")
        self.learn.review(self.s, answer, "accept")
        items = self.learn.list(self.s, term="ID")
        self.assertEqual(items[0]["status"], "superseded")
        self.assertIn(gap, items[-1]["related"])
        self.assertEqual([it["kind"] for it in items], ["gap", "failure", "success", "statement"])
        self.assertEqual(self.learn.list(other, term="id")[0]["text"], "Invoice number")
        self.denied.add("i@1")
        self.assertNotIn(gap, self.learn.list(self.s)[-1]["related"])

    def test_unrelated_interview_conflict_and_correction(self):
        key = self.learn.observe(self.s, "e1", "i@1", "Always closed", term="valve")
        self.learn.review(self.s, key, "accept")
        self.learn.configure(self.s, mode="automatic")
        other = self.learn.observe(self.s, "e2", "x@1", "Always open", term="valve")
        self.assertTrue(all(x["status"] == "conflict" for x in self.learn.list(self.s)))
        self.learn.review(self.s, other, "accept")
        with self.assertRaises(PermissionError):
            self.learn.approved(self.s, key)
        new = self.learn.observe(self.s, "e3", "x@2", "Open only in summer",
                                 term="valve", replaces=other)
        self.learn.review(self.s, new, "accept")
        self.assertEqual(self.learn.approved(self.s, new), "Open only in summer")
        historical = self.learn.list(self.s)[1]
        self.assertEqual((historical["text"], historical["status"]), ("Always open", "superseded"))
        with self.assertRaises(PermissionError):
            self.learn.review(self.s, other, "accept")
        self.now += 91 * DAY
        self.assertEqual(len(self.learn.list(self.s)), 3)

    def test_exception_requires_review_even_in_automatic_mode(self):
        self.learn.configure(self.s, mode="automatic")
        self.learn.observe(self.s, "e1", "m@1", "Use a gauge", kind="rule", term="checks")
        self.learn.observe(self.s, "e2", "m@2", "Skip once", kind="exception", term="checks")
        self.assertEqual([x["status"] for x in self.learn.list(self.s)], ["conflict", "conflict"])

    def test_search_diagnostics_are_private_and_no_denial_fallback(self):
        failures = ["denied", "missing", "ignored_evidence", "unsupported_answer",
                    "ocr_error", "search_error"]
        for mode in ("strict", "knowledge_first", "open"):
            self.learn.configure(self.s, research=mode)
            for profile in ("exact", "semantic"):
                for outcome in failures + ["hit"]:
                    result = self.learn.simulate(self.s, profile, outcome, external_allowed=True)
                    self.assertEqual(result, "internal" if outcome == "hit" else "unavailable")
                    log = self.learn.diagnostics(self.s)[-2]
                    self.assertEqual(log["outcome"], outcome)
                    self.assertEqual(log["simulated"], (mode != "strict" and outcome == "missing")
                                     or (mode == "open" and outcome == "hit"))
            self.learn.simulate(self.s, "exact", "missing")
            self.assertFalse(self.learn.diagnostics(self.s)[-2]["simulated"])
        self.assertEqual(self.learn.list(self.s), [])


class LinkedLearningTests(unittest.TestCase):
    def setUp(self):
        self.store = Store()
        self.kb = Knowledge(self.store)
        self.learn = Learning(self.store, knowledge=self.kb)
        self.s = Scope("alex", "maintenance", "north", "support", "fact")
        self.learn.configure(self.s, recording=True)
        self.source = ("alex", "maintenance", "north")
        self.target = ("sam", "operations", "south")
        self.kb.grant(*self.source, "read", "write", "derive", "share")
        self.kb.grant("alex", "operations", "south", "approve")
        self.kb.grant(*self.target, "read", "write", "list", "run")
        self.origin = self.kb.add(*self.source, "Frozen intake", source="manual", revision="v1")
        self.text = "Check the valve model"
        self.learn.record(self.s, "evt", self.origin, "Private question")
        self.key = self.learn.observe(self.s, "evt", self.origin, self.text, term="valve")

    def release(self):
        self.learn.review(self.s, self.key, "accept")
        release = self.learn.propose(self.s, self.key, "operations", "south")
        self.assertEqual(self.kb.search(*self.target, "valve"), [])
        self.kb.approve("alex", release, reviewed=True)
        self.assertEqual(self.kb.open(*self.target, release)["text"], self.text)
        return release

    def test_repeated_alternative_preserves_reviewed_release(self):
        alt = "Inspect the housing"
        # Use a later sorting ID so the approved item is visited first.
        from unittest.mock import patch
        from uuid import UUID
        with patch("craft_knowledge.learning.uuid4", return_value=UUID(int=2**128 - 1)):
            other = self.learn.observe(self.s, "alt", self.origin, alt, term="valve")
        release = self.release()
        repeated = self.learn.observe(self.s, "repeat", self.origin, alt, term="valve")
        self.assertEqual(repeated, other)
        self.assertEqual(self.kb.open(*self.target, release)["text"], self.text)

    def test_exact_revision_and_scope_even_after_reload(self):
        with self.assertRaises(PermissionError):
            self.learn.propose(self.s, self.key, "operations", "south")
        with self.assertRaises(PermissionError):
            Learning(self.store).list(self.s)
        with self.assertRaises(ValueError):
            Learning(Store(), knowledge=self.kb)
        other = replace(self.s, domain="operations")
        self.learn.configure(other)
        self.assertIsNone(self.learn.observe(other, "e2", self.origin, "Unrelated"))
        self.release()
        self.kb.correct("alex", self.origin, "Dry intake", revision="v2")
        self.assertEqual(self.learn.list(self.s), [])
        self.assertEqual(self.kb.search(*self.target, "valve"), [])
        with self.assertRaises(PermissionError):
            self.learn.propose(self.s, self.key, "operations", "south")

    def test_access_loss_hides_private_item_but_keeps_separately_approved_release(self):
        release = self.release()
        self.kb.grant(*self.source, "read")
        self.assertEqual(self.learn.list(self.s), [])
        with self.assertRaises(PermissionError):
            self.learn.approved(self.s, self.key)
        self.assertFalse(self.learn.record(self.s, "e3", self.origin, "No permission"))
        self.assertEqual(self.kb.open(*self.target, release)["text"], self.text)

    def test_forget_private_lesson_removes_release_skill_and_recording(self):
        release = self.release()
        skill = self.kb.add_skill("sam", release, "Valve check")
        self.learn.forget(self.s, self.key)
        self.assertEqual(self.kb.skills(*self.target), [])
        with self.assertRaises(PermissionError):
            self.kb.run_skill(*self.target, skill)
        state = json.dumps(self.store.read())
        for value in (release, skill, self.text, "Private question"):
            self.assertNotIn(value, state)
        self.assertIn(self.origin, state)
        self.assertIsNone(self.learn.observe(self.s, "evt2", self.origin, self.text))

    def test_forget_source_removes_all_linked_material(self):
        release = self.release()
        self.kb.forget("alex", self.origin)
        self.assertEqual(self.learn.list(self.s), [])
        self.assertEqual(self.kb.search(*self.target, "valve"), [])
        state = json.dumps(self.store.read())
        for value in (self.origin, release, self.text, "Private question"):
            self.assertNotIn(value, state)

    def test_correction_suspends_release_and_forbids_reusing_old_approval(self):
        release = self.release()
        skill = self.kb.add_skill("sam", release, "Valve check")
        self.learn.observe(self.s, "evt2", self.origin, "Check the regulator",
                           term="valve", replaces=self.key)
        self.assertEqual(self.kb.skills(*self.target), [])
        for method, args in [(self.kb.open, (*self.target, release)),
                             (self.kb.run_skill, (*self.target, skill)),
                             (self.learn.propose, (self.s, self.key, "operations", "south"))]:
            with self.assertRaises(PermissionError):
                method(*args)

    def test_multi_origin_proposal_cannot_bypass_review(self):
        other = self.kb.add(*self.source, "Another intake", source="guide", revision="v1")
        self.learn.observe(self.s, "evt2", other, self.text, term="valve")
        self.learn.review(self.s, self.key, "accept")
        with self.assertRaises(PermissionError):
            self.learn.propose(self.s, self.key, "operations", "south")

    def test_access_change_during_projection_applies_on_the_next_read(self):
        def mutate(scope, origin):
            self.kb.grant(*self.source, "read")
            return True

        concurrent = Learning(self.store, knowledge=self.kb, permitted=mutate)
        self.assertEqual(concurrent.list(self.s)[0]["text"], self.text)
        self.assertEqual(concurrent.list(self.s), [])

    def test_one_decision_per_source_and_one_time_per_learning_operation(self):
        other = self.learn.observe(self.s, "evt2", self.origin, "Check the seal")
        seen, times = [], []

        def permit(scope, origin):
            seen.append(origin)
            return len(seen) == 1

        def clock():
            times.append(True)
            return self.store_time

        self.store_time = self.store.read()["learning"][self.s.key]["items"][other]["at"]
        client = Learning(self.store, knowledge=self.kb, clock=clock, permitted=permit)
        self.assertEqual(len(client.list(self.s)), 2)
        self.assertEqual(seen, [self.origin])
        self.assertEqual(len(times), 1)
        self.assertEqual(client.list(self.s), [])
        self.assertEqual(seen, [self.origin, self.origin])
        self.assertEqual(len(times), 2)

    def test_background_proposal_uses_one_admission_and_a_restart_requires_another(self):
        calls = []

        def guard(*args):
            calls.append(True)
            return len(calls) == 1

        self.learn.review(self.s, self.key, "accept")
        client = Learning(self.store, knowledge=Knowledge(self.store, guard=guard))
        self.assertTrue(client.propose(self.s, self.key, "operations", "south"))
        with self.assertRaises(PermissionError):
            client.propose(self.s, self.key, "operations", "south")
        self.assertEqual(len(calls), 2)

    def test_denied_share_has_no_partial_effect(self):
        self.learn.review(self.s, self.key, "accept")
        self.kb.grant(*self.source, "read", "derive")
        before = self.store.read()
        with self.assertRaises(PermissionError):
            self.learn.propose(self.s, self.key, "operations", "south")
        self.assertEqual(self.store.read(), before)

    def test_rejected_draft_will_not_reappear_under_automatic_policy(self):
        self.learn.review(self.s, self.key, "accept")
        draft = self.learn.propose(self.s, self.key, "operations", "south")
        self.learn.review(self.s, self.key, "reject")
        self.learn.configure(self.s, mode="automatic")
        with self.assertRaises(PermissionError):
            self.kb.approve("alex", draft, reviewed=True)
        self.assertIsNone(self.learn.observe(self.s, "evt2", self.origin, self.text))
        self.assertIsNone(self.learn.observe(self.s, "evt2", self.origin, "Altered"))
        self.assertEqual(self.learn.list(self.s), [])
