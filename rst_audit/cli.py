"""CLI for rst-audit."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Sequence

from .analyzer import audit_paths, compare_audits

VALID_FORMATS = ("text", "json", "md")


def _render(payload: dict[str, Any], fmt: str) -> str:
    if fmt == "json":
        return json.dumps(payload, indent=2)
    m = payload["metrics"]
    if fmt == "md":
        lines = [
            f"# rst-audit {payload['command']} — `{payload['status'].upper()}`",
            "",
            "| Severity | Code | Message | Location |",
            "| --- | --- | --- | --- |",
        ]
        for f in payload.get("findings", []):
            lines.append(f"| {f['severity']} | `{f['code']}` | {f['message']} | `{f.get('location', '')}` |")
        if not payload.get("findings"):
            lines.append("| INFO | `CLEAN` | No reset issues found. | - |")
        return "\n".join(lines)

    if payload["command"] == "compare":
        lines = [f"rst-audit compare [{payload['status'].upper()}] - New findings: {m['new_findings_count']}"]
    else:
        lines = [
            f"Reset Audit - Status: {payload['status'].upper()} | "
            f"Modules: {m['modules_scanned']} | Domains: {', '.join(m['reset_domains']) or 'none'} | "
            f"Errors: {m['error_count']} | Warnings: {m['warning_count']}"
        ]
    for f in payload.get("findings", []):
        lines.append(f"  [{f['severity']:<7}] {f['code']}: {f['message']} ({f.get('location', '')})")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="rst-audit", description="Verilog/SV Reset Domain Crossing & reset static auditor.")
    sub = p.add_subparsers(dest="command", required=True)

    pa = sub.add_parser("audit", help="Audit Verilog/SV files or directories")
    pa.add_argument("paths", nargs="+", type=Path)
    pa.add_argument("--max-fanout", type=int, default=32)
    pa.add_argument("--format", dest="fmt", choices=VALID_FORMATS, default="text")
    pa.add_argument("--strict", action="store_true")
    pa.add_argument("--fail-on-warn", action="store_true")

    pc = sub.add_parser("compare", help="Compare baseline vs candidate rst-audit JSON")
    pc.add_argument("baseline", type=Path)
    pc.add_argument("candidate", type=Path)
    pc.add_argument("--format", dest="fmt", choices=VALID_FORMATS, default="text")
    pc.add_argument("--strict", action="store_true")
    return p


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "audit":
            res = audit_paths(args.paths, max_fanout=args.max_fanout)
            print(_render(res, args.fmt))
            if args.strict:
                if res["metrics"]["error_count"] > 0 or (args.fail_on_warn and res["metrics"]["warning_count"] > 0):
                    return 1
            return 0
        if args.command == "compare":
            res = compare_audits(args.baseline, args.candidate)
            print(_render(res, args.fmt))
            return 2 if (args.strict and res["metrics"]["new_findings_count"] > 0) else 0
    except (ValueError, KeyError, json.JSONDecodeError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0
