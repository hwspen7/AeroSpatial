from pathlib import Path
import tempfile
import unittest


class CapabilityScoreTests(unittest.TestCase):
    def test_frozen_card_has_exact_weights_and_mutation_fraction(self):
        from aerospatial_tools.Observation.capability_score import load_card

        card = Path("Docs/ReleaseEngineering/engine-capability-scorecard.md")
        categories = load_card(card)
        self.assertEqual(tuple(category.weight for category in categories), (15, 20, 20, 15, 15, 10, 5))
        self.assertGreaterEqual(sum(len(c.gates) for c in categories), 42)
        for c in categories:
            self.assertGreaterEqual(len(c.gates), 6)
        self.assertGreaterEqual(sum(g.mutation for c in categories for g in c.gates) * 5,
                                sum(len(c.gates) for c in categories))
        text = card.read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as temp:
            shadow = Path(temp) / card.name
            for broken in (text.replace("run=44", "run=1", 1),
                           text.replace("Runtime architecture (15)", "Runtime architecture (16)", 1),
                           text.replace("audit-gate installed-import-identity", "bash echo passes", 1),
                           text.replace("| calibrated-row-scan |", "| uncalibrated-row-scan |", 1)):
                shadow.write_text(broken, encoding="utf-8")
                with self.assertRaises(ValueError):
                    load_card(shadow)

    def test_injection_requires_assertion_failure_and_baseline(self):
        from aerospatial_tools.Observation.capability_score import rejects_mutant

        result = dict(passed=False, discovered=1, run=1, skipped=0,
                      errors=0, failures=1, expected=1, expected_failures=0)
        self.assertTrue(rejects_mutant(1, result))
        self.assertFalse(rejects_mutant(1, {**result, "errors":1, "failures":0}))
        self.assertFalse(rejects_mutant(0, result))
        self.assertFalse(rejects_mutant(1, {**result, "skipped":1}))
