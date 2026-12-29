#!/usr/bin/env python3
"""
build_interactive_coach.py — Generates the self-contained interactive HTML PCB Coach.

Strictly separates Stage A (Layout Coaching) and Stage B (Routing Audit):
  - If the user has NOT started layout/routing yet (`tracks` is empty or schematic-only),
    builds Stage A (`placement` mode) ONLY: an interactive 7-step placement wizard where
    components animate from the unplaced tray onto the board step by step with live
    ratsnest airwires, pin-alignment sightlines, and synchronized engineering explanations.
  - Once the user HAS routed traces (`len(tracks) > 0`), builds Stage B (`audit` mode):
    an interactive routing & DRC audit workbench where clicking any detected flaw zooms
    the dark-mode board to the exact coordinate/trace and shows how to fix it in JLCEDA,
    with optional Before/After comparison toggle.

Usage:
  # Stage A (from schematic only + AI coach_plan.json):
  py build_interactive_coach.py --mode placement --sch sch_raw.json --coach coach_plan.json --output pcb_layout_coach.html

  # Stage A (from unplaced/initial PCB + AI coach_plan.json):
  py build_interactive_coach.py --mode placement --pcb pcb_raw.json --coach coach_plan.json --output pcb_layout_coach.html

  # Stage B (routed PCB + audit_report.json, optional --optimized):
  py build_interactive_coach.py --mode audit --pcb pcb_raw.json --audit audit_v1.json [--optimized pcb_v2.json --optimized-audit audit_v2.json] --output pcb_routing_audit.html
"""

from __future__ import annotations
import argparse
import copy
import json
import math
import re
from pathlib import Path
from typing import Any

from analyze_pcb import analyze_pcb, load_json_auto, unwrap_pcb_data
from analyze_sch import analyze_schematic


def rotate_point(dx: float, dy: float, deg: float) -> tuple[float, float]:
    rad = math.radians(deg)
    c, s = math.cos(rad), math.sin(rad)
    return (dx * c - dy * s, dx * s + dy * c)


def transform_component_to(comp: dict[str, Any], target_x: float, target_y: float, target_rot: float) -> dict[str, Any]:
    """Rigidly move & rotate an existing PCB component (with real pads) to an AI-suggested target pose."""
    c = copy.deepcopy(comp)
    old_x = float(c.get("x", 0))
    old_y = float(c.get("y", 0))
    old_rot = float(c.get("rotation", 0))
    d_rot = target_rot - old_rot

    new_pads = []
    min_x, min_y, max_x, max_y = float("inf"), float("inf"), float("-inf"), float("-inf")
    for p in c.get("pads") or []:
        npad = dict(p)
        rx, ry = rotate_point(float(p["x"]) - old_x, float(p["y"]) - old_y, d_rot)
        px = target_x + rx
        py = target_y + ry
        npad["x"] = round(px, 2)
        npad["y"] = round(py, 2)
        npad["rotation"] = (float(p.get("rotation", 0)) + d_rot) % 360
        new_pads.append(npad)

        pw = float(npad.get("width", 30))
        ph = float(npad.get("height", 30))
        if int(round(abs(npad["rotation"]))) % 180 == 90:
            pw, ph = ph, pw
        min_x = min(min_x, px - pw / 2)
        max_x = max(max_x, px + pw / 2)
        min_y = min(min_y, py - ph / 2)
        max_y = max(max_y, py + ph / 2)

    c["x"] = round(target_x, 2)
    c["y"] = round(target_y, 2)
    c["rotation"] = target_rot % 360
    c["pads"] = new_pads
    if new_pads:
        c["bbox"] = [round(min_x - 15, 1), round(min_y - 15, 1), round(max_x + 15, 1), round(max_y + 15, 1)]
    else:
        c["bbox"] = [target_x - 45, target_y - 45, target_x + 45, target_y + 45]
    return c


def synthesize_pads_from_sch(comp: dict[str, Any], x: float, y: float, rot: float) -> dict[str, Any]:
    """Generate clean, realistic pads in mil from schematic pins & footprint name when no PCB exists yet."""
    des = comp.get("designator", "U?")
    fp = str(comp.get("footprint", "") or comp.get("name", "")).upper()
    pins = comp.get("pins") or []
    n = len(pins)

    raw_pads: list[dict[str, Any]] = []
    if n == 2:
        # 2-pin SMD chip (0402/0603/0805/1206/SMA)
        if "1206" in fp or "SMA" in fp:
            pitch, pw, ph = 65.0, 50.0, 66.0
        elif "0805" in fp:
            pitch, pw, ph = 42.0, 48.0, 52.0
        elif "0402" in fp:
            pitch, pw, ph = 20.0, 22.0, 26.0
        else:
            pitch, pw, ph = 30.0, 32.0, 36.0
        raw_pads.append({"number": str(pins[0].get("number", "1")), "net": pins[0].get("net", ""), "dx": -pitch, "dy": 0, "width": pw, "height": ph, "shape": "RECT"})
        raw_pads.append({"number": str(pins[1].get("number", "2")), "net": pins[1].get("net", ""), "dx": pitch, "dy": 0, "width": pw, "height": ph, "shape": "RECT"})
    elif n in (3, 4) and ("SOT-223" in fp or "AMS1117" in fp):
        raw_pads.append({"number": str(pins[0].get("number", "1")), "net": pins[0].get("net", ""), "dx": 117, "dy": -90, "width": 95, "height": 42, "shape": "RECT"})
        if n >= 2:
            raw_pads.append({"number": str(pins[1].get("number", "2")), "net": pins[1].get("net", ""), "dx": 117, "dy": 0, "width": 95, "height": 42, "shape": "RECT"})
        if n >= 3:
            raw_pads.append({"number": str(pins[2].get("number", "3")), "net": pins[2].get("net", ""), "dx": 117, "dy": 90, "width": 95, "height": 42, "shape": "RECT"})
        if n >= 4:
            raw_pads.append({"number": str(pins[3].get("number", "4")), "net": pins[3].get("net", ""), "dx": -117, "dy": 0, "width": 92, "height": 140, "shape": "RECT"})
    elif n == 3 and "SOT-23" in fp:
        raw_pads.append({"number": str(pins[0].get("number", "1")), "net": pins[0].get("net", ""), "dx": -38, "dy": -40, "width": 28, "height": 40, "shape": "RECT"})
        raw_pads.append({"number": str(pins[1].get("number", "2")), "net": pins[1].get("net", ""), "dx": 38, "dy": -40, "width": 28, "height": 40, "shape": "RECT"})
        raw_pads.append({"number": str(pins[2].get("number", "3")), "net": pins[2].get("net", ""), "dx": 0, "dy": 40, "width": 28, "height": 40, "shape": "RECT"})
    elif re.match(r"^(J|H|P)\d+", des, re.I) or "HDR" in fp or "HEADER" in fp:
        pitch = 100.0
        start = -((n - 1) * pitch) / 2.0
        for idx, p in enumerate(pins):
            raw_pads.append({"number": str(p.get("number", idx + 1)), "net": p.get("net", ""), "dx": start + idx * pitch, "dy": 0, "width": 66, "height": 66, "shape": "ELLIPSE"})
    elif n > 16:
        # Multi-pin IC / RF Module: distribute along Left, Bottom, Right
        per_side = max(4, math.ceil(n / 3))
        pitch = 38.0
        half_w = max(180.0, (per_side * pitch) / 2.0 + 30.0)
        for idx, p in enumerate(pins):
            side = idx // per_side
            pos = (idx % per_side) - (per_side - 1) / 2.0
            if side == 0:  # Left
                dx, dy, pw, ph = -half_w, -pos * pitch, 34, 18
            elif side == 1:  # Bottom
                dx, dy, pw, ph = pos * pitch, -half_w * 0.85, 18, 34
            else:  # Right
                dx, dy, pw, ph = half_w, pos * pitch, 34, 18
            raw_pads.append({"number": str(p.get("number", idx + 1)), "net": p.get("net", ""), "dx": dx, "dy": dy, "width": pw, "height": ph, "shape": "RECT"})
    else:
        # Generic dual-row package
        cols = max(1, math.ceil(n / 2))
        for idx, p in enumerate(pins):
            row = 0 if idx < cols else 1
            col = idx if idx < cols else (idx - cols)
            dx = (col - (cols - 1) / 2.0) * 60.0
            dy = 55.0 if row == 0 else -55.0
            raw_pads.append({"number": str(p.get("number", idx + 1)), "net": p.get("net", ""), "dx": dx, "dy": dy, "width": 38, "height": 48, "shape": "RECT"})

    # Apply rotation & translation
    pads_out = []
    min_x, min_y, max_x, max_y = float("inf"), float("inf"), float("-inf"), float("-inf")
    for rp in raw_pads:
        rx, ry = rotate_point(rp["dx"], rp["dy"], rot)
        px, py = x + rx, y + ry
        pads_out.append({
            "number": rp["number"],
            "net": rp["net"],
            "x": round(px, 2),
            "y": round(py, 2),
            "rotation": rot % 360,
            "width": rp["width"],
            "height": rp["height"],
            "shape": rp["shape"],
        })
        pw, ph = rp["width"], rp["height"]
        if int(round(abs(rot))) % 180 == 90:
            pw, ph = ph, pw
        min_x = min(min_x, px - pw / 2)
        max_x = max(max_x, px + pw / 2)
        min_y = min(min_y, py - ph / 2)
        max_y = max(max_y, py + ph / 2)

    bbox = [round(min_x - 16, 1), round(min_y - 16, 1), round(max_x + 16, 1), round(max_y + 16, 1)] if pads_out else [x - 45, y - 45, x + 45, y + 45]
    return {
        "designator": des,
        "name": comp.get("name", ""),
        "value": comp.get("value", ""),
        "footprint": comp.get("footprint", ""),
        "x": round(x, 2),
        "y": round(y, 2),
        "rotation": rot % 360,
        "layer": 1,
        "bbox": bbox,
        "pads": pads_out,
    }


def assign_unplaced_tray_coords(pcb: dict[str, Any], placements: dict[str, Any] | None = None):
    """Assign collision-free grid positions in the left unplaced tray based on each component's actual bbox size."""
    xs, ys = [], []
    for poly in pcb.get("boardOutlines") or []:
        for pt in poly:
            xs.append(float(pt[0]))
            ys.append(float(pt[1]))
    min_x = min(xs) if xs else 980.0
    max_y = max(ys) if ys else 2420.0

    # Place small parts cleanly in 2 columns, and large ICs/connectors in dedicated rows below
    comps = list(pcb.get("components") or [])
    # Sort so larger components sit cleanly without overlapping smaller chips
    def comp_area(c):
        bb = c.get("bbox")
        if bb and len(bb) == 4:
            return (bb[2] - bb[0]) * (bb[3] - bb[1])
        return 6000.0

    small, large = [], []
    for c in comps:
        bb = c.get("bbox")
        w = (bb[2] - bb[0]) if (bb and len(bb) == 4) else 100.0
        h = (bb[3] - bb[1]) if (bb and len(bb) == 4) else 100.0
        if w > 260 or h > 240:
            large.append((c, w, h))
        else:
            small.append((c, w, h))

    tray_right = min_x - 130.0
    col_x = [tray_right - 340.0, tray_right - 120.0]
    cur_y = max_y - 110.0

    for idx in range(0, len(small), 2):
        row_items = small[idx:idx + 2]
        row_h = max(h for _, _, h in row_items)
        cy = cur_y - row_h / 2.0
        for ci, (c, w, h) in enumerate(row_items):
            des = c.get("designator", "")
            pl = (placements or {}).get(des) or {}
            c["unplacedX"] = float(pl["unplacedX"]) if "unplacedX" in pl else round(col_x[ci], 1)
            c["unplacedY"] = float(pl["unplacedY"]) if "unplacedY" in pl else round(cy, 1)
        cur_y -= row_h + 45.0

    for c, w, h in large:
        des = c.get("designator", "")
        pl = (placements or {}).get(des) or {}
        cy = cur_y - h / 2.0
        cx = (col_x[0] + col_x[1]) / 2.0
        c["unplacedX"] = float(pl["unplacedX"]) if "unplacedX" in pl else round(cx, 1)
        c["unplacedY"] = float(pl["unplacedY"]) if "unplacedY" in pl else round(cy, 1)
        cur_y -= h + 55.0


def prepare_placement_pcb(sch_data: dict[str, Any] | None, pcb_data: dict[str, Any] | None, coach_plan: dict[str, Any]) -> dict[str, Any]:
    placements = coach_plan.get("placements") or {}

    if pcb_data:
        pcb = copy.deepcopy(pcb_data)
        # Apply coach_plan boardOutline / mountingHoles / antennaKeepouts if missing in pcb
        if coach_plan.get("boardOutline") and not pcb.get("boardOutlines"):
            pcb["boardOutlines"] = [coach_plan["boardOutline"]]
        if coach_plan.get("mountingHoles") and not pcb.get("mountingHoles"):
            pcb["mountingHoles"] = coach_plan["mountingHoles"]
        if coach_plan.get("antennaKeepouts"):
            pcb["antennaKeepouts"] = coach_plan["antennaKeepouts"]

        # Reposition components if coach_plan.placements gives target coordinates
        if placements:
            new_comps = []
            for c in pcb.get("components") or []:
                des = c.get("designator", "")
                if des in placements:
                    pl = placements[des]
                    new_comps.append(transform_component_to(c, float(pl["x"]), float(pl["y"]), float(pl.get("rotation", c.get("rotation", 0)))))
                else:
                    new_comps.append(c)
            pcb["components"] = new_comps
    elif sch_data:
        comps = []
        for idx, sc in enumerate(sch_data.get("components") or []):
            des = sc.get("designator", "")
            pl = placements.get(des) or {"x": 1400 + (idx % 6) * 240, "y": 1900 - (idx // 6) * 240, "rotation": 0}
            comps.append(synthesize_pads_from_sch(sc, float(pl["x"]), float(pl["y"]), float(pl.get("rotation", 0))))
        outline = coach_plan.get("boardOutline") or [[1000, 1000], [3100, 1000], [3100, 2400], [1000, 2400]]
        pcb = {
            "project": sch_data.get("project") or {"name": coach_plan.get("projectTitle", "PCB Project")},
            "pcb": {"name": "Suggested_Layout"},
            "boardOutlines": [outline],
            "outlineSegments": [],
            "mountingHoles": coach_plan.get("mountingHoles") or [],
            "antennaKeepouts": coach_plan.get("antennaKeepouts") or [],
            "components": comps,
            "tracks": [],
            "vias": [],
        }
    else:
        raise ValueError("Stage A (placement) requires either --pcb or --sch input.")

    assign_unplaced_tray_coords(pcb, placements)
    return pcb


def main():
    parser = argparse.ArgumentParser(description="Build interactive HTML PCB Beginner Coach.")
    parser.add_argument("--mode", choices=["auto", "schematic", "placement", "audit"], default="auto")
    parser.add_argument("--sch", help="Path to extracted schematic JSON (from extract_sch.js)")
    parser.add_argument("--sch-audit", help="Optional path to schematic + datasheet audit JSON (from analyze_sch.py)")
    parser.add_argument("--pcb", help="Path to extracted PCB JSON (from extract_pcb.js or suggested_placement.json)")
    parser.add_argument("--coach", help="Path to AI-generated coach_plan.json (for placement mode)")
    parser.add_argument("--audit", help="Path to audit_report.json (for audit mode; auto-computed if omitted)")
    parser.add_argument("--optimized", help="Optional optimized PCB JSON for Before/After comparison in audit mode")
    parser.add_argument("--optimized-audit", help="Optional audit JSON for optimized PCB")
    parser.add_argument("--output", required=True, help="Output self-contained .html path")
    args = parser.parse_args()

    sch_data = unwrap_pcb_data(load_json_auto(Path(args.sch))) if args.sch else None
    sch_audit = load_json_auto(Path(args.sch_audit)) if args.sch_audit else None
    pcb_data = unwrap_pcb_data(load_json_auto(Path(args.pcb))) if args.pcb else None
    coach_plan = load_json_auto(Path(args.coach)) if args.coach else {}

    if not sch_audit and sch_data and args.mode == "schematic":
        sch_audit = analyze_schematic(sch_data)

    mode = args.mode
    if mode == "auto":
        has_tracks = bool(pcb_data and len(pcb_data.get("tracks") or []) > 0)
        if args.audit or has_tracks:
            mode = "audit"
        elif sch_audit and not coach_plan and not pcb_data:
            mode = "schematic"
        else:
            mode = "placement"

    if mode == "schematic":
        if not sch_audit:
            raise ValueError("Stage 0 (schematic) requires --sch-audit or --sch input.")
        pcb_view = prepare_placement_pcb(sch_data, pcb_data, coach_plan) if (sch_data or pcb_data) else None
        payload = {
            "mode": "schematic",
            "projectTitle": coach_plan.get("projectTitle") or sch_audit.get("projectName") or "原理图与数据手册体检",
            "subtitle": coach_plan.get("subtitle") or "阶段 0 · 原理图 ERC/BOM 预检与联网数据手册核验工作台",
            "schAudit": sch_audit,
            "pcb": pcb_view,
            "steps": coach_plan.get("steps") or [],
        }
    elif mode == "placement":
        # Strictly Stage A only: do NOT run routing checks when user hasn't routed yet!
        pcb_view = prepare_placement_pcb(sch_data, pcb_data, coach_plan)
        payload = {
            "mode": "placement",
            "projectTitle": coach_plan.get("projectTitle") or (pcb_view.get("project") or {}).get("name") or "PCB 布局教学",
            "subtitle": coach_plan.get("subtitle") or "当前尚未开始布线 · 7步法交互式引脚对齐布局私教",
            "pcb": pcb_view,
            "steps": coach_plan.get("steps") or [],
            "schAudit": sch_audit,
        }
    else:
        if not pcb_data:
            raise ValueError("Stage B (audit) requires --pcb input.")
        audit_data = load_json_auto(Path(args.audit)) if args.audit else analyze_pcb(pcb_data)
        opt_pcb = unwrap_pcb_data(load_json_auto(Path(args.optimized))) if args.optimized else None
        opt_audit = None
        if opt_pcb:
            opt_audit = load_json_auto(Path(args.optimized_audit)) if args.optimized_audit else analyze_pcb(opt_pcb)
        payload = {
            "mode": "audit",
            "projectTitle": coach_plan.get("projectTitle") or f"{audit_data.get('pcbName', 'PCB')} — 走线体检与优化工作台",
            "pcb": pcb_data,
            "audit": audit_data,
            "optimizedPcb": opt_pcb,
            "optimizedAudit": opt_audit,
            "schAudit": sch_audit,
        }

    tpl_path = Path(__file__).resolve().parent.parent / "templates" / "pcb_coach_interactive.html"
    if not tpl_path.exists():
        raise FileNotFoundError(f"HTML template missing: {tpl_path}")
    tpl_html = tpl_path.read_text(encoding="utf-8")

    # Escape </script> inside embedded JSON safely
    json_blob = json.dumps(payload, ensure_ascii=False).replace("</script>", "<\\/script>")
    final_html = tpl_html.replace("/*__COACH_DATA_JSON__*/ {}", json_blob)

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(final_html, encoding="utf-8")
    print(f"[OK] Interactive HTML generated ({mode} mode): {out_path} ({out_path.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
