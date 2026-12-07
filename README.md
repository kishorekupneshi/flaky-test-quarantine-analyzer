# Flaky Test Quarantine Analyzer

A quality engineering utility that parses JUnit XML test runs across CI history, tracks pass/fail status flips and flakiness rates, identifies noisy tests for quarantine, and outputs a Markdown triage report.

## Triage Flow

```mermaid
flowchart LR
    XML[JUnit XML Runs] --> Parser[parse_junit_xml]
    Parser --> Metrics[Flips & Flake Rate]
    Metrics -->|Meets min_runs & threshold| Quarantine[QUARANTINE Table]
    Metrics -->|Below threshold| Stable[STABLE Summary]
