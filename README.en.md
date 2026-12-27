# PCB Beginner Coach — Interactive PCB Layout & Routing Teaching Skill for EasyEDA Pro / JLCEDA Pro

<p align="center">
  <a href="./README.md">简体中文</a> ·
  <strong>English</strong> ·
  <a href="./README.ja.md">日本語</a> ·
  <a href="./README.zh-TW.md">繁體中文</a> ·
  <a href="./README.ko.md">한국어</a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/EasyEDA_Pro_%7C_JLCEDA_Pro-CLI_v4.1.70+-2563eb?style=for-the-badge" alt="EasyEDA Pro CLI" />
  <img src="https://img.shields.io/badge/Python-3.10+-22c55e?style=for-the-badge&logo=python&logoColor=white" alt="Python" />
  <img src="https://img.shields.io/badge/Agent_Skill-Antigravity-7c3aed?style=for-the-badge" alt="Agent Skill" />
  <img src="https://img.shields.io/badge/License-Attribution_%26_Restricted-dc2626?style=for-the-badge" alt="Custom Attribution License" />
</p>

> **Bridge the hardest gap for hardware beginners: moving from a finished schematic to a clean, manufacturable PCB.**  
> Directly reads your live schematic and PCB data through the **EasyEDA Pro / JLCEDA Pro CLI**, coaches you step by step on **functional zoning, placement order, engineering rationale, routing hygiene, and DRC resolution**, and renders high-contrast dark-mode engineering diagrams.

---

## ✨ Key Capabilities

| Stage | Beginner Pain Point | What This Skill Delivers |
| :--- | :--- | :--- |
| **Stage A: Schematic → Placement Coaching** | Components dumped in a pile with tangled ratsnest airwires — no idea where to start or why parts go where | ① Extracts schematic components & authoritative netlist via CLI<br>② Teaches the **7-Step Placement Order** with physical/electrical reasoning<br>③ Renders dark-mode **Pin-Aligned Placement & Ratsnest Check** diagrams color-coded by net role |
| **Stage B: PCB Audit & Optimization** | Board is routed, but hidden pitfalls remain (thin power rails, distant decoupling caps, 90° corners, antenna keepout violations, long detours) | ① Extracts full PCB geometry (outline, pads, tracks, vias, pours, keepouts) & live DRC<br>② Runs a deterministic **10-Point Beginner PCB Auditor**<br>③ Renders **Diagnostic Audit Overlays** & **Before/After Verified Routing Diagrams** with exact fix steps |

---

## 🖼️ Visual Walkthrough Example

Using an **ESP32-C3 Smart Environment Node** (USB-C power, PTC fuse + Schottky reverse protection, AMS1117-3.3 LDO, ESP32-C3 Wi-Fi/BLE module, I2C sensor header, MOSFET load driver, and 4× M3 mounting holes) as a live walkthrough:

### Stage A: Schematic → 7-Step Pin-Aligned Placement Guide

When you ask *"I finished my schematic — how should I place the components on the PCB?"*, the skill walks through the golden 7-step placement sequence (**① Board Outline & Mounting Holes → ② External Connectors → ③ Core MCU & Antenna Keepout → ④ Decoupling Caps & Reset → ⑤ Power Protection & Regulation Chain → ⑥ Analog/Signal vs. High-Current Zoning → ⑦ Ratsnest Rotation Polish**):

![7-Step Functional Placement Guide](./assets/01_placement_guide_zones.png)

A clean engineering view (**Pin-Aligned Placement & Ratsnest Check**) is also generated so you can visually verify uncrossed airwires (**Red = 5V main power**, **Orange = 3.3V rail**, **Green/Cyan = signals**, **Slate = GND**):

![Clean Pin-Aligned Placement and Ratsnest Check](./assets/02_placement_clean_ratsnest.png)

> [!TIP]
> **Why Pin-Aligned Placement Matters**  
> On the `ESP32-C3-MINI-1`, the PCB antenna sits at the top (requiring a full-layer `ANTENNA KEEPOUT` right at the board edge), `3V3`/`EN` exit left, `I2C`/`PWM`/`LED` exit bottom, and `USB D+/D-` exit bottom-right. Placing the LDO & reset top-left, I2C bottom-left, USB-C bottom-center, and MOSFET driver right cuts vias and crossings by over 40% before you route a single trace.

---

### Stage B: Automated PCB Audit → Issue Overlay → Verified Optimization

#### 1. Diagnostic Audit Overlay (Flawed First-Draft PCB)

`analyze_pcb.py` quantitatively audits 10 beginner-critical categories and `render_pcb_diagrams.py --mode audit` highlights every finding directly on the dark-mode board:

![PCB Beginner V1 Diagnostic Audit Overlay](./assets/03_pcb_beginner_v1_audit.png)

**Detected Beginner Mistakes in This Example:**
- **Antenna Keepout Violation (Red Hatched Danger Zone)**: Missing keepout region under the RF antenna, bottom GND pour flooding under the antenna, and `I2C_SCL`/`I2C_SDA` traces routed straight across the antenna zone (> 15 dB RF attenuation).
- **Undersized Power Traces (Magenta Glow)**: `VBUS`, `5V_FUSED`, and `5V` routed with `8 mil (0.20 mm)` signal-width traces and `3V3` at `10 mil` — causing voltage drop, heating, and brownout resets under load.
- **Distant Decoupling Capacitors (Amber Dashed Arrows)**: `C3` (100nF) sits **`10.2 mm`** away from the power pin and `C1` (10uF) **`34.3 mm`** from the LDO `VIN` (target `≤ 3.0 mm`).
- **Severe Detours & Excessive Vias (Yellow Dashed Highlight)**: `LED_STAT` runs `67.4 mm` (`5.16×` shortest path) with 4 unnecessary layer-change vias; `I2C` detours `2.5×–3.1×`.
- **90° & Acute Acid-Trap Corners (Red Rings)** + **Dangling Stub** on `ESP_EN` + **Insufficient GND Stitching Vias** (only 1 GND via).

#### 2. Verified Routing & Before/After Comparison

After applying the step-by-step fixes, re-running with `--baseline` produces a **Verified Layout & Routing** chart (Top = Red, Bottom = Blue, width-proportional traces, glowing green-ring signal vias, slate GND stitching vias):

![Verified PCB V2 Layout and Routing](./assets/04_pcb_verified_v2_routing.png)

| Engineering Metric | Before (Beginner V1) | After (Verified V2) | Improvement |
| :--- | :---: | :---: | :--- |
| **Total Track Length** | `445.0 mm` | **`309.2 mm`** | **-30.5% shorter**, cleaner channels |
| **Power Trace Width (5V / 3.3V)** | `8 mil` / `10 mil` ❌ | **`26–30 mil` / `18–20 mil`** ✅ | Safe 1oz current margin & low IR drop |
| **Decoupling Cap `C3` Distance** | `10.2 mm` ❌ | **`≤ 2.5 mm`** ✅ | Tight high-frequency decoupling loop |
| **Antenna Keepout Zone** | Missing keepout + 2 traces ❌ | **Multi-layer `ANTENNA_KEEPOUT` + `0 traces`** ✅ | Zero RF obstruction |
| **Detoured Long Nets** | `3` nets (up to `5.16×`) ❌ | **`0` nets** ✅ | Direct pin-aligned routing |
| **GND Stitching Vias** | `1` via ❌ | **`14` vias** ✅ | Low-impedance dual-layer ground return |

---

## 🔍 10-Point Automated Audit Rules

1. **90° & Acute (< 90°) Corners**: Exact interior angle check on connected same-layer/same-net segments.
2. **Power Trace Width**: Classifies main power (`5V/VBUS/VCC/VBAT`), secondary rails (`3V3/AVCC`), and high-current load nets while excluding control signals (`PWM/CTRL/EN/SCL/SDA`).
3. **Decoupling Capacitor Distance**: Measures exact pad-to-IC-power-pin distance (`mm` & `mil`).
4. **Antenna Keepout & Pour Integrity**: Detects wireless modules (`ESP32/ESP8266/nRF52/Wi-Fi/BLE`) and verifies keepout regions, 0 crossing traces, 0 vias, and 0 overlapping copper pours.
5. **Long / Detoured Traces**: Compares actual routed length vs. Euclidean Minimum Spanning Tree (MST) length.
6. **Via DFM & GND Stitching**: Checks JLCPCB free-prototyping via rules (`≥ 0.3 mm` drill / `≥ 0.6 mm` diameter), excessive signal layer swaps, and missing GND stitching vias.
7. **Dangling Trace Stubs**: Finds unconnected copper stubs acting as unintended antennas.
8. **Board Edge Clearance**: Flags copper closer than `0.3 mm (12 mil)` to the board outline.
9. **Live DRC Translation**: Pulls `eda.pcb_Drc.checkDetailed()` and translates raw DRC errors into clear actionable fixes.
10. **Health Score (0–100) & Delta Metrics**: Structured JSON report for quantitative before/after tracking.

---

## 🚀 Installation & Requirements

### Prerequisites
- **EasyEDA Pro (`easyeda-pro`)** or **JLCEDA Pro (`lceda-pro`)** Desktop Client `v4.1.70+` (`v4.1.120+` recommended).
- **Python 3.10+** with plotting packages:
  ```bash
  pip install matplotlib numpy pillow
  ```

### Install the Skill
```bash
# Global install (recommended)
git clone https://github.com/FrostyT0216/pcb-beginner-coach.git ~/.agents/skills/pcb-beginner-coach

# Project-local install
git clone https://github.com/FrostyT0216/pcb-beginner-coach.git .agents/skills/pcb-beginner-coach
```

---

## 🛠️ Standalone Script Usage

```powershell
# 1. Extract live schematic & PCB JSON from EasyEDA Pro / JLCEDA Pro
lceda-pro invoke --session <sessionId> --code-file scripts/extract_sch.js | Out-String | Set-Content -Encoding utf8 sch.json
lceda-pro invoke --session <sessionId> --code-file scripts/extract_pcb.js | Out-String | Set-Content -Encoding utf8 pcb.json

# 2. Run the 10-point automated PCB auditor
python scripts/analyze_pcb.py --input pcb.json --output audit.json

# 3. Render dark-mode engineering diagrams
python scripts/render_pcb_diagrams.py --input pcb.json --mode placement --show-zones --output placement.png
python scripts/render_pcb_diagrams.py --input pcb.json --audit audit.json --mode audit --output audit.png
python scripts/render_pcb_diagrams.py --input pcb_v2.json --audit audit_v2.json --baseline audit.json --mode routing --output verified.png
```

---

## 📄 License & Restrictions

> [!IMPORTANT]
> Licensed under the **[PCB Beginner Coach Attribution & Restricted-Use License (v1.0)](./LICENSE)**:
> 1. **Mandatory Attribution**: Any use, modification, derivative work, tutorial, or redistribution must preserve the copyright notice and full license text, and prominently credit `FrostyT0216` with a link to `https://github.com/FrostyT0216/pcb-beginner-coach`.
> 2. **Strict Exclusion**: **Anthropic PBC**, its related products, services, and AI models, as well as **any individual or organizational user holding an active (live) Claude account**, are strictly excluded and granted **no license or permission of any kind** to use, execute, copy, modify, distribute, or train on this Software. See [LICENSE](./LICENSE) for full terms.
