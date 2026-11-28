"""Verificações do motor: executar `py -m unittest discover -s tests -v` em web/.

Os hashes de referência foram calculados dos cinco CSV originais, sem os modificar.
São hashes de listas JSON canónicas (todas as células como strings), não dos bytes
do ficheiro; assim, BOM/terminadores de linha não afetam a comparação.
"""

import csv
import hashlib
import io
import json
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simulador import GROUPS, POPULATION_N, _interval, run_simulation


GOLDEN_CSV = {
    "population_csv": "5049b5cc2df00c36381db9ceaf0ceeff737682d89234f73de1f6bb00777e31e6",
    "sample_aleatoria_simples_csv": "a05b654743639e07bb48d8ca7baaec64c25fcfab2a6fba5b26ab7faa4a3b74fc",
    "sample_estratificada_idade_csv": "f2630ae780f4c956b0ca95b1b136e8d9a9ce99378ea5b1b9c4ac644c6e2e06ce",
    "sample_conveniencia_csv": "367643d9322d75478f05d020d66002ea9f726a3f195d339024689080fb880654",
    "repetitions_csv": "b15aae925be338265df67760418c3c372ebc93f18a8c2a8475a1654c0b90327d",
}


def read_export(text):
    return list(csv.DictReader(io.StringIO(text.lstrip("\ufeff"), newline=""), delimiter=";"))


class SimulationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.default = run_simulation()
        cls.repeated = run_simulation(repetitions=1000)

    def test_default_summary_matches_original_results(self):
        result = self.default
        self.assertEqual(result["population"]["lentidao_pct"], 38.4)
        self.assertEqual(result["population"]["leitura_pct"], 28.9)
        self.assertEqual(result["population"]["dispositivos"], {"telemovel": 476, "computador": 524})
        expected = {
            "aleatoria_simples": (36, 34, {"18-29": 27, "30-44": 34, "45-59": 25, "60+": 14}),
            "estratificada_idade": (36, 31, {"18-29": 30, "30-44": 35, "45-59": 25, "60+": 10}),
            "conveniencia": (17, 17, {"18-29": 29, "30-44": 34, "45-59": 29, "60+": 8}),
        }
        for method, (slow, reading, groups) in expected.items():
            sample = result["samples"][method]
            self.assertEqual(sample["lentidao_n"], slow)
            self.assertEqual(sample["leitura_n"], reading)
            self.assertEqual(sample["grupos"], groups)
            self.assertAlmostEqual(sample["erro_lentidao_pp"], slow - 38.4)
            self.assertAlmostEqual(sample["erro_leitura_pp"], reading - 28.9)

    def test_all_exported_records_match_original_csvs_including_order(self):
        for export, expected_digest in GOLDEN_CSV.items():
            with self.subTest(export=export):
                text = self.repeated["exports"][export]
                self.assertTrue(text.startswith("\ufeff"))
                rows = read_export(text)
                self.assertTrue(all("FICTÍCIOS" in row.pop("natureza_dados") for row in rows))
                canonical = json.dumps(rows, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
                self.assertEqual(hashlib.sha256(canonical.encode()).hexdigest(), expected_digest)

    def test_all_supported_sizes_preserve_exact_allocation_and_unique_ids(self):
        for n in range(20, 501, 20):
            with self.subTest(n=n):
                result = run_simulation(sample_n=n, seed=19)
                allocation = result["allocation"]
                self.assertEqual(sum(allocation.values()), n)
                for group, size in GROUPS:
                    self.assertEqual(allocation[group] * POPULATION_N, size * n)
                self.assertEqual(result["samples"]["estratificada_idade"]["grupos"], allocation)
                for sample in result["samples"].values():
                    self.assertEqual(sample["n"], n)
                    self.assertEqual(len(sample["ids"]), n)
                    self.assertEqual(len(set(sample["ids"])), n)
                    self.assertEqual(sum(sample["dispositivos"].values()), n)
                    self.assertEqual(sum(sample["grupos"].values()), n)
                self.assertEqual(result["samples"]["conveniencia"]["dispositivos"], {"computador": n})

    def test_seed_changes_only_random_selections(self):
        changed = run_simulation(seed=99999999)
        self.assertEqual(changed["population"], self.default["population"])
        self.assertEqual(changed["exports"]["population_csv"], self.default["exports"]["population_csv"])
        self.assertEqual(changed["samples"]["conveniencia"], self.default["samples"]["conveniencia"])
        for method in ("aleatoria_simples", "estratificada_idade"):
            self.assertNotEqual(changed["samples"][method]["ids"], self.default["samples"][method]["ids"])
        self.assertEqual(run_simulation(seed=0), run_simulation(seed=0))

    def test_preview_records_match_selected_ids_full_csv_and_population(self):
        configurations = [self.default, run_simulation(sample_n=20, seed=0),
                          run_simulation(sample_n=500, seed=99999999)]
        for result in configurations:
            population = {row["id"]: row for row in read_export(result["exports"]["population_csv"])}
            for method, preview in result["sample_preview"].items():
                with self.subTest(n=result["config"]["sample_n"], method=method):
                    self.assertEqual(len(preview), 12)
                    self.assertEqual([row["id"] for row in preview], result["samples"][method]["ids"][:12])
                    exported = read_export(result["exports"][f"sample_{method}_csv"])
                    for shown, complete in zip(preview, exported):
                        self.assertEqual(set(shown), {"id", "grupo_etario", "dispositivo", "lentidao", "leitura"})
                        for field, value in shown.items():
                            self.assertEqual(str(value), complete[field])
                            self.assertEqual(str(value), population[shown["id"]][field])
                        self.assertIs(type(shown["lentidao"]), int)
                        self.assertIs(type(shown["leitura"]), int)
                        self.assertIn(shown["lentidao"], (0, 1))
                        self.assertIn(shown["leitura"], (0, 1))

    def test_margin_uses_requested_quantile_and_finite_population_correction(self):
        # Valor independente usando z95 de referência, não a mesma função NormalDist.
        expected = 100 * 1.959963984540054 * math.sqrt(0.25 / 100 * 900 / 999)
        margin = self.default["margin"]
        self.assertAlmostEqual(margin["margin_pp"], expected, places=10)
        self.assertAlmostEqual(margin["srs"]["lower"], 36 - expected)
        self.assertAlmostEqual(margin["srs"]["upper"], 36 + expected)
        self.assertTrue(margin["srs"]["contains"])
        self.assertTrue(margin["srs"]["valid"])
        for confidence, z in ((90, 1.6448536269514722), (99, 2.5758293035489004)):
            self.assertAlmostEqual(run_simulation(confidence=confidence)["margin"]["z"], z)

    def test_convenience_interval_always_marked_invalid_not_stratified(self):
        margin = self.default["margin"]
        bad = margin["convenience_invalid"]
        self.assertAlmostEqual(bad["lower"], 17 - margin["margin_pp"])
        self.assertFalse(bad["contains"])
        self.assertFalse(bad["valid"])
        self.assertIn("exclui", margin["invalid_reason"])
        # Coincidir numericamente com o valor populacional não torna a regra válida.
        self.assertEqual(_interval(38.4, 2, 38.4, False),
                         {"lower": 36.4, "upper": 40.4, "contains": True, "valid": False})
        self.assertNotIn("estratificada_idade", margin)

    def test_clipping_is_applied_to_bounds_only(self):
        self.assertEqual(_interval(2, 9, 3, True),
                         {"lower": 0.0, "upper": 11, "contains": True, "valid": True})
        self.assertEqual(_interval(98, 9, 97, True),
                         {"lower": 89, "upper": 100.0, "contains": True, "valid": True})
        self.assertTrue(_interval(10, 3, 7, True)["contains"])
        self.assertTrue(_interval(10, 3, 13, True)["contains"])
        margin = run_simulation(sample_n=20, confidence=99)["margin"]
        self.assertEqual(margin["convenience_invalid"]["lower"], 0)
        self.assertGreater(margin["margin_pp"], self.default["margin"]["margin_pp"])

    def test_more_people_reduce_margin_higher_confidence_increases_it(self):
        margins = [run_simulation(sample_n=n)["margin"]["margin_pp"] for n in (20, 100, 500)]
        self.assertGreater(margins[0], margins[1])
        self.assertGreater(margins[1], margins[2])
        margins = [run_simulation(confidence=c)["margin"]["margin_pp"] for c in (90, 95, 99)]
        self.assertLess(margins[0], margins[1])
        self.assertLess(margins[1], margins[2])

    def test_repetitions_match_original_results_and_only_srs_has_coverage(self):
        expected = {"aleatoria_simples": (38.413, 3.757), "estratificada_idade": (38.396, 3.7068)}
        for method, (average, mae) in expected.items():
            repeated = self.repeated["repetitions"][method]
            self.assertEqual(repeated["count"], 1000)
            self.assertEqual(len(repeated["estimates_pct"]), 1000)
            self.assertAlmostEqual(repeated["mean_pct"], average)
            self.assertAlmostEqual(repeated["mae_pp"], mae)
        srs = self.repeated["repetitions"]["aleatoria_simples"]
        margin = self.repeated["margin"]["margin_pp"]
        expected_count = sum(value - margin <= 38.4 <= value + margin for value in srs["estimates_pct"])
        self.assertEqual(srs["coverage_count"], expected_count)
        self.assertEqual(srs["coverage"], expected_count / 1000)
        self.assertIsNone(self.repeated["repetitions"]["estratificada_idade"]["coverage"])
        self.assertIsNone(self.repeated["repetitions"]["estratificada_idade"]["coverage_count"])
        self.assertNotIn("conveniencia", self.repeated["repetitions"])
        self.assertEqual(self.default["repetitions"], {})
        self.assertEqual(read_export(self.default["exports"]["repetitions_csv"]), [])
        self.assertEqual(self.default["samples"], self.repeated["samples"])

    def test_invalid_input_including_empty_floats_and_bools(self):
        cases = {
            "sample_n": [None, "", "100", 100.0, True, False, 0, 10, 30, 110, 501, 520, [], {}],
            "seed": [None, "", "0", 0.0, True, False, -1, 100000000],
            "confidence": [None, "", "95", 95.0, True, False, 80, 96],
            "repetitions": [None, "", "1000", 1000.0, True, False, -1, 1, 500],
        }
        for parameter, values in cases.items():
            for value in values:
                with self.subTest(parameter=parameter, value=value):
                    with self.assertRaises(ValueError):
                        run_simulation(**{parameter: value})

    def test_output_serializable_exports_labelled_and_metadata_reproducible(self):
        self.assertEqual(json.loads(json.dumps(self.default, ensure_ascii=False)), self.default)
        metadata = json.loads(self.default["exports"]["metadata_json"])
        self.assertEqual(metadata["config"], self.default["config"])
        self.assertEqual(metadata["streams"]["availability"], 20261127)
        self.assertIn("fictícios", metadata["nature"])
        self.assertEqual(len(read_export(self.default["exports"]["population_csv"])), 1000)
        self.assertEqual(self.default["population_by_device"]["computador"]["lentidao_n"], 87)
        self.assertEqual(self.default["population_by_device"]["telemovel"]["lentidao_n"], 297)


if __name__ == "__main__":
    unittest.main()
