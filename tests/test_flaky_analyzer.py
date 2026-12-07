import tempfile
import unittest
from pathlib import Path

from flaky_analyzer.analyzer import evaluate_flakiness, render_quarantine_markdown
from flaky_analyzer.cli import main


def _write_junit(path: Path, cases: list) -> None:
    lines = ['<?xml version="1.0" encoding="utf-8"?>', '<testsuite name="Suite">']
    for classname, name, fail_msg in cases:
        if fail_msg is None:
            lines.append(f'  <testcase classname="{classname}" name="{name}" />')
        else:
            lines.append(f'  <testcase classname="{classname}" name="{name}">')
            lines.append(f'    <failure message="{fail_msg}" />')
            lines.append("  </testcase>")
    lines.append("</testsuite>")
    path.write_text("\n".join(lines), encoding="utf-8")


class TestFlakyQuarantineAnalyzer(unittest.TestCase):
    def test_detects_flaky_test_and_keeps_stable_tests(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            r1 = tmp_dir / "run1.xml"
            r2 = tmp_dir / "run2.xml"
            r3 = tmp_dir / "run3.xml"
            r4 = tmp_dir / "run4.xml"

            _write_junit(
                r1,
                [
                    ("tests.auth", "test_login_ok", None),
                    ("tests.checkout", "test_payment_timeout", "Connection reset"),
                ],
            )
            _write_junit(
                r2,
                [
                    ("tests.auth", "test_login_ok", None),
                    ("tests.checkout", "test_payment_timeout", None),
                ],
            )
            _write_junit(
                r3,
                [
                    ("tests.auth", "test_login_ok", None),
                    ("tests.checkout", "test_payment_timeout", "Gateway timeout"),
                ],
            )
            _write_junit(
                r4,
                [
                    ("tests.auth", "test_login_ok", None),
                    ("tests.checkout", "test_payment_timeout", None),
                ],
            )

            reports = evaluate_flakiness([r1, r2, r3, r4], min_runs=3, flake_threshold=0.25)
            by_name = {r.test_name: r for r in reports}

            self.assertFalse(by_name["test_login_ok"].quarantine)
            self.assertEqual(by_name["test_login_ok"].flips, 0)

            flaky = by_name["test_payment_timeout"]
            self.assertTrue(flaky.quarantine)
            self.assertEqual(flaky.flips, 3)
            self.assertEqual(flaky.flake_rate, 1.0)

            md_out = tmp_dir / "quarantine.md"
            code = main([str(r1), str(r2), str(r3), str(r4), "--out", str(md_out)])
            self.assertEqual(code, 0)
            self.assertIn("test_payment_timeout", md_out.read_text(encoding="utf-8"))
            self.assertIn("QUARANTINE", render_quarantine_markdown(reports))


if __name__ == "__main__":
    unittest.main()
