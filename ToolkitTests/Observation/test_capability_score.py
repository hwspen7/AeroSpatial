from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest


class CapabilityScoreTests(unittest.TestCase):
    def test_frozen_card_has_exact_weights_and_mutation_fraction(self):
        from aerospatial_tools.Observation.capability_score import CARD, load_card

        card = CARD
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
                           text.replace('"weight": 15', '"weight": 16', 1),
                           text.replace('"installed-import-identity",\n          "expected"', '"bash echo passes",\n          "expected"', 1),
                           text.replace('"calibrated-row-scan"', '"uncalibrated-row-scan"', 1)):
                shadow.write_text(broken, encoding="utf-8")
                with self.assertRaises(ValueError):
                    load_card(shadow)

    def test_previously_accepted_additions_are_append_only(self):
        from aerospatial_tools.Observation.capability_score import CARD, load_card

        original = CARD.read_text(encoding="utf-8")
        rows = ("passive-pose-interchange", "visual-place-retrieval",
                "durable-loop-and-revocation", "bounded-durable-route-workload",
                "isolated-installed-visual-sdk", "supported-platform-boundary",
                "ordered-visual-worker-fault")
        with tempfile.TemporaryDirectory() as directory:
            card = Path(directory) / CARD.name
            for name in rows:
                for edit in (False, True):
                    updated = deepcopy(json.loads(original))
                    category = next(c for c in updated["categories"]
                                    if any(row["name"] == name for row in c["gates"]))
                    position = next(i for i, row in enumerate(category["gates"]) if row["name"] == name)
                    if edit:
                        category["gates"][position]["name"] = name + "-edited"
                    else:
                        category["gates"].pop(position)
                    with self.subTest(gate=name, edited=edit):
                        card.write_text(json.dumps(updated), encoding="utf-8")
                        with self.assertRaisesRegex(ValueError, "frozen baseline rows changed"):
                            load_card(card)

    def test_injection_requires_assertion_failure_and_baseline(self):
        from aerospatial_tools.Observation.capability_score import rejects_mutant

        result = dict(passed=False, discovered=1, run=1, skipped=0,
                      errors=0, failures=1, expected=1, expected_failures=0)
        self.assertTrue(rejects_mutant(1, result))
        self.assertFalse(rejects_mutant(1, {**result, "errors":1, "failures":0}))
        self.assertFalse(rejects_mutant(0, result))
        self.assertFalse(rejects_mutant(1, {**result, "skipped":1}))

    def test_registered_faults_target_unique_current_source_and_compile(self):
        from aerospatial_tools.Observation.capability_score import MUTATIONS, mutation_source

        root = Path(__file__).resolve().parents[2]
        for name, (module, original, changed, _) in MUTATIONS.items():
            with self.subTest(mutation=name):
                file = mutation_source(root, module)
                source = file.read_text(encoding="utf-8")
                self.assertEqual(source.count(original), 1)
                self.assertNotEqual(original, changed)
                compile(source.replace(original, changed), str(file), "exec")

    def test_fused_provenance_mutation_rejects_the_false_raw_gnss_claim(self):
        from aerospatial_tools.Observation.capability_score import mutate

        root = Path(__file__).resolve().parents[2]
        evidence = mutate(root, "platform-fused-as-raw")
        self.assertTrue(evidence["baseline_passed"], evidence)
        self.assertTrue(evidence["mutant_red"], evidence)
        self.assertGreaterEqual(evidence["failures"], 1)
        self.assertIsNone(evidence["error"], evidence)
