"""Netlist-level design audit: catch the "everyone forgets this" mistakes.

The pipeline already verifies that what it drew matches the spec, and that the
PCB passes DRC.  That is self-consistency: a spec can be perfectly consistent
and still be electrically naive (no decoupling, no crystal load caps, CC pins
without 5.1k pull-downs...).

This module reads only the spec, so it stays offline and deterministic, and it
runs without the EDA client.  Findings are graded:

* error   -- the design is electrically wrong or structurally broken
* warning -- plausible but suspicious; worth a human look

A specification with no errors is not "good", it is merely "not obviously
wrong".  That is the honest bar this module enforces.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

ERROR = "error"
WARN = "warning"


@dataclass(frozen=True)
class Finding:
    rule: str
    severity: str
    subject: str
    message: str

    def as_dict(self) -> dict:
        return {
            "rule": self.rule,
            "severity": self.severity,
            "subject": self.subject,
            "message": self.message,
        }


def _ref_of(pin: str) -> str:
    return pin.split(".", 1)[0] if "." in pin else pin


def _pin_refs(net: dict) -> list[str]:
    return [str(p) for p in net.get("pins", []) if isinstance(p, str)]


def _refs_of(net: dict) -> list[str]:
    return sorted({_ref_of(p) for p in _pin_refs(net)})


def _by_prefix(refs: list[str], prefix: str) -> list[str]:
    return [r for r in refs if r.upper().startswith(prefix)]


def _net(nets: list[dict], name: str) -> dict | None:
    for net in nets:
        if net.get("name") == name:
            return net
    return None


def _findings(spec: dict) -> list[Finding]:
    parts = spec.get("parts") or []
    nets = spec.get("nets") or []
    no_connect = [str(p) for p in (spec.get("no_connect") or [])]
    refs = {str(p.get("ref")) for p in parts if p.get("ref")}
    out: list[Finding] = []

    # --- structure -------------------------------------------------------
    seen: dict[str, int] = {}
    for part in parts:
        ref = str(part.get("ref", ""))
        seen[ref] = seen.get(ref, 0) + 1
    for ref, count in seen.items():
        if count > 1:
            out.append(Finding("A001", ERROR, ref, f"位号重复出现 {count} 次"))
    for part in parts:
        ref = str(part.get("ref", ""))
        if not part.get("lcsc"):
            out.append(Finding("A002", WARN, ref, "缺少立创编号，无法下单"))

    for net in nets:
        for pin in _pin_refs(net):
            if _ref_of(pin) not in refs:
                out.append(Finding("A003", ERROR, f"{net.get('name')}:{pin}",
                                   "网络引用了不存在的器件"))

    used = {_ref_of(p) for net in nets for p in _pin_refs(net)}
    for ref in sorted(refs - used):
        if not any(_ref_of(p) == ref for p in no_connect):
            out.append(Finding("A004", WARN, ref, "器件既不在网络里，也没声明未连接"))

    grounds = [n for n in nets if n.get("kind") == "ground"]
    if not grounds:
        out.append(Finding("A005", ERROR, "GND", "没有接地网络"))
    elif max(len(_pin_refs(n)) for n in grounds) < 2:
        out.append(Finding("A005", WARN, "GND", "接地网络只有一个引脚"))

    # --- power -----------------------------------------------------------
    for net in nets:
        name = str(net.get("name"))
        if net.get("kind") != "power":
            continue
        refs_here = _refs_of(net)
        if len(refs_here) < 2:
            out.append(Finding("A006", WARN, name, "电源网络少于两个引脚"))
            continue
        caps = _by_prefix(refs_here, "C")
        ics = _by_prefix(refs_here, "U")
        if ics and not caps:
            out.append(Finding("A007", WARN, name, "电源网络上没有任何电容"))
        elif ics and len(caps) < len(ics):
            out.append(Finding(
                "A008", WARN, name,
                f"{len(ics)} 个芯片引脚只有 {len(caps)} 颗电容，去耦可能不够",
            ))

    # --- crystal ---------------------------------------------------------
    osc_in = _net(nets, "OSC_IN")
    osc_out = _net(nets, "OSC_OUT")
    if osc_in or osc_out:
        if not (osc_in and osc_out):
            out.append(Finding("A009", ERROR, "OSC", "晶振只有一端接进了网络"))
        else:
            for net in (osc_in, osc_out):
                refs_here = _refs_of(net)
                label = str(net.get("name"))
                if not _by_prefix(refs_here, "Y"):
                    out.append(Finding("A009", ERROR, label, "没有晶振器件"))
                if not _by_prefix(refs_here, "C"):
                    out.append(Finding("A009", ERROR, label, "缺少负载电容"))

    # --- reset / boot ----------------------------------------------------
    for name, rule, why in (("NRST", "A010", "复位脚缺少上拉电阻"),
                            ("BOOT0", "A011", "BOOT0 缺少下拉电阻")):
        net = _net(nets, name)
        if net and not _by_prefix(_refs_of(net), "R"):
            out.append(Finding(rule, ERROR, name, why))

    # --- USB -------------------------------------------------------------
    for name in ("CC1", "CC2"):
        net = _net(nets, name)
        if net and not _by_prefix(_refs_of(net), "R"):
            out.append(Finding("A012", ERROR, name, "Type-C 的 CC 脚没有 5.1k 下拉"))

    vbus = _net(nets, "VBUS")
    if vbus and _by_prefix(_refs_of(vbus), "J") and not _by_prefix(_refs_of(vbus), "C"):
        out.append(Finding("A013", ERROR, "VBUS", "USB 输入没有就近的储能电容"))

    dp, dm = _net(nets, "USB_DP"), _net(nets, "USB_DM")
    if dp and dm:
        for net in (dp, dm):
            if len(_pin_refs(net)) != 2:
                out.append(Finding("A014", WARN, str(net.get("name")),
                                   "差分线应恰好是“连接器 + 芯片”两个脚"))
    return out


def audit_file(path: str | Path) -> tuple[dict, list[Finding]]:
    spec = json.loads(Path(path).read_text(encoding="utf-8"))
    return spec, _findings(spec)


def summarize(findings: list[Finding]) -> dict:
    errors = [f for f in findings if f.severity == ERROR]
    warns = [f for f in findings if f.severity == WARN]
    return {
        "errors": len(errors),
        "warnings": len(warns),
        "passed": len(errors) == 0,
        "rules": sorted({f.rule for f in errors}),
    }


