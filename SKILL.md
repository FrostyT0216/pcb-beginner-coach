---
name: pcb-beginner-coach
description: >-
  Interactive schematic & PCB design coach for beginners using JLCEDA Pro /
  EasyEDA Pro CLI (嘉立创EDA专业版). Enforces strict 3-stage gating: (Stage 0)
  deeply extracts multi-board schematics (resolving MPN/LCSC C-numbers, pin
  types, NC flags, annotations, and live ERC), audits BOM/LCSC value mismatches,
  USB-C CC resistors, net-label typos, and floating pins, then verifies every
  key IC against official online datasheets (pinout, voltage/dropout, VIH/VIL
  logic levels, strapping/boot pins, peripheral formulas); (Stage A) when PCB is
  unrouted, teaches ONLY 7-step pin-aligned placement & layout craft via a
  self-contained interactive HTML coaching app; (Stage B) once routed, audits
  the PCB (corners, power width & pours, decoupling distance, antenna keepout,
  detours, via DFM/stitching, stubs, edge clearance, live DRC) with an
  interactive dark-mode before/after workbench. Output always matches the user's
  language.
  Trigger on: "检查原理图", "原理图有没有错", "查数据手册", "核对芯片手册",
  "画完原理图怎么画PCB", "PCB布局教学", "元件怎么摆放", "教我画PCB",
  "PCB新手", "帮我检查PCB", "走线检查", "DRC优化", "滤波电容距离",
  "天线禁止铺铜", "电源加宽", "schematic review", "datasheet check",
  "PCB review", "PCB layout coach", "how to place PCB components".
---

# PCB Beginner Coach (Schematic, Layout & Routing Mentor)

End-to-end hardware mentor for beginners using **JLCEDA Pro (`lceda-pro`)** / **EasyEDA Pro (`easyeda-pro`)** CLI. The dark-mode interactive HTML workbench UI and canvas engine are built into [templates/pcb_coach_interactive.html](./templates/pcb_coach_interactive.html) and [scripts/build_interactive_coach.py](./scripts/build_interactive_coach.py)—generate only structured verification data (`sch_audit.json` / `datasheetFindings`) and placement tutorials (`coach_plan.json`) from real extracted project data, then build a single-file offline HTML workbench.

---

## Core Invariants (MUST Follow)

1. **Output Language Follows the User**:
   - Write all explanations, `coach_plan.json` tutorial steps, `datasheetFindings`, issue summaries, and checklists in **the user's language** (e.g., Simplified Chinese for Chinese queries, Traditional Chinese / English / Japanese / Korean accordingly).
   - Match the editor's UI terminology to the user's language:
     - Chinese users (JLCEDA Pro): e.g., `放置 → 禁止区域`, `设计 → 检查 DRC`, `工具 → 交互布局`, `区域内排列器件 (Ctrl+Shift+X)`, `器件标准化`, `重建铺铜 (Shift+B)`.
     - English users (EasyEDA Pro): e.g., `Place → Keepout Region`, `Design → Check DRC`, `Tools → Cross-Probe / Interactive Layout`, `Arrange in Region (Ctrl+Shift+X)`, `Rebuild Copper Pour (Shift+B)`.
2. **Strict 3-Stage Gating (NEVER Skip or Mix Stages)**:
   - **Stage 0 (Schematic Audit + Online Datasheet Verification)**: Run first whenever a schematic is present, or standalone when the user asks to check their schematic / verify datasheets. If **CRITICAL** schematic or BOM errors exist (wrong pinout, 3.3V/5V logic mismatch, missing USB-C CC resistors, LCSC/MPN vs. value mismatch causing SMT wrong parts, net-label typo), **STOP and guide the user to fix the schematic before entering PCB placement**.
   - **Stage A (Interactive Step-by-Step Placement)**: Run ONLY when the schematic has no blocking critical errors AND no PCB exists yet or `pcb_raw.json` has `tracks.length === 0`. **NEVER** run `analyze_pcb.py` or dump premature routing/DRC errors on an unrouted board.
   - **Stage B (Interactive Routing & DRC Audit)**: Run ONLY when `pcb_raw.json` has routed traces (`tracks.length > 0`) and the user asks to check/review their routed board.
3. **Evidence-Backed Online Datasheet Verification (Zero Hallucination)**:
   - For every key part in `sch_audit.json -> datasheetLookupQueue`, **MUST** look up its official datasheet or LCSC specification online (e.g., via web search) and cross-check against the user's real `instances[].pins` pin-to-net map.
   - Always cite the datasheet source and exact numeric ratings (`VIH`, `VRWM`, `Vdrop`, `Rds(on) @ Vgs`, divider formulas). If a part lacks MPN/LCSC and cannot be verified, explicitly mark `status: "UNVERIFIED"`—never guess pinouts.
4. **Explain "Why" Before "How" Using Real Measurements**:
   - Structure every layout step and audit finding as: **Where / What → Physics, Datasheet, or DFM Rationale → Editor Steps & Shortcuts → Beginner Pitfalls**.
   - Report distances in both `mm` and `mil`, trace widths in `mil` and `mm`, and quantitative before/after deltas (total track length, Top/Bottom split, signal vias, GND stitching vias, DRC count).
5. **Session Safety**:
   - Reuse existing `origin: "user"` sessions read-only; **NEVER** close a user-owned editor window.
   - Any temporary session opened via `open --path ...` (defaults to `--headless true`) **MUST** be destroyed when done via `session close --session <id> --destroy`.

---

## Preflight: CLI & Environment Check

Follow [references/lceda-cli-extraction.md](./references/lceda-cli-extraction.md):

1. Check client availability via `PATH` (`lceda-pro` for mainland China edition, `easyeda-pro` for international edition; requires `v4.1.70+`):
   - Windows PowerShell: `lceda-pro doctor | Out-String`
   - macOS / Linux / Git Bash: `lceda-pro doctor`
   - If the optional `easyeda-cli` skill is installed, its detection flow may also be used. Never hardcode personal directories or bypass execution policies.
2. Check active sessions: `lceda-pro session list | Out-String`.
   - Use an existing `origin: "user"` session if the target project is already open; otherwise open a `.eprj3` / `.eprj2` / `.epro` file with forward slashes: `lceda-pro open --path "C:/path/to/Project.eprj3"`.
3. Verify `Python 3.10+`. Stage 0/A/B analyzers and HTML generation use the **Python standard library only** (zero external dependencies; `matplotlib`, `numpy`, `Pillow` are only needed for optional static PNG rendering).

---

## Stage Detection Pipeline (Run First on Any Project)

1. **Extract deep schematic data (`extract_sch.js` v2.0)**:
   ```powershell
   lceda-pro invoke --session <sessionId> --code-file "<skill-dir>/scripts/extract_sch.js" | Out-String | Set-Content -Encoding utf8 sch_raw.json
   ```
   - Indexes all boards in `allSchematics` and auto-prefers the active tab or `Main` / `主控` schematic (override with `--args '{\"schematicName\":\"...\"}'` or `--args '{\"allSchematics\":true}'`).
   - Resolves JLCEDA placeholders (`={Manufacturer Part}`, `={Value}`, `阻值`, `容值`) into `canonicalPart`, `value`, `manufacturerId`, `supplierId` (LCSC `Cxxxxxx`), plus pin `pinType`, `noConnected`, `annotations`, `powerRails`, and live Schematic ERC (`eda.sch_Drc.check`).
2. **Run Stage 0 static audit & datasheet queue builder**:
   ```powershell
   py "<skill-dir>/scripts/analyze_sch.py" --input sch_raw.json --output sch_audit.json
   ```
3. **If the project has a PCB and the user asks about layout or routing, extract PCB data (`extract_pcb.js` v1.1)**:
   ```powershell
   lceda-pro invoke --session <sessionId> --code-file "<skill-dir>/scripts/extract_pcb.js" | Out-String | Set-Content -Encoding utf8 pcb_raw.json
   ```
4. **Branch strictly**:
   - User only asked for schematic/datasheet check, OR Stage 0 found blocking **CRITICAL** schematic/BOM errors → **Deliver Stage 0 first and pause before PCB layout**.
   - Schematic passed AND (no PCB or `pcb_raw.json -> tracks.length === 0`) → **Run Stage A ONLY** (pass `--sch-audit sch_audit.json` so the Stage 0 drawer is embedded in the layout HTML).
   - `pcb_raw.json -> tracks.length > 0` AND user requested routing review → **Run Stage B ONLY**.

---

## Stage 0: Deep Schematic Audit & Online Datasheet Verification

Read [references/schematic-review-and-datasheet.md](./references/schematic-review-and-datasheet.md):

1. **Review `sch_audit.json` deterministic checks**: live ERC translation, BOM/MPN/LCSC vs. schematic value mismatches (prevents JLCPCB SMT mounting wrong parts), single-pin net-label typo detection, floating critical pins without NC (`×`), USB Type-C independent `5.1kΩ` CC1/CC2 pull-downs, I2C pull-ups, LED current-limiting resistors, MOSFET gate pull-downs, and IC rail decoupling presence.
2. **Look up official datasheets online for every key IC in `datasheetLookupQueue`**:
   - Search online using each item's `searchQueries` (`part` + LCSC `Cxxxxxx` + `datasheet`).
   - Cross-check the user's real `instances[].pins` net connections across **8 verification dimensions**:
     1. **Pinout & Package Mapping** (e.g., `AMS1117` 1=GND/2=OUT/3=IN vs. `LM317`; `SOT-23` MOSFET G/S/D vs. BJT B/E/C).
     2. **Supply Voltage, Abs Max & Dropout** (`Vin >= Vout + Vdrop`; cap voltage rating `>= 1.5x` rail).
     3. **Logic Thresholds (`VIH` / `VIL`) & 5V Tolerance** (e.g., 3.3V MCU driving 5V `WS2812B` needs TTL-threshold `74AHCT1G125` `VIH=2.0V`, NOT CMOS `74HC1G125` `VIH=3.5V`; ESP32 GPIOs are not 5V-tolerant).
     4. **Enable, Reset & Strapping/Boot Pins** (`ESP32-C3/S3` strapping pins, `EN/CHIP_PU` RC delay `10kΩ + 0.1~1μF`, active-low `OE#`).
     5. **External Circuit Formulas** (feedback divider `Vout = Vref*(1 + R1/R2)`, `HX711` `AVDD = 1.25*(R1+R2)/R2 < VSUP - 0.1V`, crystal `CL` caps, `VBG` bypass cap).
     6. **MOSFET Gate Drive & Load Rating** (`Vgs(th)` and `Rds(on)` at actual MCU GPIO voltage `3.3V`, inductive load flyback diode polarity).
     7. **ADC Input Linear Range & Sensor Biasing** (e.g., `ESP32-C3` ADC linear range `~0-2.5V`).
     8. **Protection Ratings & Polarity** (TVS `VRWM >= Vrail_max`, unidirectional TVS/Schottky orientation, PTC `Ihold`).
3. **Write findings back to `sch_audit.json`**: populate `datasheetFindings` (`designator`, `part`, `lcsc`, `status: "PASS"|"WARN"|"FAIL"|"UNVERIFIED"`, `source`, `summary`, `checks`) and append any newly discovered datasheet errors into `issues`.
4. **Build standalone Stage 0 workbench HTML** (when delivering schematic review alone):
   ```powershell
   py "<skill-dir>/scripts/build_interactive_coach.py" --mode schematic --sch sch_raw.json --sch-audit sch_audit.json --output schematic_review.html
   ```

---

## Stage A: Interactive Step-by-Step Placement Coaching (Unrouted Only)

1. Read [references/placement-methodology.md](./references/placement-methodology.md) (7-step order + real-board craft: 4-quadrant mixed-signal zoning `Analog Left / MCU Center / Power Right / Supply Entry Bottom`, 100% single-side Top SMD, `0°/90°/180°/270°` orthogonal alignment, tidy parallel passive banks, clear functional silkscreen labels, and specialty topologies like LED rings & serpentine heaters).
2. Author `coach_plan.json` in **the user's language** with target `(x, y, rotation)` poses and 7 teaching steps:
   ```json
   {
     "projectTitle": "Project Name (in user's language)",
     "subtitle": "Pin-aligned 7-step interactive placement coach",
     "boardOutline": [[1080, 2420], [3020, 2420], [3120, 2320], [3120, 1440], [2760, 1000], [1340, 1000], [980, 1440], [980, 2320]],
     "mountingHoles": [{ "name": "MH1", "x": 1120, "y": 2280, "holeDiameter": 126, "outerDiameter": 165 }],
     "antennaKeepouts": [{ "name": "ANTENNA KEEPOUT", "bbox": [1800, 2130, 2300, 2420] }],
     "placements": { "U1": { "x": 2050, "y": 1930, "rotation": 0 }, "C3": { "x": 1730, "y": 2024, "rotation": 180 } },
     "steps": [
       {
         "step": 1,
         "badge": "①",
         "title": "Board Outline & Mounting Holes",
         "zone": { "bbox": [980, 1000, 3120, 2420], "color": "#38bdf8", "label": "Outline & M3 Holes" },
         "components": [],
         "where": "...",
         "why": "...",
         "how": ["Step 1...", "Step 2..."],
         "pitfalls": "...",
         "checklist": ["Check 1", "Check 2"]
       }
     ]
   }
   ```
3. **Generate the interactive Stage A HTML** (use `--pcb` when a PCB exists for 100% real pads; otherwise `--sch` auto-synthesizes pads; attach `--sch-audit` to expose the Stage 0 datasheet review drawer):
   ```powershell
   # With existing unrouted PCB (preferred):
   py "<skill-dir>/scripts/build_interactive_coach.py" --mode placement --pcb pcb_raw.json --coach coach_plan.json --sch-audit sch_audit.json --output pcb_layout_coach.html

   # Schematic-only (auto-synthesizes footprint pads):
   py "<skill-dir>/scripts/build_interactive_coach.py" --mode placement --sch sch_raw.json --coach coach_plan.json --sch-audit sch_audit.json --output pcb_layout_coach.html
   ```
4. **Guide the user**: Deliver the schematic/datasheet summary and `pcb_layout_coach.html`, and explicitly tell them that routing/DRC checks are intentionally paused until they finish placing components and routing traces.

---

## Stage B: Interactive Routing Audit & Optimization (Routed Only)

Run ONLY when `pcb_raw.json` has `tracks.length > 0` and the user requests a PCB check:

1. Read [references/routing-and-review-checklist.md](./references/routing-and-review-checklist.md) (10-point rules + real-board routing craft: 80/20 Top/Bottom layer split preserving Bottom GND plane, metric-friendly tiered widths, fine-pitch neckdown fanout, dual-size signal/power vias, power copper pours, JLCPCB free-prototyping rules).
2. **Run deterministic PCB auditor**:
   ```powershell
   py "<skill-dir>/scripts/analyze_pcb.py" --input pcb_raw.json --output audit_report.json
   ```
   Covers true 90°/acute corners (filtering pad/via lands & clean 45° T-branches), metric-aware power widths (accounting for fine-pitch fanouts & power pours), decoupling distance (distinguishing input/connector bulk caps), RF module & chip-antenna keepouts, MST detour ratios, via DFM/transitions, single- vs. dual-layer adaptive GND stitching vias, bottom-side SMD craft reminders, stubs, board-edge clearance, and live `pcb_Drc.checkDetailed()`.
3. **Generate the interactive Stage B HTML** (with optional Before/After toggle via `--optimized`):
   ```powershell
   py "<skill-dir>/scripts/build_interactive_coach.py" --mode audit --pcb pcb_raw.json --audit audit_report.json --output pcb_routing_audit.html

   # Optional Before/After comparison:
   py "<skill-dir>/scripts/build_interactive_coach.py" --mode audit --pcb pcb_raw.json --audit audit_v1.json --optimized pcb_v2.json --optimized-audit audit_v2.json --output pcb_routing_audit.html
   ```
4. *(Optional)* Export static dark-mode PNG engineering diagrams via [scripts/render_pcb_diagrams.py](./scripts/render_pcb_diagrams.py) (`--mode placement | audit | routing`).

---

## Bundled Files Index

- **Interactive HTML template**: [templates/pcb_coach_interactive.html](./templates/pcb_coach_interactive.html)
- **HTML generator (`--mode auto|schematic|placement|audit`)**: [scripts/build_interactive_coach.py](./scripts/build_interactive_coach.py)
- **Schematic extractor (v2.0 multi-board, placeholder resolver, live ERC)**: [scripts/extract_sch.js](./scripts/extract_sch.js)
- **Schematic auditor & datasheet queue builder**: [scripts/analyze_sch.py](./scripts/analyze_sch.py)
- **PCB & DRC extractor (v1.1 multi-board)**: [scripts/extract_pcb.js](./scripts/extract_pcb.js)
- **PCB routing & DFM auditor**: [scripts/analyze_pcb.py](./scripts/analyze_pcb.py)
- **Optional static dark-mode PNG renderer**: [scripts/render_pcb_diagrams.py](./scripts/render_pcb_diagrams.py)
- **References** *(progressive load)*:
  - [references/schematic-review-and-datasheet.md](./references/schematic-review-and-datasheet.md) — Stage 0 schematic & 8-dimension online datasheet verification guide
  - [references/placement-methodology.md](./references/placement-methodology.md) — Stage A 7-step placement & real-board layout/silkscreen craft
  - [references/routing-and-review-checklist.md](./references/routing-and-review-checklist.md) — Stage B 10-point routing rules, 80/20 craft & JLCPCB DFM limits
  - [references/lceda-cli-extraction.md](./references/lceda-cli-extraction.md) — CLI extraction, mil/mm coordinate rules & PowerShell conventions
