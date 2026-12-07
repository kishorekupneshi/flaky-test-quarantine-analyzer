import xml.etree.ElementTree as ET
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List


@dataclass
class TestRunOutcome:
    run_label: str
    passed: bool
    message: str = ""


@dataclass
class TestFlakeReport:
    test_name: str
    classname: str
    total_runs: int
    failures: int
    flips: int
    flake_rate: float
    quarantine: bool
    latest_message: str


# Parse a JUnit XML file into a list of {test_key, classname, test_name, passed, message} dicts
def parse_junit_xml(xml_path: Path) -> List[Dict[str, object]]:
    if not xml_path.exists():
        raise FileNotFoundError(f"JUnit XML file not found: {xml_path}")

    tree = ET.parse(xml_path)
    root = tree.getroot()
    records: List[Dict[str, object]] = []

    for testcase in root.iter("testcase"):
        name = testcase.attrib.get("name", "unnamed_test").strip()
        classname = testcase.attrib.get("classname", "default").strip()
        failure_el = testcase.find("failure")
        error_el = testcase.find("error")

        failed_el = failure_el if failure_el is not None else error_el
        passed = failed_el is None
        message = ""
        if failed_el is not None:
            message = (failed_el.attrib.get("message") or (failed_el.text or "")).strip()

        records.append(
            {
                "test_key": f"{classname}::{name}",
                "classname": classname,
                "test_name": name,
                "passed": passed,
                "message": message,
            }
        )

    return records


# Count how often consecutive test runs flip between pass and fail
def count_status_flips(outcomes: List[bool]) -> int:
    if len(outcomes) < 2:
        return 0

    flips = 0
    for idx in range(1, len(outcomes)):
        if outcomes[idx] != outcomes[idx - 1]:
            flips += 1
    return flips


def evaluate_flakiness(
    xml_files: List[Path],
    min_runs: int = 3,
    flake_threshold: float = 0.25,
) -> List[TestFlakeReport]:
    if not xml_files:
        raise ValueError("At least one JUnit XML file is required.")
    if min_runs < 1:
        raise ValueError("min_runs must be at least 1.")

    grouped: Dict[str, Dict[str, object]] = defaultdict(
        lambda: {"classname": "", "test_name": "", "outcomes": []}
    )

    for run_idx, xml_path in enumerate(xml_files, start=1):
        run_label = xml_path.stem or f"run_{run_idx}"
        for rec in parse_junit_xml(xml_path):
            key = str(rec["test_key"])
            bucket = grouped[key]
            bucket["classname"] = str(rec["classname"])
            bucket["test_name"] = str(rec["test_name"])
            outcomes_list: List[TestRunOutcome] = bucket["outcomes"]  # type: ignore[assignment]
            outcomes_list.append(
                TestRunOutcome(
                    run_label=run_label,
                    passed=bool(rec["passed"]),
                    message=str(rec["message"]),
                )
            )

    reports: List[TestFlakeReport] = []
    for _, bucket in sorted(grouped.items()):
        outcomes_list = bucket["outcomes"]  # type: ignore[assignment]
        total_runs = len(outcomes_list)
        bool_seq = [o.passed for o in outcomes_list]
        failures = sum(1 for ok in bool_seq if not ok)
        flips = count_status_flips(bool_seq)

        # Flake rate combines observed flips and partial failure ratio when runs oscillate
        raw_rate = (flips / max(1, total_runs - 1)) if total_runs > 1 else 0.0
        has_mixed_results = 0 < failures < total_runs
        flake_rate = round(raw_rate if has_mixed_results else (0.0 if failures == 0 else 0.0), 3)

        latest_failure_msg = ""
        for item in reversed(outcomes_list):
            if not item.passed and item.message:
                latest_failure_msg = item.message
                break

        should_quarantine = (
            total_runs >= min_runs
            and has_mixed_results
            and (flips >= 2 or flake_rate >= flake_threshold)
        )

        reports.append(
            TestFlakeReport(
                test_name=str(bucket["test_name"]),
                classname=str(bucket["classname"]),
                total_runs=total_runs,
                failures=failures,
                flips=flips,
                flake_rate=flake_rate,
                quarantine=should_quarantine,
                latest_message=latest_failure_msg,
            )
        )

    reports.sort(key=lambda r: (not r.quarantine, -r.flake_rate, -r.flips, r.test_name))
    return reports


def render_quarantine_markdown(reports: List[TestFlakeReport]) -> str:
    quarantined = [r for r in reports if r.quarantine]
    lines = [
        "# Test Flakiness & Quarantine Report",
        "",
        f"- **Tests Evaluated:** `{len(reports)}`",
        f"- **Recommended for Quarantine:** `{len(quarantined)}`",
        "",
        "## Quarantine Candidates",
        "",
    ]

    if not quarantined:
        lines.append("- No tests met the quarantine threshold.")
    else:
        lines.extend(
            [
                "| Test | Class | Runs | Failures | Flips | Flake Rate | Failure Reason |",
                "| --- | --- | ---: | ---: | ---: | ---: | --- |",
            ]
        )
        for item in quarantined:
            reason = item.latest_message or "Intermittent failure"
            lines.append(
                f"| `{item.test_name}` | `{item.classname}` | {item.total_runs} | {item.failures} | {item.flips} | {item.flake_rate:.2f} | {reason} |"
            )

    lines.extend(
        [
            "",
            "## Full Test History Summary",
            "",
            "| Test | Runs | Failures | Flips | Flake Rate | Status |",
            "| --- | ---: | ---: | ---: | ---: | --- |",
        ]
    )
    for item in reports:
        status = "QUARANTINE" if item.quarantine else "STABLE"
        lines.append(
            f"| `{item.test_name}` | {item.total_runs} | {item.failures} | {item.flips} | {item.flake_rate:.2f} | {status} |"
        )

    return "\n".join(lines) + "\n"
