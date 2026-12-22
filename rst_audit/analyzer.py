"""Verilog/SystemVerilog reset domain & RDC static analyzer."""

from __future__ import annotations

import json
import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import SCHEMA_VERSION

_BLOCK_COMMENT_RE = re.compile(r"/\*.*?\*/", re.S)
_LINE_COMMENT_RE = re.compile(r"//[^\n]*")
_MODULE_RE = re.compile(r"\bmodule\s+([a-zA-Z_]\w*)\b(.*?)\bendmodule\b", re.S)
_ALWAYS_RE = re.compile(r"\b(always_ff|always)\s*@\s*\(([^)]*)\)\s*begin\b", re.S)
_RST_NAME_RE = re.compile(r"(?:^|_)(rst|reset|arst|srst|areset|sreset|rstn|resetn|arstn|srstn|rst_n|reset_n|aresetn|sresetn)(?:$|_|\d)", re.I)
_IF_COND_RE = re.compile(r"\bif\s*\(\s*(!|~)?\s*([a-zA-Z_]\w*)\s*\)")
_NBA_LHS_RE = re.compile(r"\b([a-zA-Z_]\w*)(?:\s*\[[^\]]*\])?\s*<=")
_NBA_PAIR_RE = re.compile(r"\b([a-zA-Z_]\w*)(?:\s*\[[^\]]*\])?\s*<=\s*([^;]+);")
_IDENT_RE = re.compile(r"\b([a-zA-Z_]\w*)\b")


def strip_comments(src: str) -> str:
    src = _BLOCK_COMMENT_RE.sub(lambda m: "\n" * m.group(0).count("\n"), src)
    return _LINE_COMMENT_RE.sub("", src)


def _extract_begin_end(text: str, begin_end_pos: int) -> str:
    """Given position right after 'begin', return body up to its matching 'end'."""
    depth = 1
    pos = begin_end_pos
    for tok in re.finditer(r"\b(begin|end)\b", text[begin_end_pos:]):
        if tok.group(1) == "begin":
            depth += 1
        else:
            depth -= 1
            if depth == 0:
                return text[pos : begin_end_pos + tok.start()]
    return text[pos:]


def _split_if_else(body: str) -> tuple[str, str]:
    """Return (first_if_branch_text, remainder_text)."""
    m = _IF_COND_RE.search(body)
    if not m:
        return "", body
    rest = body[m.end() :].lstrip()
    if rest.startswith("begin"):
        inner = _extract_begin_end(rest, len("begin"))
        after_idx = rest.find(inner) + len(inner) + len("end")
        return inner, rest[after_idx:]
    semi = rest.find(";")
    if semi >= 0:
        return rest[: semi + 1], rest[semi + 1 :]
    return rest, ""


@dataclass
class SeqBlock:
    module: str
    file: str
    sensitivity: str
    clk: str | None
    async_rst: str | None
    async_edge: str | None
    rst_sig: str | None
    rst_polarity: str | None  # "active-high" | "active-low"
    rst_style: str  # "async" | "sync" | "none"
    reset_regs: set[str]
    all_regs: set[str]
    drivers: dict[str, set[str]]


def _parse_files(paths: list[Path]) -> tuple[list[SeqBlock], list[str]]:
    blocks: list[SeqBlock] = []
    all_modules: list[str] = []
    for path in paths:
        raw = path.read_text(encoding="utf-8", errors="replace")
        clean = strip_comments(raw)
        for mmod in _MODULE_RE.finditer(clean):
            mod_name = mmod.group(1)
            mod_body = mmod.group(2)
            all_modules.append(mod_name)
            for mal in _ALWAYS_RE.finditer(mod_body):
                sens = mal.group(2)
                if "*" in sens:
                    continue
                edges = re.findall(r"\b(posedge|negedge)\s+([a-zA-Z_]\w*)", sens)
                if not edges:
                    continue
                clk = None
                async_rst = None
                async_edge = None
                for edge, sig in edges:
                    if _RST_NAME_RE.search(sig):
                        async_rst = sig
                        async_edge = edge
                    elif clk is None:
                        clk = sig
                body = _extract_begin_end(mod_body, mal.end())
                all_regs = set(_NBA_LHS_RE.findall(body))
                if not all_regs:
                    continue

                if_match = _IF_COND_RE.search(body)
                rst_sig = None
                rst_pol = None
                rst_style = "none"
                reset_regs: set[str] = set()

                if async_rst is not None:
                    rst_sig = async_rst
                    rst_pol = "active-low" if async_edge == "negedge" else "active-high"
                    rst_style = "async"
                    if if_match and if_match.group(2) == async_rst:
                        if_text, _ = _split_if_else(body)
                        reset_regs = set(_NBA_LHS_RE.findall(if_text))
                elif if_match and _RST_NAME_RE.search(if_match.group(2)):
                    rst_sig = if_match.group(2)
                    rst_pol = "active-low" if if_match.group(1) in ("!", "~") else "active-high"
                    rst_style = "sync"
                    if_text, _ = _split_if_else(body)
                    reset_regs = set(_NBA_LHS_RE.findall(if_text))

                drivers: dict[str, set[str]] = defaultdict(set)
                for lhs, rhs in _NBA_PAIR_RE.findall(body):
                    for ident in _IDENT_RE.findall(rhs):
                        if ident not in (lhs, clk, rst_sig, "d", "h", "b") and not ident.isdigit():
                            drivers[lhs].add(ident)

                blocks.append(
                    SeqBlock(
                        module=mod_name,
                        file=path.name,
                        sensitivity=sens.strip(),
                        clk=clk,
                        async_rst=async_rst,
                        async_edge=async_edge,
                        rst_sig=rst_sig,
                        rst_polarity=rst_pol,
                        rst_style=rst_style,
                        reset_regs=reset_regs,
                        all_regs=all_regs,
                        drivers=dict(drivers),
                    )
                )
    return blocks, all_modules


def _collect_verilog_files(targets: list[Path]) -> list[Path]:
    files: list[Path] = []
    for t in targets:
        if not t.exists():
            raise ValueError(f"Path not found: {t}")
        if t.is_dir():
            files.extend(sorted(p for p in t.rglob("*") if p.suffix.lower() in (".v", ".sv")))
        else:
            files.append(t)
    if not files:
        raise ValueError("No Verilog/SystemVerilog files (.v/.sv) found")
    return files


def audit_paths(targets: list[Path], *, max_fanout: int = 32) -> dict[str, Any]:
    files = _collect_verilog_files(targets)
    blocks, all_modules = _parse_files(files)
    findings: list[dict[str, str]] = []

    by_mod: dict[str, list[SeqBlock]] = defaultdict(list)
    reg_domain: dict[tuple[str, str], str] = {}
    fanout: dict[str, int] = defaultdict(int)
    rst_styles: dict[str, set[str]] = defaultdict(set)
    async_rst_mods: set[tuple[str, str]] = set()
    sync_bridge_found: set[str] = set()

    for b in blocks:
        by_mod[b.module].append(b)
        if b.rst_sig:
            fanout[b.rst_sig] += len(b.all_regs)
            rst_styles[b.rst_sig].add(b.rst_style)
            # Heuristic: synchronizer bridge registers assign constant 1/0 shift chain into reset net
            if any(re.search(r"sync|bridge", r, re.I) for r in b.all_regs) and b.rst_style == "async":
                sync_bridge_found.add(b.rst_sig)
        if b.async_rst:
            async_rst_mods.add((b.module, b.async_rst))
            if not b.reset_regs:
                findings.append(
                    {
                        "severity": "ERROR",
                        "code": "RST_IN_SENSITIVITY_NO_CHECK",
                        "message": f"Module '{b.module}' lists async reset '{b.async_rst}' in sensitivity list without matching reset branch.",
                        "location": f"{b.file}:{b.module}",
                    }
                )
        # Missing reset init for sequential registers
        if b.rst_style == "none":
            for reg in sorted(b.all_regs):
                if re.search(r"state|fsm|valid|ready|en|busy|done|ctrl|cnt|ptr", reg, re.I):
                    findings.append(
                        {
                            "severity": "WARNING",
                            "code": "RST_UNRESET_REG",
                            "message": f"Control/state register '{reg}' in '{b.module}' has no reset.",
                            "location": f"{b.file}:{b.module}.{reg}",
                        }
                    )
        else:
            unreset = sorted(b.all_regs - b.reset_regs)
            for reg in unreset:
                if re.search(r"state|fsm|valid|ready|busy|done|ctrl|cnt|ptr", reg, re.I):
                    findings.append(
                        {
                            "severity": "WARNING",
                            "code": "RST_UNRESET_REG",
                            "message": f"Register '{reg}' in '{b.module}' is omitted from reset branch '{b.rst_sig}'.",
                            "location": f"{b.file}:{b.module}.{reg}",
                        }
                    )
        for reg in b.all_regs:
            reg_domain[(b.module, reg)] = b.rst_sig or "<none>"

    # Mixed polarity within a module
    for mod, mblocks in by_mod.items():
        pols = {b.rst_polarity for b in mblocks if b.rst_polarity}
        if len(pols) > 1:
            sigs = sorted({f"{b.rst_sig}({b.rst_polarity})" for b in mblocks if b.rst_sig})
            findings.append(
                {
                    "severity": "ERROR",
                    "code": "RST_MIXED_POLARITY",
                    "message": f"Module '{mod}' mixes reset polarities: {', '.join(sigs)}.",
                    "location": mod,
                }
            )

    # Mixed sync/async style on same reset signal
    for sig, styles in rst_styles.items():
        if len(styles) > 1:
            findings.append(
                {
                    "severity": "ERROR",
                    "code": "RST_MIXED_STYLE",
                    "message": f"Reset signal '{sig}' mixes styles: {', '.join(sorted(styles))}.",
                    "location": sig,
                }
            )

    # RDC: FF driven by reset domain A feeding FF in reset domain B
    rdc_seen: set[tuple[str, str, str, str]] = set()
    for b in blocks:
        dst_dom = b.rst_sig or "<none>"
        if dst_dom == "<none>":
            continue
        for dst_reg, srcs in b.drivers.items():
            for src in srcs:
                src_dom = reg_domain.get((b.module, src))
                if src_dom and src_dom != "<none>" and src_dom != dst_dom:
                    key = (b.module, src, dst_reg, dst_dom)
                    if key not in rdc_seen:
                        rdc_seen.add(key)
                        findings.append(
                            {
                                "severity": "ERROR",
                                "code": "RST_RDC",
                                "message": f"Reset Domain Crossing in '{b.module}': '{src}' (rst={src_dom}) drives '{dst_reg}' (rst={dst_dom}).",
                                "location": f"{b.file}:{b.module}.{dst_reg}",
                            }
                        )

    # Async deassertion without visible synchronizer bridge
    for mod, sig in sorted(async_rst_mods):
        if sig not in sync_bridge_found:
            findings.append(
                {
                    "severity": "WARNING",
                    "code": "RST_ASYNC_DEASSERT",
                    "message": f"Async reset '{sig}' in '{mod}' has no detected reset synchronizer bridge.",
                    "location": f"{mod}.{sig}",
                }
            )

    # High fanout check
    for sig, count in sorted(fanout.items()):
        if count > max_fanout:
            findings.append(
                {
                    "severity": "WARNING",
                    "code": "RST_HIGH_FANOUT",
                    "message": f"Reset '{sig}' fans out to {count} sequential registers (> max_fanout={max_fanout}).",
                    "location": sig,
                }
            )

    err_cnt = sum(1 for f in findings if f["severity"] == "ERROR")
    warn_cnt = sum(1 for f in findings if f["severity"] == "WARNING")
    status = "fail" if err_cnt > 0 else ("warn" if warn_cnt > 0 else "pass")

    return {
        "schema_version": SCHEMA_VERSION,
        "tool": "rst-audit",
        "command": "audit",
        "status": status,
        "target": "rtl",
        "inputs": {"files": [p.as_posix() for p in files], "max_fanout": max_fanout},
        "metrics": {
            "files_scanned": len(files),
            "modules_scanned": len(set(all_modules)),
            "seq_modules": len(by_mod),
            "seq_blocks": len(blocks),
            "reset_domains": sorted(fanout.keys()),
            "fanout_by_reset": dict(fanout),
            "error_count": err_cnt,
            "warning_count": warn_cnt,
            "rdc_count": sum(1 for f in findings if f["code"] == "RST_RDC"),
        },
        "findings": findings,
        "artifacts": [],
    }


def compare_audits(base_path: Path, cand_path: Path) -> dict[str, Any]:
    base = json.loads(base_path.read_text(encoding="utf-8"))
    cand = json.loads(cand_path.read_text(encoding="utf-8"))
    b_keys = {(f["code"], f.get("location", "")) for f in base.get("findings", [])}
    new_findings = [f for f in cand.get("findings", []) if (f["code"], f.get("location", "")) not in b_keys]
    status = "fail" if new_findings else "pass"
    return {
        "schema_version": SCHEMA_VERSION,
        "tool": "rst-audit",
        "command": "compare",
        "status": status,
        "target": "rtl",
        "inputs": {"baseline": base_path.as_posix(), "candidate": cand_path.as_posix()},
        "metrics": {"new_findings_count": len(new_findings), "baseline_count": len(b_keys)},
        "findings": new_findings,
        "artifacts": [],
    }
