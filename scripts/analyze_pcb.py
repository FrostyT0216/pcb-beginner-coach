#!/usr/bin/env python3
"""
analyze_pcb.py — Deterministic PCB Beginner Audit & Quality Engine.

Reads PCB JSON extracted via `extract_pcb.js` (or standard PCB JSON schema),
performs 10 beginner-critical checks:
  1. Right-angle (90 deg) and acute (< 90 deg) track corners
  2. Long / detoured traces (actual routed length vs MST shortest path)
  3. Decoupling capacitor pad-to-IC-power-pin distance
  4. Antenna keepout zone violations (tracks, vias, copper pours, or missing keepout)
  5. Power trace width sufficiency (5V/VBUS/VCC vs 3V3 vs high-current heater/motor)
  6. Signal via count, excessive layer transitions, via drill/diameter DFM, GND stitching vias
  7. Dangling trace stubs
  8. Board edge clearance
  9. Live JLCEDA Pro DRC violations summary & Chinese explanation
 10. Overall beginner-friendly score (0-100) and quantitative metrics

Usage:
  py analyze_pcb.py --input pcb_raw.json --output audit_report.json
"""

from __future__ import annotations
import argparse
import json
import math
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

MIL_TO_MM = 0.0254
MM_TO_MIL = 1.0 / MIL_TO_MM

# ---------- Net Classification Helpers ----------

SIGNAL_OVERRIDE_RE = re.compile(r"(DIN|DOUT|PWM|CTRL|GATE|EN\b|SIG|STAT|SCL|SDA|TX|RX|MOSI|MISO|SCK|SCLK|CLK|CS|INT|ADC|SENSE|FB|RST|KEY|BTN|LED_)", re.I)
HIGH_POWER_RE = re.compile(r"(HEAT|HEATER|MOTOR|LOAD_N|LOAD_P|PWR_OUT|VMOT|12V|24V|V_HEAT)", re.I)
MAIN_POWER_RE = re.compile(r"(^|\b|_)(\+?5V|VBUS|VBUS_IN|VCC|VBAT|VIN|USB_5V|5V0|5V_IN|5V_FUSED|5V_PROT)(\b|_|$)", re.I)
SEC_POWER_RE = re.compile(r"(^|\b|_)(\+?3V3|3\.3V|3V3_ANA|AVCC|AVDD|VDD|DVDD|VCC_3V3|V_3V3)(\b|_|$)", re.I)
GND_RE = re.compile(r"(^|\b|_)(GND|AGND|DGND|PGND|VSS|0V|SHIELD|GND_SWITCH)(\b|_|$)", re.I)
RF_MODULE_RE = re.compile(r"(ESP32|ESP8266|ESP-12|ESP-01|NRF52|NRF24|WIFI|BLE|BLUETOOTH|2\.4G|LORA|SX12|CC25|ANT-SMD|CA-C03)", re.I)
IC_DESIGNATOR_RE = re.compile(r"^U\d+", re.I)
CAP_DESIGNATOR_RE = re.compile(r"^C\d+", re.I)
CONN_DESIGNATOR_RE = re.compile(r"^(USB|J|CN|P|H)\d*", re.I)


def classify_net(net: str) -> str:
    n = (net or "").strip()
    if not n:
        return "UNCONNECTED"
    if GND_RE.search(n):
        return "GND"
    if SIGNAL_OVERRIDE_RE.search(n):
        return "SIGNAL"
    if HIGH_POWER_RE.search(n):
        return "HIGH_POWER"
    if MAIN_POWER_RE.search(n):
        return "MAIN_POWER"
    if SEC_POWER_RE.search(n):
        return "SEC_POWER"
    return "SIGNAL"


def dist(p1: tuple[float, float], p2: tuple[float, float]) -> float:
    return math.hypot(p1[0] - p2[0], p1[1] - p2[1])


def point_to_segment_dist(px: float, py: float, x1: float, y1: float, x2: float, y2: float) -> float:
    dx, dy = x2 - x1, y2 - y1
    l2 = dx * dx + dy * dy
    if l2 <= 1e-9:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / l2))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def segment_intersects_rect(x1: float, y1: float, x2: float, y2: float, rect: tuple[float, float, float, float]) -> bool:
    rx1, ry1, rx2, ry2 = rect
    # Quick bounding box reject
    if max(x1, x2) < rx1 or min(x1, x2) > rx2 or max(y1, y2) < ry1 or min(y1, y2) > ry2:
        return False
    # Endpoint inside rect
    if (rx1 <= x1 <= rx2 and ry1 <= y1 <= ry2) or (rx1 <= x2 <= rx2 and ry1 <= y2 <= ry2):
        return True
    # Check intersection with 4 rect edges
    edges = [
        (rx1, ry1, rx2, ry1),
        (rx2, ry1, rx2, ry2),
        (rx2, ry2, rx1, ry2),
        (rx1, ry2, rx1, ry1),
    ]

    def ccw(ax, ay, bx, by, cx, cy):
        return (cy - ay) * (bx - ax) > (by - ay) * (cx - ax)

    def seg_cross(ax, ay, bx, by, cx, cy, dx, dy):
        return (ccw(ax, ay, cx, cy, dx, dy) != ccw(bx, by, cx, cy, dx, dy)) and (
            ccw(ax, ay, bx, by, cx, cy) != ccw(ax, ay, bx, by, dx, dy)
        )

    for ex1, ey1, ex2, ey2 in edges:
        if seg_cross(x1, y1, x2, y2, ex1, ey1, ex2, ey2):
            return True
    return False


def poly_bbox(pts: list[list[float]]) -> tuple[float, float, float, float] | None:
    if not pts:
        return None
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return (min(xs), min(ys), max(xs), max(ys))


def rect_overlap(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> bool:
    return not (a[2] <= b[0] or a[0] >= b[2] or a[3] <= b[1] or a[1] >= b[3])


def mst_length(points: list[tuple[float, float]]) -> float:
    """Compute Euclidean Minimum Spanning Tree length for a set of pad centers."""
    n = len(points)
    if n < 2:
        return 0.0
    used = [False] * n
    min_edge = [float("inf")] * n
    min_edge[0] = 0.0
    total = 0.0
    for _ in range(n):
        u = -1
        for i in range(n):
            if not used[i] and (u == -1 or min_edge[i] < min_edge[u]):
                u = i
        used[u] = True
        total += min_edge[u]
        for v in range(n):
            if not used[v]:
                d = dist(points[u], points[v])
                if d < min_edge[v]:
                    min_edge[v] = d
    return total


def unwrap_pcb_data(raw: dict[str, Any]) -> dict[str, Any]:
    """Accept either JLCEDA CLI envelope {ok:true, value:{...}} or direct PCB JSON."""
    if isinstance(raw, dict) and "ok" in raw and "value" in raw and isinstance(raw["value"], dict):
        return raw["value"]
    return raw


def extract_outline_edges(pcb: dict[str, Any]) -> list[tuple[float, float, float, float]]:
    edges = []
    for poly in pcb.get("boardOutlines") or []:
        if len(poly) >= 2:
            for i in range(len(poly)):
                p1 = poly[i]
                p2 = poly[(i + 1) % len(poly)]
                if dist((p1[0], p1[1]), (p2[0], p2[1])) > 1e-3:
                    edges.append((float(p1[0]), float(p1[1]), float(p2[0]), float(p2[1])))
    for seg in pcb.get("outlineSegments") or []:
        if len(seg) == 2:
            edges.append((float(seg[0][0]), float(seg[0][1]), float(seg[1][0]), float(seg[1][1])))
    return edges


def analyze_pcb(pcb: dict[str, Any]) -> dict[str, Any]:
    components = pcb.get("components") or []
    tracks = pcb.get("tracks") or []
    vias = pcb.get("vias") or []
    pours = pcb.get("pours") or []
    regions = pcb.get("regions") or []
    drc_info = pcb.get("drc") or {"ok": True, "count": 0, "violations": []}
    outline_edges = extract_outline_edges(pcb)

    issues: list[dict[str, Any]] = []
    issue_seq = {"CRITICAL": 0, "WARNING": 0, "INFO": 0}

    def add_issue(
        severity: str,
        category: str,
        title: str,
        detail: str,
        fix: str,
        location: dict[str, Any] | None = None,
        net: str = "",
        designator: str = "",
        measured: str = "",
        recommended: str = "",
    ):
        issue_seq[severity] += 1
        prefix = {"CRITICAL": "E", "WARNING": "W", "INFO": "I"}[severity]
        code = f"{prefix}{issue_seq[severity]}"
        issues.append(
            {
                "id": code,
                "severity": severity,
                "category": category,
                "title": title,
                "net": net,
                "designator": designator,
                "measured": measured,
                "recommended": recommended,
                "location": location or {},
                "detail": detail,
                "fix": fix,
            }
        )

    # ---------- Collect All Pads ----------
    all_pads = []
    pads_by_net: dict[str, list[tuple[float, float, str, str]]] = defaultdict(list)
    pad_centers_with_radius: list[tuple[float, float, float, str]] = []
    fine_pitch_pads_by_net: dict[str, list[tuple[float, float]]] = defaultdict(list)
    power_source_pads: list[tuple[str, str, float, float]] = []  # (des, net, x, y) for connectors/fuses/regulators
    for comp in components:
        des = comp.get("designator", "")
        for p in comp.get("pads") or []:
            px, py = float(p.get("x", 0)), float(p.get("y", 0))
            pw, ph = float(p.get("width", 30)), float(p.get("height", 30))
            pr = max(pw, ph) / 2.0
            net = str(p.get("net", "") or "").strip()
            all_pads.append((px, py, net, des, str(p.get("number", ""))))
            pad_centers_with_radius.append((px, py, max(16.0, pr + 6.0), net))
            if net:
                pads_by_net[net].append((px, py, des, str(p.get("number", ""))))
                if min(pw, ph) <= 30.0:
                    fine_pitch_pads_by_net[net].append((px, py))
                if CONN_DESIGNATOR_RE.match(des) or re.match(r"^(F|D|L|Q)\d+", des, re.I):
                    if classify_net(net) in ("MAIN_POWER", "SEC_POWER", "HIGH_POWER"):
                        power_source_pads.append((des, net, px, py))

    via_centers: list[tuple[float, float, float, str]] = [
        (float(v["x"]), float(v["y"]), max(16.0, float(v.get("diameter", 24)) / 2.0 + 4.0), str(v.get("net", "") or "").strip())
        for v in vias
    ]
    poured_power_nets: set[str] = {
        str(pr.get("net", "") or "").strip()
        for pr in pours
        if str(pr.get("net", "") or "").strip() and classify_net(str(pr.get("net", "") or "")) != "GND"
    }
    used_track_layers = {int(t.get("layer", 1)) for t in tracks}
    used_pour_layers = {int(pr.get("layer", 1)) for pr in pours}
    is_single_layer_board = len(used_track_layers | used_pour_layers) <= 1 and len(vias) == 0

    # ---------- Track Metrics ----------
    total_track_mil = 0.0
    track_len_by_net: dict[str, float] = defaultdict(float)
    top_track_mil = 0.0
    bot_track_mil = 0.0

    for tr in tracks:
        x1, y1 = float(tr["x1"]), float(tr["y1"])
        x2, y2 = float(tr["x2"]), float(tr["y2"])
        seg_len = math.hypot(x2 - x1, y2 - y1)
        total_track_mil += seg_len
        net = str(tr.get("net", "") or "").strip()
        track_len_by_net[net] += seg_len
        if int(tr.get("layer", 1)) == 1:
            top_track_mil += seg_len
        elif int(tr.get("layer", 1)) == 2:
            bot_track_mil += seg_len

    # ---------- Via Metrics ----------
    sig_vias = [v for v in vias if classify_net(v.get("net", "")) != "GND"]
    gnd_vias = [v for v in vias if classify_net(v.get("net", "")) == "GND"]

    # ---------- CHECK 1: Right-Angle (90°) & Acute (< 90°) Corners ----------
    # Group endpoints by (layer, net) with quantized tolerance (1.5 mil)
    SNAP = 2.0

    def pt_key(x: float, y: float) -> tuple[int, int]:
        return (int(round(x / SNAP)), int(round(y / SNAP)))

    node_vectors: dict[tuple[int, str, tuple[int, int]], list[tuple[float, float, float, float, int]]] = defaultdict(list)
    for idx, tr in enumerate(tracks):
        if tr.get("type", "line") != "line":
            continue
        x1, y1, x2, y2 = float(tr["x1"]), float(tr["y1"]), float(tr["x2"]), float(tr["y2"])
        seg_len = math.hypot(x2 - x1, y2 - y1)
        if seg_len < 4.0:
            continue
        layer = int(tr.get("layer", 1))
        net = str(tr.get("net", "") or "").strip()
        ux, uy = (x2 - x1) / seg_len, (y2 - y1) / seg_len
        node_vectors[(layer, net, pt_key(x1, y1))].append((ux, uy, x1, y1, idx))
        node_vectors[(layer, net, pt_key(x2, y2))].append((-ux, -uy, x2, y2, idx))

    corner_findings = []
    for (layer, net, _k), vecs in node_vectors.items():
        if len(vecs) < 2:
            continue
        # Skip junctions sitting directly inside a pad or via copper land (no acid trap inside solid pad/via!)
        px0, py0 = vecs[0][2], vecs[0][3]
        on_pad_or_via = any(
            dist((px0, py0), (cx, cy)) <= r and (not cnet or not net or cnet == net)
            for cx, cy, r, cnet in pad_centers_with_radius
        ) or any(
            dist((px0, py0), (vx, vy)) <= vr and (not vnet or not net or vnet == net)
            for vx, vy, vr, vnet in via_centers
        )
        if on_pad_or_via:
            continue

        is_t_junction = len(vecs) > 2
        # Check if this 3-way junction is a clean 45-deg Y/T-branch off a straight trunk (two collinear vectors ~180 deg + one 45/135 branch)
        has_collinear_trunk = False
        if is_t_junction:
            for a in range(len(vecs)):
                for b in range(a + 1, len(vecs)):
                    d_ab = max(-1.0, min(1.0, vecs[a][0] * vecs[b][0] + vecs[a][1] * vecs[b][1]))
                    if math.degrees(math.acos(d_ab)) >= 170.0:
                        has_collinear_trunk = True
                        break
                if has_collinear_trunk:
                    break

        for i in range(len(vecs)):
            for j in range(i + 1, len(vecs)):
                ux1, uy1, px, py, _ = vecs[i]
                ux2, uy2, _, _, _ = vecs[j]
                dot = max(-1.0, min(1.0, ux1 * ux2 + uy1 * uy2))
                interior_deg = math.degrees(math.acos(dot))
                # 180 deg = straight line, 135 deg = standard 45-deg bend, 90 deg = right angle, <82 deg = acute acid trap!
                if interior_deg < 82.0:
                    # Skip the harmless 45-deg side of a standard 45-deg branch off a straight trunk
                    if has_collinear_trunk and interior_deg >= 40.0:
                        continue
                    corner_findings.append(("CRITICAL", layer, net, px, py, interior_deg))
                elif not is_t_junction and interior_deg <= 96.0:
                    corner_findings.append(("WARNING", layer, net, px, py, interior_deg))

    # Deduplicate nearby corners, then group cleanly by (severity, net) so beginners see clear summaries + all markers
    dedup_corners: list[tuple[str, int, str, float, float, float]] = []
    for sev, layer, net, px, py, ang in corner_findings:
        if any(dist((px, py), (c[3], c[4])) < 14.0 for c in dedup_corners):
            continue
        dedup_corners.append((sev, layer, net, px, py, ang))

    corners_by_group: dict[tuple[str, str], list[tuple[int, float, float, float]]] = defaultdict(list)
    for sev, layer, net, px, py, ang in dedup_corners:
        corners_by_group[(sev, net or "未命名")].append((layer, px, py, ang))

    for (sev, net), pts_list in corners_by_group.items():
        # Pick sharpest corner as primary location
        worst = min(pts_list, key=lambda t: t[3])
        layer, px, py, ang = worst
        layer_name = "顶层(TOP)" if layer == 1 else ("底层(BOTTOM)" if layer == 2 else f"层{layer}")
        kind = "锐角酸角走线" if sev == "CRITICAL" else "90°直角走线"
        cnt_suffix = f" ×{len(pts_list)}处" if len(pts_list) > 1 else ""
        add_issue(
            severity=sev,
            category="CORNER_ANGLE",
            title=f"{net} 存在{kind}{cnt_suffix} (最尖 {ang:.0f}°)",
            net=net,
            measured=f"共 {len(pts_list)} 处，最尖内角 {ang:.1f}° ({layer_name})",
            recommended="统一改为 135° 钝角（45° 折线）或圆弧拐角",
            location={
                "x": round(px, 1),
                "y": round(py, 1),
                "layer": layer,
                "markers": [[round(t[1], 1), round(t[2], 1)] for t in pts_list],
            },
            detail=f"网络 `{net}` 共检测到 {len(pts_list)} 处{kind}（最尖处位于 {layer_name} ({px:.0f}, {py:.0f}) mil，内角 {ang:.1f}°）。蚀刻时易形成酸角腐蚀，且高频拐角阻抗突变产生 EMI。",
            fix="在嘉立创EDA布线时按 Shift+Space 切换为 45° 折角模式，选中拐点拖出 45° 斜角或改用圆弧走线。",
        )

    # ---------- CHECK 2: Power Trace Width Check ----------
    # Metric-friendly thresholds (e.g. 0.50mm = 19.7mil passes MAIN_POWER; 0.35mm = 13.8mil passes SEC_POWER)
    # Also exempts short (< 1.4mm / 55mil) fine-pitch pad fanout necks and nets already carried by a copper pour.
    thin_power_by_net: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for tr in tracks:
        net = str(tr.get("net", "") or "").strip()
        role = classify_net(net)
        if role not in ("HIGH_POWER", "MAIN_POWER", "SEC_POWER"):
            continue
        w = float(tr.get("width", 10))
        x1, y1, x2, y2 = float(tr["x1"]), float(tr["y1"]), float(tr["x2"]), float(tr["y2"])
        seg_len = math.hypot(x2 - x1, y2 - y1)
        if seg_len < 6.0:
            continue
        # Exempt short fine-pitch pad exit neckdown (<= 55 mil / 1.4 mm touching a narrow <= 30 mil pad)
        if seg_len <= 55.0:
            fp_pads = fine_pitch_pads_by_net.get(net, [])
            if any(dist((x1, y1), fp) <= 24.0 or dist((x2, y2), fp) <= 24.0 for fp in fp_pads):
                continue
        # If this power net is already poured as a copper plane, ignore short tie stubs <= 100 mil
        if net in poured_power_nets and seg_len <= 100.0:
            continue
        if role == "HIGH_POWER" and w < 24.0:
            thin_power_by_net[net].append({"track": tr, "req": 28.0, "sev": "CRITICAL" if w < 16.0 else "WARNING", "role": role})
        elif role == "MAIN_POWER" and w < 19.0:
            thin_power_by_net[net].append({"track": tr, "req": 24.0, "sev": "CRITICAL" if w < 14.0 else "WARNING", "role": role})
        elif role == "SEC_POWER" and w < 13.5:
            thin_power_by_net[net].append({"track": tr, "req": 16.0, "sev": "CRITICAL" if w < 10.5 else "WARNING", "role": role})

    for net, items in thin_power_by_net.items():
        min_w = min(float(it["track"]["width"]) for it in items)
        req_w = items[0]["req"]
        sev = "CRITICAL" if any(it["sev"] == "CRITICAL" for it in items) else "WARNING"
        # Pick longest thin segment for marker placement
        rep = max(items, key=lambda it: math.hypot(it["track"]["x2"] - it["track"]["x1"], it["track"]["y2"] - it["track"]["y1"]))["track"]
        mx, my = (float(rep["x1"]) + float(rep["x2"])) / 2.0, (float(rep["y1"]) + float(rep["y2"])) / 2.0
        add_issue(
            severity=sev,
            category="POWER_WIDTH",
            title=f"电源网络 {net} 走线过细",
            net=net,
            measured=f"最细 {min_w:.1f} mil ({min_w * MIL_TO_MM:.2f} mm)，共 {len(items)} 段",
            recommended=f"≥ {req_w:.0f} mil ({req_w * MIL_TO_MM:.2f} mm)",
            location={
                "x": round(mx, 1),
                "y": round(my, 1),
                "segments": [[float(it["track"]["x1"]), float(it["track"]["y1"]), float(it["track"]["x2"]), float(it["track"]["y2"])] for it in items],
            },
            detail=f"电源网络 `{net}` 有 {len(items)} 段导线宽度仅 {min_w:.1f} mil ({min_w * MIL_TO_MM:.2f} mm)，大电流通过时电阻大、压降明显，可能导致芯片供电跌落重启或铜皮温升过高。",
            fix=f"在嘉立创EDA中选中 `{net}` 的电源干线（可按 H 高亮该网络），在右侧属性面板将线宽统一加宽至 {req_w:.0f} mil ({req_w * MIL_TO_MM:.2f} mm) 以上；大功率回路可用铜皮填充。",
        )

    # ---------- CHECK 3: Decoupling Capacitor Distance to IC Power Pins ----------
    ic_power_pads: list[tuple[str, str, str, float, float]] = []  # (des, pin, net, x, y)
    for comp in components:
        des = comp.get("designator", "")
        if IC_DESIGNATOR_RE.match(des):
            for p in comp.get("pads") or []:
                net = str(p.get("net", "") or "").strip()
                if classify_net(net) in ("MAIN_POWER", "SEC_POWER"):
                    ic_power_pads.append((des, str(p.get("number", "")), net, float(p["x"]), float(p["y"])))

    for comp in components:
        des = comp.get("designator", "")
        if not CAP_DESIGNATOR_RE.match(des):
            continue
        pads = comp.get("pads") or []
        pad_nets = [str(p.get("net", "") or "").strip() for p in pads]
        has_gnd = any(classify_net(n) == "GND" for n in pad_nets)
        pwr_pads = [p for p in pads if classify_net(str(p.get("net", "") or "").strip()) in ("MAIN_POWER", "SEC_POWER")]
        if not (has_gnd and pwr_pads):
            continue
        # Only check small decoupling/bypass caps (<= 22uF or unspecified; still check bulk caps with looser note)
        val_str = str(comp.get("value", "") or comp.get("name", ""))
        is_bulk = bool(re.search(r"(47u|100u|220u|470u|1000u)", val_str, re.I))
        cp = pwr_pads[0]
        cnet = str(cp.get("net", "")).strip()
        cx, cy = float(cp["x"]), float(cp["y"])
        # Find nearest IC pad on same power net
        same_net_ic = [ip for ip in ic_power_pads if ip[2] == cnet]
        if not same_net_ic:
            continue
        # If this capacitor is placed right next to a power input connector/fuse/TVS/regulator transistor (<= 7.0 mm), it serves that stage rather than a distant IC!
        near_pwr_entry = any(
            dist((cx, cy), (px, py)) <= 280.0
            for _des, pnet, px, py in power_source_pads
            if pnet == cnet
        )
        nearest = min(same_net_ic, key=lambda ip: dist((cx, cy), (ip[3], ip[4])))
        d_mil = dist((cx, cy), (nearest[3], nearest[4]))
        if near_pwr_entry and d_mil > 200.0:
            continue
        d_mm = d_mil * MIL_TO_MM
        limit_warn = 240.0 if is_bulk else 160.0  # 6.1mm for bulk, 4.0mm for decoupling
        limit_crit = 360.0 if is_bulk else 250.0  # 9.1mm for bulk, 6.35mm for decoupling
        if d_mil > limit_warn:
            sev = "CRITICAL" if d_mil > limit_crit else "WARNING"
            add_issue(
                severity=sev,
                category="DECOUPLING_DISTANCE",
                title=f"滤波电容 {des} 距 {nearest[0]} 电源脚过远",
                net=cnet,
                designator=des,
                measured=f"{d_mm:.1f} mm ({d_mil:.0f} mil)",
                recommended="≤ 3.0 mm (≤ 120 mil)",
                location={
                    "x": round(cx, 1),
                    "y": round(cy, 1),
                    "target_x": round(nearest[3], 1),
                    "target_y": round(nearest[4], 1),
                    "target_ic": nearest[0],
                },
                detail=f"去耦/滤波电容 `{des}` ({val_str or cnet}) 距离最近芯片 `{nearest[0]}` 的 `{cnet}` 电源引脚达 {d_mm:.1f} mm ({d_mil:.0f} mil)。走线寄生电感约 {d_mm:.1f} nH，会削弱高频去耦效果，导致芯片电源纹波增大。",
                fix=f"将 `{des}` 拖拽到紧贴 `{nearest[0]}` 第 {nearest[1]} 脚（`{cnet}`）3 mm 以内，并确保电流先经过 `{des}` 焊盘再进入 `{nearest[0]}` 引脚，电容另一端就近打 GND 过孔。",
            )

    # ---------- CHECK 4: Antenna Keepout & Copper Pour Violations ----------
    antenna_zones: list[dict[str, Any]] = []
    # Explicit antennaKeepouts in JSON (if provided)
    for kz in pcb.get("antennaKeepouts") or []:
        if "bbox" in kz:
            antenna_zones.append({"name": kz.get("name", "ANTENNA KEEPOUT"), "bbox": tuple(kz["bbox"]), "has_region": kz.get("has_region", True)})

    # Explicit keepout regions from JLCEDA PCB_PrimitiveRegion
    region_bboxes = []
    for rg in regions:
        rname = str(rg.get("name", "") or "")
        rules = rg.get("ruleType") or []
        is_no_pour = isinstance(rules, list) and (7 in rules or "NO_POURS" in [str(x) for x in rules])
        for poly in rg.get("polygons") or []:
            bb = poly_bbox(poly)
            if bb:
                region_bboxes.append((rname, bb, rg, is_no_pour))
                if re.search(r"(ANT|RF|WIFI|BLE|KEEP)", rname, re.I) or is_no_pour:
                    antenna_zones.append({"name": rname or "ANTENNA KEEPOUT", "bbox": bb, "has_region": True})

    # Auto-detect RF modules or discrete chip antennas if no explicit antenna zone given
    rf_modules = [
        c for c in components
        if RF_MODULE_RE.search(f"{c.get('name', '')} {c.get('footprint', '')} {c.get('value', '')} {c.get('manufacturerId', '')}")
        or re.match(r"^ANT\d+", str(c.get("designator", "")), re.I)
    ]
    if rf_modules and not antenna_zones:
        for rf in rf_modules:
            bb = rf.get("bbox")
            if bb and len(bb) == 4:
                # ESP32/RF PCB antenna sits above the top padless edge of the module (extends ~260mil outward)
                x1, y1, x2, y2 = [float(v) for v in bb]
                ant_bb = (x1, y2 - 15.0, x2, y2 + 275.0)
                has_rg = any(rect_overlap(ant_bb, rbb) and is_np for _, rbb, _, is_np in region_bboxes)
                antenna_zones.append({"name": f"{rf.get('designator', 'U1')} ANTENNA KEEPOUT", "bbox": ant_bb, "has_region": has_rg})

    antenna_trace_violations = 0
    antenna_via_violations = 0
    antenna_pour_violations = 0

    for az in antenna_zones:
        abb = az["bbox"]
        ax = (abb[0] + abb[2]) / 2.0
        ay = (abb[1] + abb[3]) / 2.0

        # 4a. Check missing keepout region
        if not az.get("has_region", True):
            add_issue(
                severity="CRITICAL",
                category="ANTENNA_KEEPOUT",
                title="无线模块天线区未设置禁止铺铜区",
                measured="缺少 Keepout/禁止铺铜区域",
                recommended="顶层+底层全层放置禁止铺铜与禁止走线区",
                location={"x": round(ax, 1), "y": round(ay, 1), "bbox": list(abb)},
                detail=f"检测到无线模组区域 `{az['name']}` 尚未放置禁止铺铜区域（Keepout Region）。整板一键铺铜时铜箔会直接覆盖天线下方，造成 Wi-Fi/BLE 信号严重衰减。",
                fix="在嘉立创EDA顶部菜单选择「放置 → 禁止区域」，框选天线投影区（向外多留 1~2 mm），勾选「禁止铺铜、禁止布线、禁止过孔」，并作用于全部铜层（或顶层+底层）。",
            )

        # 4b. Check tracks crossing antenna keepout
        bad_tracks = []
        for tr in tracks:
            if segment_intersects_rect(float(tr["x1"]), float(tr["y1"]), float(tr["x2"]), float(tr["y2"]), abb):
                bad_tracks.append(tr)
        if bad_tracks:
            antenna_trace_violations += len(bad_tracks)
            nets_str = ", ".join(sorted({str(t.get("net", "") or "未命名") for t in bad_tracks}))
            add_issue(
                severity="CRITICAL",
                category="ANTENNA_KEEPOUT",
                title=f"天线净空区被 {len(bad_tracks)} 段走线侵入",
                net=nets_str,
                measured=f"{len(bad_tracks)} 段走线穿过天线净空区",
                recommended="天线净空区必须 0 走线、0 过孔、0 铺铜",
                location={
                    "x": round(ax, 1),
                    "y": round(ay, 1),
                    "bbox": list(abb),
                    "segments": [[float(t["x1"]), float(t["y1"]), float(t["x2"]), float(t["y2"])] for t in bad_tracks],
                },
                detail=f"网络 `{nets_str}` 的 {len(bad_tracks)} 段走线直接穿过了 `{az['name']}` 区域。铜走线会耦合射频能量并改变天线阻抗，导致无线通信距离锐减或丢包。",
                fix=f"将穿过天线区域的 `{nets_str}` 走线全部改道，从无线模组下方或两侧绕行，确保天线净空区内彻底清空（0 traces）。",
            )

        # 4c. Check vias inside antenna keepout
        bad_vias = [v for v in vias if abb[0] <= float(v["x"]) <= abb[2] and abb[1] <= float(v["y"]) <= abb[3]]
        if bad_vias:
            antenna_via_violations += len(bad_vias)
            add_issue(
                severity="CRITICAL",
                category="ANTENNA_KEEPOUT",
                title=f"天线净空区内存在 {len(bad_vias)} 个过孔",
                measured=f"{len(bad_vias)} 个过孔",
                recommended="0 个过孔",
                location={"x": round(ax, 1), "y": round(ay, 1), "bbox": list(abb)},
                detail=f"`{az['name']}` 区域内部发现了 {len(bad_vias)} 个金属过孔，过孔金属柱会严重劣化天线辐射方向图。",
                fix="删除或移出天线净空区内的所有过孔。",
            )

        # 4d. Check copper pours overlapping antenna keepout without keepout cutout
        bad_pours = []
        for pr in pours:
            for poly in pr.get("polygons") or []:
                pbb = poly_bbox(poly)
                if pbb and rect_overlap(pbb, abb) and not az.get("has_region", True):
                    bad_pours.append(pr)
                    break
        if bad_pours:
            antenna_pour_violations += len(bad_pours)
            add_issue(
                severity="CRITICAL",
                category="ANTENNA_KEEPOUT",
                title="铺铜覆盖了天线净空区（未挖空）",
                measured=f"{len(bad_pours)} 个铜皮覆盖天线区",
                recommended="天线区域禁止铺铜",
                location={"x": round(ax, 1), "y": round(ay, 1), "bbox": list(abb)},
                detail="检测到铺铜边框覆盖了天线区域且该处缺少禁止铺铜区域，实心铜面会像金属盾牌一样屏蔽天线辐射。",
                fix="在天线区放置全层禁止铺铜区域后，按 Shift+B 重建所有铺铜，确认天线区完全挖空。",
            )

    # ---------- CHECK 5: Long & Detoured Traces ----------
    for net, actual_mil in track_len_by_net.items():
        if not net or classify_net(net) == "GND":
            continue
        pts = [(p[0], p[1]) for p in pads_by_net.get(net, [])]
        if len(pts) < 2:
            continue
        mst_mil = mst_length(pts)
        if mst_mil < 150.0:
            continue
        ratio = actual_mil / mst_mil
        actual_mm = actual_mil * MIL_TO_MM
        mst_mm = mst_mil * MIL_TO_MM
        if actual_mm > 32.0 and ratio > 1.85:
            # Grab segments of this net for highlight
            net_segs = [
                [float(t["x1"]), float(t["y1"]), float(t["x2"]), float(t["y2"])]
                for t in tracks
                if str(t.get("net", "")).strip() == net
            ]
            mid_seg = net_segs[len(net_segs) // 2] if net_segs else [pts[0][0], pts[0][1], pts[0][0], pts[0][1]]
            mx, my = (mid_seg[0] + mid_seg[2]) / 2.0, (mid_seg[1] + mid_seg[3]) / 2.0
            sev = "WARNING" if ratio < 2.5 else "CRITICAL"
            add_issue(
                severity=sev,
                category="LONG_DETOUR",
                title=f"网络 {net} 走线严重绕远",
                net=net,
                measured=f"实走 {actual_mm:.1f} mm（最短直线 {mst_mm:.1f} mm，绕行 {ratio:.2f}×）",
                recommended=f"≤ {mst_mm * 1.45:.1f} mm（绕行比 ≤ 1.5×）",
                location={"x": round(mx, 1), "y": round(my, 1), "segments": net_segs},
                detail=f"网络 `{net}` 实际走线长达 {actual_mm:.1f} mm，是焊盘最短连接长度 ({mst_mm:.1f} mm) 的 {ratio:.2f} 倍，存在明显绕大圈现象，增大寄生电容与干扰拾取。",
                fix=f"检查 `{net}` 两端器件朝向是否可旋转对齐，或使用 1~2 个过孔在底层短跨桥直连，避免绕板边缘走长线。",
            )

    # ---------- CHECK 6: Via Count, DFM Sizes & GND Stitching ----------
    vias_by_net: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for v in vias:
        vnet = str(v.get("net", "") or "").strip()
        vias_by_net[vnet].append(v)
        hd = float(v.get("holeDiameter", 12))
        od = float(v.get("diameter", 24))
        if hd < 11.4 or od < 19.5:  # < 0.29mm hole or < 0.50mm outer dia
            add_issue(
                severity="CRITICAL",
                category="VIA_DFM",
                title="过孔尺寸超出嘉立创免费打样工艺限制",
                net=vnet,
                measured=f"内径 {hd * MIL_TO_MM:.2f}mm / 外径 {od * MIL_TO_MM:.2f}mm",
                recommended="内径 ≥ 0.30 mm (12 mil) / 外径 ≥ 0.60 mm (24 mil)",
                location={"x": round(float(v["x"]), 1), "y": round(float(v["y"]), 1)},
                detail=f"过孔 ({v['x']:.0f}, {v['y']:.0f}) 孔径仅 {hd * MIL_TO_MM:.2f} mm，小于 0.30 mm 将触发额外高难度工艺收费。",
                fix="在属性栏或设计规则中将过孔规格统一改为 0.3 mm / 0.6 mm（12 / 24 mil）。",
            )

    for vnet, vlist in vias_by_net.items():
        if classify_net(vnet) == "SIGNAL" and len(vlist) >= 4:
            add_issue(
                severity="WARNING",
                category="EXCESSIVE_VIAS",
                title=f"信号网络 {vnet} 换层过孔偏多 ({len(vlist)} 个)",
                net=vnet,
                measured=f"{len(vlist)} 个信号过孔",
                recommended="单条常规信号线 ≤ 2 个过孔",
                location={"x": round(float(vlist[0]["x"]), 1), "y": round(float(vlist[0]["y"]), 1)},
                detail=f"信号网络 `{vnet}` 反复在顶底层之间切换了 {len(vlist)} 次，既增加了过孔寄生电感，也在底层地平面打出了多余槽孔。",
                fix="调整相邻走线顺序，尽量让信号在顶层直达，仅在跨线冲突处用 1 对（2 个）过孔从底层短跨。",
            )

    if len(tracks) >= 10 and len(gnd_vias) < 4 and not is_single_layer_board:
        add_issue(
            severity="INFO",
            category="GND_STITCHING",
            title="缺少足够的 GND 缝合过孔（地过孔）",
            net="GND",
            measured=f"仅 {len(gnd_vias)} 个 GND 过孔",
            recommended="双面板建议 ≥ 8~15 个 GND 缝合过孔",
            detail=f"当前整板仅有 {len(gnd_vias)} 个 GND 过孔。双面板顶底层铺地时，若缺少缝合过孔把两层地铜皮“缝”在一起，顶层孤立铜皮会变成噪声耦合天线。",
            fix="在去耦电容 GND 端、主控芯片底部散热区、功率地周围以及空白区域，均匀放置 0.3/0.6 mm 的 GND 缝合过孔。",
        )

    # ---------- CHECK 6b: Layout Craft & Bottom-Side SMD Reminder ----------
    bot_comps = [c.get("designator", "") for c in components if int(c.get("layer", 1)) == 2]
    if bot_comps and len(components) >= 6:
        add_issue(
            severity="INFO",
            category="LAYOUT_CRAFT",
            title=f"有 {len(bot_comps)} 个元件放置在底层 ({', '.join(bot_comps[:4])}{'...' if len(bot_comps)>4 else ''})",
            measured=f"底层器件 {len(bot_comps)} 个",
            recommended="新手双面板尽量全元件单面贴装（全部放顶层 Top）",
            detail="双面贴片会显著增加手焊难度与立创 SMT 双面贴片加工费；除非结构/外壳高度受限，优先把所有器件统一摆在顶层。",
            fix="选中底层器件按 F 键翻转到顶层重新排布（若为刻意背面放置的直插/测试件可忽略）。",
        )

    # ---------- CHECK 7: Dangling Track Stubs ----------
    # Count endpoint incidence against other segments, pads, and vias
    endpoint_hits: dict[tuple[int, str, tuple[int, int]], int] = defaultdict(int)
    for tr in tracks:
        layer = int(tr.get("layer", 1))
        net = str(tr.get("net", "") or "").strip()
        endpoint_hits[(layer, net, pt_key(float(tr["x1"]), float(tr["y1"])))] += 1
        endpoint_hits[(layer, net, pt_key(float(tr["x2"]), float(tr["y2"])))] += 1

    stub_count = 0
    for tr in tracks:
        layer = int(tr.get("layer", 1))
        net = str(tr.get("net", "") or "").strip()
        for px, py in ((float(tr["x1"]), float(tr["y1"])), (float(tr["x2"]), float(tr["y2"]))):
            if endpoint_hits[(layer, net, pt_key(px, py))] > 1:
                continue
            # Check if near any pad or via (within 18 mil)
            near_pad = any(dist((px, py), (p[0], p[1])) <= 22.0 for p in pads_by_net.get(net, []))
            near_via = any(dist((px, py), (float(v["x"]), float(v["y"]))) <= 18.0 for v in vias_by_net.get(net, []))
            # Also check T-connection onto another segment interior of same layer/net
            near_seg = False
            if not near_pad and not near_via:
                for other in tracks:
                    if other is tr:
                        continue
                    if int(other.get("layer", 1)) == layer and str(other.get("net", "")).strip() == net:
                        if point_to_segment_dist(px, py, float(other["x1"]), float(other["y1"]), float(other["x2"]), float(other["y2"])) <= 4.0:
                            near_seg = True
                            break
            if not (near_pad or near_via or near_seg):
                stub_count += 1
                if stub_count <= 5:
                    add_issue(
                        severity="WARNING",
                        category="STUB_TRACE",
                        title="存在悬空线头（Stub / 残枝）",
                        net=net,
                        measured=f"悬空端点 ({px:.0f}, {py:.0f}) mil",
                        recommended="清除所有悬空残枝导线",
                        location={"x": round(px, 1), "y": round(py, 1)},
                        detail=f"网络 `{net}` 在 ({px:.0f}, {py:.0f}) mil 处有一段未连接到任何焊盘或过孔的悬空线头，易形成天线效应或误短路。",
                        fix="选中该残留线段直接按 Delete 删除。",
                    )

    # ---------- CHECK 8: Board Edge Clearance ----------
    if outline_edges:
        edge_violations = 0
        for tr in tracks:
            w = float(tr.get("width", 10))
            for px, py in ((float(tr["x1"]), float(tr["y1"])), (float(tr["x2"]), float(tr["y2"]))):
                min_edge_d = min(point_to_segment_dist(px, py, ex1, ey1, ex2, ey2) for ex1, ey1, ex2, ey2 in outline_edges) - w / 2.0
                if min_edge_d < 11.5:  # < 0.29mm
                    edge_violations += 1
                    if edge_violations <= 3:
                        add_issue(
                            severity="WARNING",
                            category="EDGE_CLEARANCE",
                            title="走线距板框过近（存在铣边露铜风险）",
                            net=str(tr.get("net", "")),
                            measured=f"距板边 {max(0.0, min_edge_d) * MIL_TO_MM:.2f} mm ({max(0.0, min_edge_d):.1f} mil)",
                            recommended="≥ 0.30 mm（推荐 ≥ 0.50 mm / 20 mil）",
                            location={"x": round(px, 1), "y": round(py, 1)},
                            detail=f"走线在 ({px:.0f}, {py:.0f}) mil 处距离板框仅 {max(0.0, min_edge_d) * MIL_TO_MM:.2f} mm，工厂 V-CUT/锣边加工时可能伤及铜皮。",
                            fix="将该段走线向板内推入至少 0.5 mm（20 mil）。",
                        )

    # ---------- CHECK 9: Official JLCEDA DRC Violations ----------
    drc_viols = drc_info.get("violations") or []
    drc_count = int(drc_info.get("count", len(drc_viols)))
    for dv in drc_viols[:10]:
        add_issue(
            severity="CRITICAL",
            category="DRC_ERROR",
            title=f"官方 DRC 报错：{dv.get('ruleName') or dv.get('errorType') or '规则违规'}",
            measured=f"实测间距 {dv['minDistanceMil']:.1f} mil" if dv.get("minDistanceMil") is not None else (dv.get("explanation") or "DRC 违规"),
            recommended=f"规则要求 ≥ {dv['clearanceMil']:.1f} mil" if dv.get("clearanceMil") is not None else "DRC 必须归零 (DRC = 0)",
            location={"x": round(float(dv.get("x", 0)), 1), "y": round(float(dv.get("y", 0)), 1)},
            detail=f"JLCEDA Pro 官方 DRC 在 ({dv.get('x', 0):.0f}, {dv.get('y', 0):.0f}) mil 报出：`{dv.get('explanation') or dv.get('errorType')}`（涉及 {dv.get('obj1', '')} 与 {dv.get('obj2', '')}）。",
            fix="在嘉立创EDA底部「设计规则检查」面板双击该条目自动定位，按提示拉开间距或修复断线/短路后重新运行 DRC 验证归零。",
        )

    # ---------- Score Calculation ----------
    crit_n = issue_seq["CRITICAL"]
    warn_n = issue_seq["WARNING"]
    info_n = issue_seq["INFO"]
    score = max(0, min(100, 100 - crit_n * 14 - warn_n * 6 - info_n * 2))

    report = {
        "schemaVersion": "1.0",
        "projectName": (pcb.get("project") or {}).get("name", "PCB"),
        "pcbName": (pcb.get("pcb") or {}).get("name", "PCB_Main"),
        "score": score,
        "grade": "A (可直接打样)" if score >= 90 and crit_n == 0 else ("B (小幅优化后打样)" if score >= 75 and crit_n == 0 else ("C (需整改后再打样)" if score >= 50 else "D (存在严重隐患，禁止直接打样)")),
        "metrics": {
            "component_count": len(components),
            "track_segment_count": len(tracks),
            "track_length_mil": round(total_track_mil, 1),
            "track_length_mm": round(total_track_mil * MIL_TO_MM, 1),
            "top_track_mm": round(top_track_mil * MIL_TO_MM, 1),
            "bottom_track_mm": round(bot_track_mil * MIL_TO_MM, 1),
            "signal_vias": len(sig_vias),
            "gnd_vias": len(gnd_vias),
            "total_vias": len(vias),
            "drc_count": max(0, drc_count),
            "antenna_trace_violations": antenna_trace_violations,
            "antenna_via_violations": antenna_via_violations,
            "antenna_pour_violations": antenna_pour_violations,
            "critical_count": crit_n,
            "warning_count": warn_n,
            "info_count": info_n,
        },
        "antennaZones": [
            {"name": az["name"], "bbox": [round(v, 1) for v in az["bbox"]], "has_region": az.get("has_region", True)}
            for az in antenna_zones
        ],
        "issues": issues,
    }
    return report


def load_json_auto(path: Path) -> Any:
    raw = path.read_bytes()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        text = raw.decode("utf-16")
    else:
        text = raw.decode("utf-8-sig")
    # Strip any non-JSON prefix lines (e.g., CLI warnings) if present
    start = text.find("{")
    if start > 0:
        text = text[start:]
    return json.loads(text)


def main():
    parser = argparse.ArgumentParser(description="Analyze PCB JSON for beginner design mistakes.")
    parser.add_argument("--input", required=True, help="Path to PCB JSON (from extract_pcb.js or custom schema)")
    parser.add_argument("--output", required=True, help="Path to write audit_report.json")
    args = parser.parse_args()

    raw = load_json_auto(Path(args.input))
    pcb = unwrap_pcb_data(raw)
    report = analyze_pcb(pcb)

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    m = report["metrics"]
    print(
        f"[OK] PCB Audit Complete: {report['pcbName']} | Score={report['score']}/100 ({report['grade']}) | "
        f"Track={m['track_length_mm']}mm | SigVias={m['signal_vias']} | GndVias={m['gnd_vias']} | "
        f"DRC={m['drc_count']} | Critical={m['critical_count']} Warning={m['warning_count']} Info={m['info_count']}"
    )


if __name__ == "__main__":
    main()
