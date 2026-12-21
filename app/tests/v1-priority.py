"""Offline checks for the V1 priority and capacity simulation."""

import json
from pathlib import Path
import sys
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))

from requests_priority import (
    default_policy,
    effective_priority,
    prioritize,
    release_capacity,
    reserve_capacity,
    resume_programme,
    show_capacity,
    simulate_programme,
)


class PriorityTest(unittest.TestCase):
    def setUp(self):
        self.policy = default_policy()
        self.plan = {
            "id": "P", "revision": "P1", "status": "active", "approved": True,
            "grantAvailable": True, "budgets": {"W": 50, "W2": 50},
        }
        self.window = {
            "id": "W", "provider": "fixture", "unit": "credits",
            "startsAt": 100, "endsAt": 200, "amount": 60,
        }
        self.target = {
            "id": "shared", "revision": "T1", "dueAt": 110, "createdAt": 100,
            "tier": "new", "estimatedCost": 15, "classes": ["benefit", "requests"],
            "needIds": ["request-A", "request-B"], "programmes": ["P", "P-other"],
        }
        self.assessment = {
            "id": "A1", "revision": "T1", "policy": self.policy["version"],
            "scores": {"benefit": 80, "completeness": 0, "demand": None},
            "confidence": 75, "guideRevision": "G1", "rationale": "A documented gap",
            "text": "Question originale", "locale": "fr",
            "context": {"type": "relation"}, "intendedUse": "citation",
        }
        self.agent = {"id": "agent", "kind": "agent", "scopes": ["target:prioritize"]}
        self.human = {"id": "human", "kind": "human",
                      "scopes": ["target:prioritize", "target:override"]}

    def reserve(self, rows, *, target=None, window=None, attempt="A", expiry=180, now=120):
        target = self.target if target is None else target
        window = self.window if window is None else window
        return reserve_capacity(
            window, rows, {
                "attemptId": attempt, "targetRevision": target["revision"],
                "planRevision": self.plan["revision"], "payingClass": target["classes"][0],
                "expiresAt": expiry,
            },
            plan=self.plan, target=target, policy=self.policy, now=now,
        )

    def test_unknown_score_dimension_is_rejected_without_recording_an_assessment(self):
        unknown = dict(self.assessment, scores={"benfeit": None})
        with self.assertRaisesRegex(ValueError, "score dimension"):
            prioritize(self.target, unknown, self.policy, now=120, actor=self.agent)
        self.assertNotIn("priorityHistory", self.target)
        accepted = prioritize(self.target, self.assessment, self.policy, now=120, actor=self.agent)
        replay = prioritize(accepted["target"], self.assessment, self.policy, now=120, actor=self.agent)
        self.assertEqual(replay, accepted)

    def simulate(self, targets, *, now=120, windows=None, rows=()):
        return simulate_programme(self.plan, targets, self.policy,
                                   [self.window] if windows is None else windows, rows, now=now)

    def test_positive_path_shared_work_counts_once(self):
        initial = json.dumps(self.target, sort_keys=True)
        priority = prioritize(self.target, self.assessment, self.policy, actor=self.agent, now=120)
        self.assertEqual(priority["effectivePriority"], 40)
        self.assertEqual(priority["knownWeight"], 2)
        assessed = priority["target"]
        self.assertEqual(assessed["priorityHistory"][0]["submitted"], self.assessment)
        self.assertEqual(json.dumps(self.target, sort_keys=True), initial)
        self.assertEqual(
            len(prioritize(assessed, self.assessment, self.policy, actor=self.agent,
                           now=121)["target"]["priorityHistory"]), 1,
        )
        forecast = self.simulate([assessed])
        self.assertEqual(len(forecast["selections"]), 1)
        self.assertEqual(forecast["selections"][0]["amount"], 15)
        self.assertEqual(forecast["programmeCredits"], {"P": ["shared"], "P-other": ["shared"]})
        self.assertNotIn("request-A", json.dumps(forecast))
        receipt = self.reserve([], target=assessed)
        held = receipt["reservations"]
        self.assertEqual(receipt["status"], "reserved")
        self.assertEqual(self.reserve(held, target=assessed)["status"], "replayed")
        with self.assertRaises(ValueError):
            self.reserve(held, target=assessed, expiry=179)
        self.assertEqual(self.reserve(held, target=assessed, attempt="B")["status"], "blocked")
        self.assertEqual(show_capacity(self.window, held, now=120)["available"], 45)
        command = {"attemptId": "A", "receiptId": "R1", "actual": 9, "reason": "Observed"}
        released = release_capacity(held, command, now=130)
        self.assertEqual(released["receipt"]["difference"], -6)
        self.assertEqual(release_capacity(released["reservations"], command, now=131)["status"], "replayed")
        with self.assertRaises(ValueError):
            release_capacity(released["reservations"], dict(command, actual=8), now=131)
        view = show_capacity(self.window, released["reservations"], now=130)
        self.assertEqual((view["available"], view["reserved"], view["committed"]), (51, 0, 9))
        self.assertEqual(held[0]["status"], "pending")
        successor = dict(self.window, id="W2", startsAt=200, endsAt=300)
        self.assertEqual(self.simulate([self.target], windows=[successor], rows=released["reservations"])
                         ["selections"], [])

    def test_unknown_cost_or_capacity_blocks_even_with_zero_cost_available_elsewhere(self):
        unknown = dict(self.target, estimatedCost=None)
        self.assertIn("cost_unknown", self.reserve([], target=unknown)["reasons"])
        self.assertEqual(self.simulate([unknown])["allocations"][0]["unknownCostTargets"], 1)
        zero = dict(self.target, estimatedCost=0)
        self.assertEqual(self.reserve([], target=zero)["reservation"]["amount"], 0)
        view = self.reserve([], target=zero, window=dict(self.window, amount=None))
        self.assertIn("capacity_unknown", view["reasons"])
        view = self.reserve([], target=zero, window=dict(self.window, observedUntil=120))
        self.assertIn("capacity_unknown", view["reasons"])
        self.plan["budgets"]["W"] = None
        self.assertIn("plan_budget_unknown", self.reserve([], target=zero)["reasons"])

    def test_override_expires_without_changing_protected_decision(self):
        override = dict(self.assessment, override={"priority": 95, "reason": "Urgent", "expiresAt": 130})
        with self.assertRaises(ValueError):
            prioritize(self.target, override, self.policy, actor=self.agent, now=120)
        temporary = prioritize(self.target, override, self.policy, actor=self.human, now=120)
        self.assertEqual(temporary["effectivePriority"], 95)
        self.assertEqual(temporary["nextEvaluationAt"], 130)
        self.assertEqual(effective_priority(temporary["target"], self.policy, now=130)
                         ["effectivePriority"], 40)
        ruling = {"priority": 60, "blocksResearch": True, "id": "human-ruling"}
        target = dict(temporary["target"], humanDecision=ruling)
        for now in (129, 130):
            explanation = effective_priority(target, self.policy, now=now)
            self.assertEqual(explanation["humanDecision"], ruling)
            self.assertEqual(explanation["effectivePriority"], 60)
            self.assertIn("human_decision", self.reserve([], target=target, now=now)["reasons"])
        self.assertEqual(target["priorityHistory"][0]["override"]["priority"], 95)
        newer = dict(override, id="A2", override={"priority": 30, "reason": "Updated", "expiresAt": 125})
        revised = prioritize(temporary["target"], newer, self.policy, actor=self.human, now=121)
        self.assertEqual(effective_priority(revised["target"], self.policy, now=125)
                         ["effectivePriority"], 40)

    def test_recovery_retains_uncertain_spend_without_retry(self):
        ledger = self.reserve([])["reservations"]
        self.assertEqual(resume_programme([self.window], ledger, now=121)["pendingIntents"], ["A"])
        ledger[0]["status"] = "running"
        recovery = resume_programme([self.window], ledger, now=125)
        self.assertEqual((recovery["reconciliation"], recovery["pendingIntents"]), (["A"], []))
        self.assertFalse(recovery["canResumeImports"])
        self.assertEqual(ledger[0]["status"], "running")
        unknown = release_capacity(recovery["reservations"], {
            "attemptId": "A", "receiptId": "lost", "actual": None, "reason": "Worker unavailable",
        }, now=130)
        self.assertEqual(show_capacity(self.window, unknown["reservations"], now=131)["reserved"], 15)
        successor = dict(self.window, id="W2", startsAt=200, endsAt=300)
        self.assertEqual(show_capacity(successor, unknown["reservations"], now=200)["status"],
                         "reconciliation_required")
        self.assertEqual(show_capacity(dict(successor, scope="separate"),
                                       unknown["reservations"], now=200)["status"], "available")
        late = release_capacity(unknown["reservations"], {
            "attemptId": "A", "receiptId": "received", "actual": 65, "reason": "Late observation",
        }, now=200)
        self.assertEqual(late["receipt"]["difference"], 50)
        self.assertEqual(show_capacity(self.window, late["reservations"], now=200)["overrun"], 5)
        self.assertTrue(resume_programme([successor], late["reservations"], now=201)["canResumeImports"])
        self.assertEqual(len(late["reservation"]["releases"]), 2)

    def test_tiers_allocation_and_holds_are_deterministic(self):
        targets = [
            dict(self.target, id="new-benefit", classes=["benefit"]),
            dict(self.target, id="review", tier="rights_review", classes=["exploration"]),
            dict(self.target, id="recheck", tier="recheck", classes=["requests"]),
            dict(self.target, id="held", tier="rights_review", held=True),
        ]
        forecast = self.simulate(targets)
        self.assertEqual(forecast, self.simulate(list(reversed(targets))))
        self.assertEqual([row["targetId"] for row in forecast["selections"]],
                         ["review", "recheck", "new-benefit"])
        self.assertIn("held", forecast["blocked"][0]["windows"]["W"])
        allocation = forecast["allocations"][0]
        self.assertEqual(allocation["byPayingClass"]["exploration"], 15)
        self.assertEqual(allocation["planBudgetRemaining"], 5)
        constrained = self.simulate([*targets, dict(self.target, id="unfunded")])
        self.assertEqual(constrained["allocations"][0]["expectedShortfall"], 10)
        future = dict(self.target, dueAt=160)
        self.assertEqual(self.simulate([future])["selections"][0]["at"], 160)
        self.assertIn("authorityExpiresAt_expired",
                      self.reserve([], target=dict(self.target, authorityExpiresAt=120))["reasons"])
        self.plan["grantAvailable"] = None
        self.assertIn("plan_grant_unavailable_or_unknown", self.reserve([])["reasons"])


if __name__ == "__main__":
    unittest.main()
