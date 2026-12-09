import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "native"))
from context_profile import apply_capture, effective
from engine import assess, TARGET


class CaptureTests(unittest.TestCase):
    def test_payment_method_is_separate_from_budget(self):
        budget = apply_capture({}, {"confirmed":{"budget":50000}})
        self.assertEqual(effective(budget), {"budget":50000})
        financed = apply_capture(budget, {"confirmed":{"lender":"bank or credit union"}})
        self.assertEqual(financed["payment"], "finance")
        cash = apply_capture(financed, {"confirmed":{"payment":"cash"}})
        self.assertEqual(cash, {"budget":50000, "payment":"cash"})

    def test_outback_example(self):
        fields = dict(drive="AWD", transmission="automatic", seats=4, cargo="roomy",
                      max_miles=130000, cash=11000, budget=12000, payment="cash")
        raw = apply_capture({}, {"confirmed": fields})
        self.assertEqual(raw, fields)
        result = assess(TARGET, effective(raw))
        self.assertEqual((result["score"], result["matches"], result["total"]), (100, 5, 5))
        self.assertEqual(result["financial"], "Cash covers asking price")
        del raw["payment"]
        self.assertEqual(assess(TARGET, raw)["financial"], "Cash covers asking price")
        raw["cash"] = 500
        self.assertFalse(assess(TARGET, raw)["blocked"])

    def test_inference_confirmation_and_withdrawal(self):
        raw = apply_capture({}, {"estimated":{"budget":12000, "drive":"AWD", "cargo":"roomy"}})
        self.assertEqual(effective(raw), {"drive":"AWD", "cargo":"roomy"})
        fixed = apply_capture(raw, {"confirmed":{"drive":"FWD", "cargo":None}})
        self.assertEqual(fixed, {"drive":"FWD"})
        self.assertEqual(apply_capture(fixed, {"estimated":{"drive":"AWD"}}), fixed)

    def test_lifestyle_survives_turns_without_manufacturing_preferences(self):
        raw = apply_capture({}, {"context":{"relationships":"Has a boyfriend."}})
        self.assertEqual(effective(raw), {})
        updated = apply_capture(raw, {"confirmed":{"seats":3}})
        self.assertEqual(updated["_context"], raw["_context"])
        self.assertEqual(apply_capture(updated, {"context":{"relationships":None}}), {"seats":3})

    def test_volunteered_context_merges_corrects_and_withdraws(self):
        raw = apply_capture({"_context":{"other_context":"Collects maps."}}, {
            "volunteered_context":{"add":["Likes purple.", "Collects maps."]}})
        self.assertEqual(raw["volunteered_context"], ["Collects maps.", "Likes purple."])
        raw = apply_capture(raw, {"volunteered_context":{"remove":["Likes purple."],"add":["Likes teal."]}})
        self.assertEqual(raw["volunteered_context"], ["Collects maps.", "Likes teal."])
        self.assertEqual(effective(raw), {})
