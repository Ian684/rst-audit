"""Unit tests for rst-audit."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from rst_audit.analyzer import audit_paths, compare_audits
from rst_audit.cli import main

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


class TestRstAudit(unittest.TestCase):
    def test_clean_sync_passes_strict(self) -> None:
        res = audit_paths([EXAMPLES / "clean_sync.v"])
        self.assertEqual(res["status"], "pass")
        self.assertEqual(main(["audit", str(EXAMPLES / "clean_sync.v"), "--strict", "--fail-on-warn"]), 0)

    def test_buggy_rdc_detects_all_classes(self) -> None:
        res = audit_paths([EXAMPLES / "buggy_rdc_top.v"])
        codes = {f["code"] for f in res["findings"]}
        self.assertIn("RST_RDC", codes)
        self.assertIn("RST_MIXED_POLARITY", codes)
        self.assertIn("RST_MIXED_STYLE", codes)
        self.assertIn("RST_UNRESET_REG", codes)
        self.assertIn("RST_ASYNC_DEASSERT", codes)
        self.assertEqual(main(["audit", str(EXAMPLES / "buggy_rdc_top.v"), "--strict"]), 1)

    def test_compare_regression_exit_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            b = Path(tmp) / "base.json"
            c = Path(tmp) / "cand.json"
            b.write_text(json.dumps(audit_paths([EXAMPLES / "clean_sync.v"])), encoding="utf-8")
            c.write_text(json.dumps(audit_paths([EXAMPLES / "buggy_rdc_top.v"])), encoding="utf-8")
            cmp_res = compare_audits(b, c)
            self.assertGreater(cmp_res["metrics"]["new_findings_count"], 0)
            self.assertEqual(main(["compare", str(b), str(c), "--strict"]), 2)

    def test_structural_module_counted(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            stub = Path(tmp) / "probe.v"
            stub.write_text(
                "module threshold_probe(input clk,a,output y);\n"
                "  buf u0(.A(a), .X(y));\n"
                "endmodule\n",
                encoding="utf-8",
            )
            res = audit_paths([stub])
            self.assertEqual(res["status"], "pass")
            self.assertEqual(res["metrics"]["modules_scanned"], 1)
            self.assertEqual(res["metrics"]["seq_modules"], 0)
            self.assertEqual(res["metrics"]["seq_blocks"], 0)


if __name__ == "__main__":
    unittest.main()
