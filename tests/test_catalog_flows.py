import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import catalog_flows as flows


def response(rows):
    return json.dumps({"defillamaId": "118", "slug": "sky-lending", "totalDataChart": rows}).encode()


class CatalogFlows(unittest.TestCase):
    def test_date_cutoff_and_unknowns(self):
        data = response([[0, 0], [86400, None], [172800, -5], [259200, 4]])
        self.assertEqual(flows.parse(data, "sky-lending", "118", "1970-01-03"),
                         {"1970-01-01": 0, "1970-01-03": -5})
        with self.assertRaises(ValueError):
            flows.parse(data, "sky-lending", "wrong-id", "1970-01-03")
        for rows in [[[0, 4], [0, 6]], [[0, False]], [[2, 3]], [[0, "5"]]]:
            with self.assertRaises(ValueError):
                flows.parse(response(rows), "sky-lending", "118", "1970-01-03")

    def test_migration_halves_disjoint_without_attributing_switch_day(self):
        values = {"2024-09-16": 1, "2024-09-17": 2, "2024-09-18": 3}
        collected = {(flows.PROTOCOLS["SKY"], k): (values if k != "holders" else {}, {"kind": k})
                     for k in flows.KINDS}
        mkr, sky = (flows.project(ticker, collected) for ticker in ["MKR", "SKY"])
        self.assertEqual(mkr["history"], [{"date": "2024-09-16", "revenue": 1, "fees": 1, "holders": None}])
        self.assertEqual(sky["history"], [{"date": "2024-09-18", "revenue": 3, "fees": 3, "holders": None}])
        self.assertEqual(sky["holders_scope"], "mixed")

    def test_retain_previous_utc_timestamp_and_raw_evidence_on_error(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "web").mkdir()
            with patch.object(flows, "ROOT", root), patch.object(flows, "RAW", root / "raw"):
                job = flows.PROTOCOLS["SKY"], "revenue"
                body = response([[0, 12], [86400, 22], [172800, 3]])
                with patch.object(flows, "fetch", return_value=(body, 200)):
                    first, valid = flows.source(job, "1970-01-04", False)
                self.assertEqual(valid["sha256"], hashlib.sha256(body).hexdigest())
                attempts = [OSError("offline"), (response([[0, 14], [172800, 5]]), 200)]
                with patch.object(flows, "fetch", side_effect=attempts):
                    for _ in attempts:
                        values, current = flows.source(job, "1970-01-04", False)
                        self.assertEqual(values, first)
                        self.assertEqual(current["status"], "cached")
                        self.assertIn("refresh_error", current)
                        for k in ("sha256", "retrieved_at", "response_path", "url"):
                            self.assertEqual(current[k], valid[k])
                (root / "web" / valid["response_path"]).write_bytes(b"bad data")
                with self.assertRaises(ValueError):
                    flows.source(job, "1970-01-04", True)

    def test_missing_protocol_is_not_zero(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with patch.object(flows, "ROOT", root), patch.object(flows, "RAW", root / "raw"), \
                    patch.object(flows, "fetch", return_value=(b"Fees for fortube not found", 400)):
                values, meta = flows.source((flows.PROTOCOLS["FOR"], "fees"), "2026-12-19", False)
                self.assertFalse(values)
                self.assertEqual(meta["status"], "unsupported")
                self.assertTrue(meta["response_path"].endswith(".txt"))
