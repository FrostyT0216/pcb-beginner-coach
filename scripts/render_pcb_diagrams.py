#!/usr/bin/env python3
"""
render_pcb_diagrams.py — High-Contrast Dark-Mode PCB Teaching Diagram Renderer.

Renders publication-grade dark-mode engineering diagrams matching the signature style:
  - Dark navy-charcoal PCB background (#0e141b) with crisp white coordinate frame
  - Bright violet board outline (#c084fc) & concentric mounting holes (MH1~MH4)
  - Translucent olive dashed ANTENNA KEEPOUT zone
  - Three modes:
      1. `placement`: Pin-Aligned Placement & Ratsnest Check
         - Color-coded pads by net role (5V/VBUS red, 3.3V orange, Signal green, GND slate)
         - Color-coded ratsnest airwires (5V red, 3.3V orange, Signal cyan)
         - Optional `--show-zones` overlay with translucent functional zones & ①~⑦ order badges
      2. `routing`: VERIFIED Layout & Routing Check
         - Dark-crimson top pads & slate GND pads, dotted courtyard outlines
         - Width-proportional Top (red) & Bottom (blue) routed traces
         - Glowing green-ringed signal vias & slate GND stitching vias
         - Quantitative title bar: `VERIFIED <Name> Layout & Routing | Track=xxx.xmm (was xxx.xmm) | SigVias=xx (was xx) | DRC=0`
      3. `audit`: Diagnostic Audit Overlay
         - Renders current PCB routing + vivid callouts from `audit_report.json`
           (red rings for 90°/acute corners, amber distance arrows for far decoupling caps,
            magenta glow for thin power traces, hatched red danger box for antenna keepout violations,
            yellow dashed highlight for detoured long traces) + crisp dark legend card.

Usage:
  py render_pcb_diagrams.py --input pcb.json --mode placement [--show-zones] --output placement.png
  py render_pcb_diagrams.py --input pcb.json --mode routing [--baseline before_audit.json] --output verified.png
  py render_pcb_diagrams.py --input pcb.json --audit audit_report.json --mode audit --output audit.png
"""

from __future__ import annotations
import argparse
import json
import math
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, FancyBboxPatch, Polygon, Rectangle
import numpy as np

# Configure clean Chinese + English sans-serif font stack on Windows/Linux/macOS
plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans", "Arial"]
plt.rcParams["axes.unicode_minus"] = False

MIL_TO_MM = 0.0254

# ---------- Color Palette (Matched to Reference Dark-Mode Engineering Style) ----------
BG_DARK = "#0e141b"
OUTLINE_VIOLET = "#c084fc"
MH_FILL = "#16202c"
MH_RING = "#8ca3bf"
COURTYARD_FILL_MCU = "#163042"
COURTYARD_FILL_STD = "#2c2419"
COURTYARD_EDGE = "#64748b"
ANTENNA_FILL = "#3a381d"
ANTENNA_EDGE = "#6e6b32"
ANTENNA_TEXT = "#d4a72c"

# Placement Mode Net Colors
PAD_5V = "#dc3838"
PAD_3V3 = "#e67e22"
PAD_SIG = "#22b85a"
PAD_GND = "#5b6b7f"
PAD_EDGE = "#cbd5e1"

RAT_5V = "#d93838"
RAT_3V3 = "#e67e22"
RAT_SIG = "#2da8d8"

# Routing Mode Colors
ROUTING_PAD_FILL = "#9e1c1c"
ROUTING_PAD_EDGE = "#dc2626"
ROUTING_PAD_GND = "#4f5d70"
TRACE_TOP = "#ef4444"
TRACE_BOT = "#2563eb"
VIA_SIG_RING = "#4ade80"
VIA_SIG_CORE = "#0f172a"
VIA_GND_RING = "#64748b"
VIA_GND_CORE = "#1e293b"

# Audit Overlay Colors
AUD_CORNER = "#ff3b5c"
AUD_POWER = "#f43f5e"
AUD_POWER_GLOW = "#ff00cc"
AUD_CAP = "#f59e0b"
AUD_ANTENNA = "#ff2e2e"
AUD_LONG = "#facc15"
AUD_DRC = "#fb7185"

HIGH_POWER_RE = re.compile(r"(HEAT|HEATER|MOTOR|LOAD|PWR_OUT|VMOT|12V|24V|V_HEAT)", re.I)
MAIN_POWER_RE = re.compile(r"(^|\b|_)(\+?5V|VBUS|VCC|VBAT|VIN|USB_5V|5V0|5V_IN|5V_PROT)(\b|_|$)", re.I)
SEC_POWER_RE = re.compile(r"(^|\b|_)(\+?3V3|3\.3V|3V3_ANA|AVCC|AVDD|VDD|DVDD|VCC_3V3|V_3V3)(\b|_|$)", re.I)
GND_RE = re.compile(r"(^|\b|_)(GND|AGND|DGND|PGND|VSS|0V|SHIELD)(\b|_|$)", re.I)


def classify_net(net: str) -> str:
    n = (net or "").strip()
    if not n:
        return "GND"
    if GND_RE.search(n):
        return "GND"
    if HIGH_POWER_RE.search(n) or MAIN_POWER_RE.search(n):
        return "5V"
    if SEC_POWER_RE.search(n):
        return "3V3"
    return "SIG"


def unwrap_pcb(raw: dict[str, Any]) -> dict[str, Any]:
    if isinstance(raw, dict) and "ok" in raw and "value" in raw and isinstance(raw["value"], dict):
        return raw["value"]
    return raw


def compute_bounds(pcb: dict[str, Any]) -> tuple[float, float, float, float]:
    xs, ys = [], []
    for poly in pcb.get("boardOutlines") or []:
        for pt in poly:
            xs.append(float(pt[0]))
            ys.append(float(pt[1]))
    for seg in pcb.get("outlineSegments") or []:
        for pt in seg:
            xs.append(float(pt[0]))
            ys.append(float(pt[1]))
    for c in pcb.get("components") or []:
        bb = c.get("bbox")
        if bb and len(bb) == 4:
            xs.extend([float(bb[0]), float(bb[2])])
            ys.extend([float(bb[1]), float(bb[3])])
        for p in c.get("pads") or []:
            xs.append(float(p["x"]))
            ys.append(float(p["y"]))
    for tr in pcb.get("tracks") or []:
        xs.extend([float(tr["x1"]), float(tr["x2"])])
        ys.extend([float(tr["y1"]), float(tr["y2"])])
    if not xs:
        return (0.0, 0.0, 2000.0, 1400.0)
    return (min(xs), min(ys), max(xs), max(ys))


def build_mst_edges(points: list[tuple[float, float]]) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    n = len(points)
    if n < 2:
        return []
    used = [False] * n
    parent = [-1] * n
    min_d = [float("inf")] * n
    min_d[0] = 0.0
    edges = []
    for _ in range(n):
        u = -1
        for i in range(n):
            if not used[i] and (u == -1 or min_d[i] < min_d[u]):
                u = i
        used[u] = True
        if parent[u] != -1:
            edges.append((points[parent[u]], points[u]))
        for v in range(n):
            if not used[v]:
                d = math.hypot(points[u][0] - points[v][0], points[u][1] - points[v][1])
                if d < min_d[v]:
                    min_d[v] = d
                    parent[v] = u
    return edges


def draw_board_base(ax, pcb: dict[str, Any], mode: str, antenna_zones: list[dict[str, Any]], antenna_status: str = ""):
    # 1. Board outlines
    for poly in pcb.get("boardOutlines") or []:
        if len(poly) >= 3:
            pts = np.array(poly, dtype=float)
            ax.add_patch(Polygon(pts, closed=True, facecolor="none", edgecolor=OUTLINE_VIOLET, linewidth=2.0, zorder=2))
    for seg in pcb.get("outlineSegments") or []:
        if len(seg) == 2:
            ax.plot([seg[0][0], seg[1][0]], [seg[0][1], seg[1][1]], color=OUTLINE_VIOLET, linewidth=2.0, zorder=2)

    # 2. Mounting Holes
    for mh in pcb.get("mountingHoles") or []:
        mx, my = float(mh["x"]), float(mh["y"])
        r_out = float(mh.get("outerDiameter", 150.0)) / 2.0
        r_in = float(mh.get("holeDiameter", 110.0)) / 2.0
        ax.add_patch(Circle((mx, my), r_out, facecolor=MH_FILL, edgecolor=MH_RING, linewidth=1.6, zorder=3))
        ax.add_patch(Circle((mx, my), r_in, facecolor=BG_DARK, edgecolor=MH_RING, linewidth=1.0, zorder=3.1))
        ax.text(mx, my, mh.get("name", "MH"), color="#e2e8f0", fontsize=7.5, fontweight="bold", ha="center", va="center", zorder=3.5)

    # 3. Antenna Keepout Zones
    for az in antenna_zones:
        x1, y1, x2, y2 = [float(v) for v in az["bbox"]]
        is_violated = "VIOLATION" in antenna_status or "侵入" in antenna_status or "缺失" in antenna_status
        edge_col = AUD_ANTENNA if (mode == "audit" and is_violated) else ANTENNA_EDGE
        fill_col = "#4a1919" if (mode == "audit" and is_violated) else ANTENNA_FILL
        hatch = "///" if (mode == "audit" and is_violated) else None
        ax.add_patch(
            Rectangle(
                (x1, y1),
                x2 - x1,
                y2 - y1,
                facecolor=fill_col,
                edgecolor=edge_col,
                linestyle="--",
                linewidth=1.5 if is_violated else 1.1,
                hatch=hatch,
                alpha=0.72,
                zorder=2.5,
            )
        )
        label = "ANTENNA\nKEEPOUT"
        if antenna_status:
            label = f"ANTENNA KEEPOUT\n({antenna_status})"
        ax.text(
            (x1 + x2) / 2.0,
            (y1 + y2) / 2.0,
            label,
            color="#ff9999" if (mode == "audit" and is_violated) else ANTENNA_TEXT,
            fontsize=7.5,
            fontweight="bold",
            ha="center",
            va="center",
            zorder=8,
        )


def draw_components(ax, pcb: dict[str, Any], mode: str):
    for comp in pcb.get("components") or []:
        des = comp.get("designator", "")
        bb = comp.get("bbox")
        pads = comp.get("pads") or []
        is_major_ic = bool(re.match(r"^(U1|USB)", des, re.I)) or len(pads) >= 12

        # Courtyard box
        if bb and len(bb) == 4:
            x1, y1, x2, y2 = [float(v) for v in bb]
            if mode == "placement":
                fc = COURTYARD_FILL_MCU if is_major_ic else COURTYARD_FILL_STD
                ec = "#2b4d63" if is_major_ic else "#473c2c"
                ax.add_patch(Rectangle((x1, y1), x2 - x1, y2 - y1, facecolor=fc, edgecolor=ec, linewidth=0.8, alpha=0.65, zorder=2.2))
            else:
                ax.add_patch(
                    Rectangle(
                        (x1, y1),
                        x2 - x1,
                        y2 - y1,
                        facecolor="none",
                        edgecolor=COURTYARD_EDGE,
                        linestyle=":",
                        linewidth=0.75,
                        alpha=0.85,
                        zorder=2.2,
                    )
                )

        # Pads
        for p in pads:
            px, py = float(p["x"]), float(p["y"])
            pw = max(18.0, float(p.get("width", 32.0)))
            ph = max(18.0, float(p.get("height", 32.0)))
            rot = float(p.get("rotation", 0))
            if int(round(abs(rot))) % 180 == 90:
                pw, ph = ph, pw
            net = str(p.get("net", "") or "")
            role = classify_net(net)

            if mode == "placement":
                if role == "5V":
                    fc = PAD_5V
                elif role == "3V3":
                    fc = PAD_3V3
                elif role == "SIG":
                    fc = PAD_SIG
                else:
                    fc = PAD_GND
                ec = PAD_EDGE
                lw = 0.55
            else:
                fc = ROUTING_PAD_GND if role == "GND" else ROUTING_PAD_FILL
                ec = "#708299" if role == "GND" else ROUTING_PAD_EDGE
                lw = 0.65

            shape = str(p.get("shape", "RECT")).upper()
            if shape in ("ELLIPSE", "CIRCLE", "ROUND"):
                ax.add_patch(Circle((px, py), max(pw, ph) / 2.0, facecolor=fc, edgecolor=ec, linewidth=lw, zorder=4))
            else:
                ax.add_patch(Rectangle((px - pw / 2.0, py - ph / 2.0), pw, ph, facecolor=fc, edgecolor=ec, linewidth=lw, zorder=4))

        # Component designator label
        lx = float(comp.get("labelX", comp.get("x", 0)))
        ly = float(comp.get("labelY", comp.get("y", 0)))
        if bb and len(bb) == 4 and "labelX" not in comp:
            lx = (float(bb[0]) + float(bb[2])) / 2.0
            ly = (float(bb[1]) + float(bb[3])) / 2.0
        fsize = 8.5 if is_major_ic else 7.2
        ax.text(
            lx,
            ly,
            des,
            color="#f8fafc",
            fontsize=fsize,
            fontweight="bold",
            ha="center",
            va="center",
            zorder=9,
            bbox=dict(boxstyle="round,pad=0.12", facecolor=BG_DARK, edgecolor="none", alpha=0.55) if mode != "placement" else None,
        )


def draw_ratsnest(ax, pcb: dict[str, Any]):
    pads_by_net: dict[str, list[tuple[float, float]]] = defaultdict(list)
    for comp in pcb.get("components") or []:
        for p in comp.get("pads") or []:
            net = str(p.get("net", "") or "").strip()
            if net and classify_net(net) != "GND":
                pads_by_net[net].append((float(p["x"]), float(p["y"])))

    for net, pts in pads_by_net.items():
        if len(pts) < 2:
            continue
        role = classify_net(net)
        col = RAT_5V if role == "5V" else (RAT_3V3 if role == "3V3" else RAT_SIG)
        lw = 1.25 if role in ("5V", "3V3") else 1.05
        for p1, p2 in build_mst_edges(pts):
            ax.plot([p1[0], p2[0]], [p1[1], p2[1]], color=col, linewidth=lw, alpha=0.88, zorder=5)


def draw_zones_overlay(ax, pcb: dict[str, Any]):
    zones = pcb.get("functionalZones") or []
    zone_colors = ["#38bdf8", "#a855f7", "#ef4444", "#f59e0b", "#22c55e", "#ec4899", "#14b8a6"]
    for idx, z in enumerate(zones):
        x1, y1, x2, y2 = [float(v) for v in z["bbox"]]
        col = z.get("color") or zone_colors[idx % len(zone_colors)]
        step = z.get("step", idx + 1)
        title = z.get("title", f"Zone {step}")
        ax.add_patch(
            FancyBboxPatch(
                (x1, y1),
                x2 - x1,
                y2 - y1,
                boxstyle="round,pad=12,rounding_size=24",
                facecolor=col,
                edgecolor=col,
                linestyle="--",
                linewidth=1.2,
                alpha=0.10,
                zorder=1.5,
            )
        )
        ax.add_patch(
            FancyBboxPatch(
                (x1, y1),
                x2 - x1,
                y2 - y1,
                boxstyle="round,pad=12,rounding_size=24",
                facecolor="none",
                edgecolor=col,
                linestyle="--",
                linewidth=1.1,
                alpha=0.65,
                zorder=1.6,
            )
        )
        # Step badge in top-left corner of zone
        ax.text(
            x1 + 14,
            y2 - 14,
            f" {step}. {title} ",
            color="#ffffff",
            fontsize=7.3,
            fontweight="bold",
            ha="left",
            va="top",
            zorder=10,
            bbox=dict(boxstyle="round,pad=0.22", facecolor=col, edgecolor="#0e141b", linewidth=0.8, alpha=0.88),
        )


def draw_tracks_and_vias(ax, pcb: dict[str, Any]):
    tracks = pcb.get("tracks") or []
    # Bottom layer first, then Top layer on top (matching reference visual hierarchy)
    for layer_id, color, z in ((2, TRACE_BOT, 5.2), (1, TRACE_TOP, 5.8)):
        for tr in tracks:
            if int(tr.get("layer", 1)) != layer_id:
                continue
            w_mil = float(tr.get("width", 10.0))
            # Scale mil width visually so 8mil signal vs 25-40mil power is unmistakable
            lw = max(1.0, min(5.2, w_mil * 0.115))
            ax.plot(
                [float(tr["x1"]), float(tr["x2"])],
                [float(tr["y1"]), float(tr["y2"])],
                color=color,
                linewidth=lw,
                solid_capstyle="round",
                solid_joinstyle="round",
                alpha=0.95,
                zorder=z,
            )

    # Vias
    for v in pcb.get("vias") or []:
        vx, vy = float(v["x"]), float(v["y"])
        is_gnd = classify_net(v.get("net", "")) == "GND"
        r = max(11.0, float(v.get("diameter", 24.0)) * 0.55)
        if is_gnd:
            ax.add_patch(Circle((vx, vy), r * 0.85, facecolor=VIA_GND_CORE, edgecolor=VIA_GND_RING, linewidth=1.3, zorder=6.2))
            ax.add_patch(Circle((vx, vy), r * 0.35, facecolor=BG_DARK, edgecolor="none", zorder=6.3))
        else:
            ax.add_patch(Circle((vx, vy), r * 1.10, facecolor=VIA_SIG_CORE, edgecolor=VIA_SIG_RING, linewidth=1.8, zorder=7.0))
            ax.add_patch(Circle((vx, vy), r * 0.42, facecolor=BG_DARK, edgecolor="none", zorder=7.1))


def draw_audit_overlay(ax, audit: dict[str, Any]):
    issues = audit.get("issues") or []
    placed_labels: list[tuple[float, float]] = []

    def try_place_badge(x: float, y: float, text: str, fg: str, bg: str, ec: str, ha: str = "center", fontsize: float = 7.1):
        # Simple vertical nudge to avoid overlapping already placed callout boxes
        cx, cy = x, y
        for dy in (0, 58, -58, 110, -110):
            cand_y = y + dy
            if not any(abs(cx - px) < 260 and abs(cand_y - py) < 52 for px, py in placed_labels):
                cy = cand_y
                break
        placed_labels.append((cx, cy))
        ax.text(
            cx,
            cy,
            text,
            color=fg,
            fontsize=fontsize,
            fontweight="bold",
            ha=ha,
            va="center",
            zorder=12,
            bbox=dict(boxstyle="round,pad=0.25", facecolor=bg, edgecolor=ec, linewidth=0.9, alpha=0.94),
        )

    # Group issues by category for clean, non-cluttered visual callouts
    shown_per_cat: dict[str, int] = defaultdict(int)
    cat_summary: dict[str, list[str]] = defaultdict(list)

    for iss in issues:
        code = iss["id"]
        cat = iss["category"]
        loc = iss.get("location") or {}
        lx = loc.get("x")
        ly = loc.get("y")
        cat_summary[cat].append(f"[{code}] {iss['title']}")

        if cat == "ANTENNA_KEEPOUT":
            for seg in loc.get("segments") or []:
                ax.plot([seg[0], seg[2]], [seg[1], seg[3]], color="#ff2020", linewidth=4.5, alpha=0.72, zorder=10.5)
            if shown_per_cat[cat] == 0 and lx is not None:
                shown_per_cat[cat] += 1
                bb = loc.get("bbox")
                by = (bb[1] - 45) if bb else (ly - 45)
                try_place_badge(lx, by, f"[{code}] 天线区禁铜缺失且被走线侵入!", "#ffffff", "#dc2626", "#fecaca", fontsize=7.5)

        elif cat == "DECOUPLING_DISTANCE" and lx is not None and loc.get("target_x") is not None:
            tx, ty = float(loc["target_x"]), float(loc["target_y"])
            ax.annotate("", xy=(tx, ty), xytext=(lx, ly), arrowprops=dict(arrowstyle="<->", color=AUD_CAP, lw=2.0, ls="--"), zorder=11)
            ax.add_patch(Circle((lx, ly), 34, facecolor="none", edgecolor=AUD_CAP, linewidth=2.0, linestyle="--", zorder=11))
            if shown_per_cat[cat] < 2:
                shown_per_cat[cat] += 1
                mx, my = (lx + tx) / 2.0, (ly + ty) / 2.0
                dist_txt = iss.get("measured", "").split("(")[0].strip()
                try_place_badge(mx, my + 24, f"[{code}] {iss.get('designator', 'C')} 滤波电容过远 {dist_txt}", "#0e141b", AUD_CAP, "#0e141b")

        elif cat == "POWER_WIDTH":
            for seg in loc.get("segments") or []:
                ax.plot([seg[0], seg[2]], [seg[1], seg[3]], color=AUD_POWER_GLOW, linewidth=4.8, alpha=0.38, solid_capstyle="round", zorder=10.2)
            if shown_per_cat[cat] < 2 and lx is not None:
                shown_per_cat[cat] += 1
                try_place_badge(lx, ly - 38, f"[{code}] 电源过细 {iss.get('net', '')} ({iss.get('measured', '').split('(')[0].strip()})", "#ffffff", "#be185d", "#f472b6")

        elif cat == "LONG_DETOUR":
            for seg in loc.get("segments") or []:
                ax.plot([seg[0], seg[2]], [seg[1], seg[3]], color=AUD_LONG, linewidth=4.0, linestyle="--", alpha=0.52, zorder=10.1)
            if shown_per_cat[cat] < 2 and lx is not None:
                shown_per_cat[cat] += 1
                try_place_badge(lx, ly + 30, f"[{code}] 绕远长线 {iss.get('net', '')}", "#0e141b", AUD_LONG, "#0e141b")

        elif cat == "CORNER_ANGLE" and lx is not None:
            markers = loc.get("markers") or [[lx, ly]]
            for mx, my in markers[:6]:
                ax.add_patch(Circle((mx, my), 24, facecolor="none", edgecolor=AUD_CORNER, linewidth=1.6, linestyle="-", zorder=11))
            if shown_per_cat[cat] < 2:
                shown_per_cat[cat] += 1
                try_place_badge(lx + 40, ly + 26, f"[{code}] 90°直角/锐角 ({iss.get('net', '')})", "#ffffff", AUD_CORNER, "#0e141b", ha="left")

        elif cat == "STUB_TRACE" and lx is not None:
            ax.add_patch(Circle((lx, ly), 28, facecolor="none", edgecolor="#fb923c", linewidth=2.0, linestyle=":", zorder=11))
            if shown_per_cat[cat] < 1:
                shown_per_cat[cat] += 1
                try_place_badge(lx - 20, ly + 36, f"[{code}] 悬空线头(Stub)", "#ffffff", "#c2410c", "#fed7aa")

        elif cat == "DRC_ERROR" and lx is not None:
            # Subtle dotted red markers only (avoid spamming text bubbles over the board)
            ax.add_patch(Circle((lx, ly), 18, facecolor="none", edgecolor=AUD_DRC, linewidth=1.1, linestyle=":", alpha=0.75, zorder=10.8))

    # Build concise, beginner-readable categorized diagnostic summary box
    cat_labels = [
        ("ANTENNA_KEEPOUT", "天线净空违规"),
        ("POWER_WIDTH", "电源线过细"),
        ("DECOUPLING_DISTANCE", "滤波电容过远"),
        ("LONG_DETOUR", "长线/绕远"),
        ("CORNER_ANGLE", "90°直角/锐角"),
        ("EXCESSIVE_VIAS", "换层过孔过多"),
        ("STUB_TRACE", "悬空线头(Stub)"),
        ("GND_STITCHING", "地过孔不足"),
        ("DRC_ERROR", "官方 DRC 报错"),
    ]
    summary_lines = ["【PCB 体检问题分类汇总】"]
    for key, cn_name in cat_labels:
        items = cat_summary.get(key)
        if not items:
            continue
        if key == "DRC_ERROR":
            drc_tot = audit.get("metrics", {}).get("drc_count", len(items))
            summary_lines.append(f"• {cn_name}: 共 {drc_tot} 处")
        elif len(items) == 1:
            summary_lines.append(f"• {cn_name}: {items[0]}")
        else:
            summary_lines.append(f"• {cn_name}: 共 {len(items)} 项（如 {items[0]}）")

    if len(summary_lines) > 1:
        ax.text(
            0.014,
            0.020,
            "\n".join(summary_lines),
            transform=ax.transAxes,
            color="#f1f5f9",
            fontsize=7.3,
            va="bottom",
            ha="left",
            zorder=15,
            bbox=dict(boxstyle="round,pad=0.45", facecolor="#111827", edgecolor="#475569", linewidth=1.0, alpha=0.92),
        )


def render_diagram(
    pcb: dict[str, Any],
    mode: str,
    output_path: Path,
    audit: dict[str, Any] | None = None,
    baseline: dict[str, Any] | None = None,
    show_zones: bool = False,
    title_override: str | None = None,
):
    min_x, min_y, max_x, max_y = compute_bounds(pcb)
    w = max(400.0, max_x - min_x)
    h = max(300.0, max_y - min_y)
    pad_x = w * 0.055
    pad_y = h * 0.065

    # Match crisp widescreen aspect ratio of reference images (~16:10)
    aspect = (w + 2 * pad_x) / (h + 2 * pad_y)
    fig_h = 8.6
    fig_w = max(11.0, min(16.0, fig_h * aspect))

    fig, ax = plt.subplots(figsize=(fig_w, fig_h), dpi=180)
    fig.patch.set_facecolor("#ffffff")
    ax.set_facecolor(BG_DARK)

    # Determine antenna keepout zones
    antenna_zones = list(pcb.get("antennaKeepouts") or [])
    if not antenna_zones and audit and audit.get("antennaZones"):
        antenna_zones = audit["antennaZones"]

    antenna_status = ""
    if mode == "routing":
        if audit:
            ant_err = audit["metrics"].get("antenna_trace_violations", 0) + audit["metrics"].get("antenna_via_violations", 0)
            antenna_status = "0 traces" if ant_err == 0 else f"{ant_err} violations"
        else:
            antenna_status = "0 traces"
    elif mode == "audit" and audit:
        ant_issues = [i for i in audit.get("issues", []) if i["category"] == "ANTENNA_KEEPOUT"]
        antenna_status = "VIOLATION!" if ant_issues else "0 traces"

    draw_board_base(ax, pcb, mode, antenna_zones, antenna_status)

    if mode == "placement":
        if show_zones:
            draw_zones_overlay(ax, pcb)
        draw_components(ax, pcb, mode="placement")
        draw_ratsnest(ax, pcb)

        # Subtle color legend for beginners at bottom-left
        legend_txt = "焊盘与飞线色标:  ■ 红=5V主电源   ■ 橙=3.3V电源   ■ 绿/青=信号线   ■ 灰=GND地"
        ax.text(
            0.015,
            0.018,
            legend_txt,
            transform=ax.transAxes,
            color="#cbd5e1",
            fontsize=7.6,
            ha="left",
            va="bottom",
            zorder=15,
            bbox=dict(boxstyle="round,pad=0.35", facecolor="#111827", edgecolor="#334155", alpha=0.86),
        )
        default_title = f"{(pcb.get('pcb') or {}).get('name', 'PCB')} — Pin-Aligned Placement & Ratsnest Check"

    elif mode == "routing":
        draw_components(ax, pcb, mode="routing")
        draw_tracks_and_vias(ax, pcb)

        # Compute metrics for title bar
        if audit and "metrics" in audit:
            m = audit["metrics"]
            t_mm = m["track_length_mm"]
            s_vias = m["signal_vias"]
            drc_n = m["drc_count"]
        else:
            t_mil = sum(math.hypot(float(t["x2"]) - float(t["x1"]), float(t["y2"]) - float(t["y1"])) for t in pcb.get("tracks") or [])
            t_mm = round(t_mil * MIL_TO_MM, 1)
            s_vias = sum(1 for v in pcb.get("vias") or [] if classify_net(v.get("net", "")) != "GND")
            drc_n = int((pcb.get("drc") or {}).get("count", 0))

        pcb_name = (pcb.get("pcb") or {}).get("name", "PCB_Main")
        if baseline and "metrics" in baseline:
            bm = baseline["metrics"]
            default_title = (
                f"VERIFIED {pcb_name} Layout & Routing | "
                f"Track={t_mm:.1f}mm (was {bm['track_length_mm']:.1f}mm) | "
                f"SigVias={s_vias} (was {bm['signal_vias']}) | DRC={drc_n}"
            )
        else:
            default_title = f"VERIFIED {pcb_name} Layout & Routing | Track={t_mm:.1f}mm | SigVias={s_vias} | DRC={drc_n}"

        legend_txt = "图例:  ━ 红线=顶层(TOP)   ━ 蓝线=底层(BOTTOM)   ◎ 绿环=信号过孔   ◎ 灰环=GND地孔"
        ax.text(
            0.015,
            0.018,
            legend_txt,
            transform=ax.transAxes,
            color="#cbd5e1",
            fontsize=7.6,
            ha="left",
            va="bottom",
            zorder=15,
            bbox=dict(boxstyle="round,pad=0.35", facecolor="#111827", edgecolor="#334155", alpha=0.86),
        )

    elif mode == "audit":
        draw_components(ax, pcb, mode="routing")
        draw_tracks_and_vias(ax, pcb)
        if audit:
            draw_audit_overlay(ax, audit)
            m = audit["metrics"]
            pcb_name = audit.get("pcbName", "PCB_Main")
            default_title = (
                f"AUDIT {pcb_name} | Score={audit['score']}/100 | "
                f"Track={m['track_length_mm']:.1f}mm | SigVias={m['signal_vias']} | "
                f"Critical={m['critical_count']} Warn={m['warning_count']} DRC={m['drc_count']}"
            )
        else:
            default_title = "PCB Audit Overlay"
    else:
        raise ValueError(f"Unknown mode: {mode}")

    ax.set_xlim(min_x - pad_x, max_x + pad_x)
    ax.set_ylim(min_y - pad_y, max_y + pad_y)
    ax.set_aspect("equal", adjustable="box")
    ax.set_title(title_override or default_title, fontsize=11.5, fontweight="bold", color="#111827", pad=8)
    ax.tick_params(colors="#1f2937", labelsize=8.5)
    for spine in ax.spines.values():
        spine.set_edgecolor("#1f2937")
        spine.set_linewidth(0.8)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    plt.tight_layout(pad=0.6)
    fig.savefig(output_path, dpi=180, facecolor="#ffffff")
    plt.close(fig)
    print(f"[OK] Rendered ({mode}): {output_path}")


def load_json_auto(path: Path) -> Any:
    raw = path.read_bytes()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        text = raw.decode("utf-16")
    else:
        text = raw.decode("utf-8-sig")
    start = text.find("{")
    if start > 0:
        text = text[start:]
    return json.loads(text)


def main():
    parser = argparse.ArgumentParser(description="Render dark-mode PCB beginner teaching diagrams.")
    parser.add_argument("--input", required=True, help="Path to PCB JSON")
    parser.add_argument("--mode", choices=["placement", "routing", "audit"], required=True)
    parser.add_argument("--output", required=True, help="Output PNG path")
    parser.add_argument("--audit", help="Path to audit_report.json (for audit or routing metrics)")
    parser.add_argument("--baseline", help="Path to before-optimization audit_report.json (for 'was ...' comparison)")
    parser.add_argument("--show-zones", action="store_true", help="Show functional zones & numbered order badges in placement mode")
    parser.add_argument("--title", help="Optional custom title override")
    args = parser.parse_args()

    pcb = unwrap_pcb(load_json_auto(Path(args.input)))
    audit = load_json_auto(Path(args.audit)) if args.audit else None
    baseline = load_json_auto(Path(args.baseline)) if args.baseline else None

    render_diagram(
        pcb=pcb,
        mode=args.mode,
        output_path=Path(args.output),
        audit=audit,
        baseline=baseline,
        show_zones=args.show_zones,
        title_override=args.title,
    )


if __name__ == "__main__":
    main()
