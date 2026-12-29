---
name: pcb-beginner-coach
description: >-
  Interactive schematic & PCB design coach for beginners using JLCEDA Pro /
  EasyEDA Pro CLI (嘉立创EDA专业版). Strictly gates by 3 design stages: (Stage 0)
  deeply parses multi-board schematics (resolving MPN/LCSC C-numbers, pin
  types, NC flags, annotations, and live ERC), audits BOM/LCSC value mismatches,
  Type-C CC resistors, net-label typos, and floating pins, then looks up official
  datasheets online to verify every key IC's pinout, voltage ratings, VIH/VIL
  logic compatibility, strapping/boot pins, and peripheral formulas; (Stage A)
  when PCB is unrouted, teaches ONLY 7-step pin-aligned placement & layout craft
  via an interactive HTML coaching app; (Stage B) once routed, audits the PCB
  against beginner routing/DFM rules (90°/acute corners, power width & pours,
  decoupling caps, antenna keepout, detours, via DFM/stitching, stubs, edge
  clearance, and live DRC) with an interactive dark-mode before/after workbench.
  Trigger on: "检查原理图", "原理图有没有错", "查数据手册", "核对芯片手册",
  "画完原理图怎么画PCB", "PCB布局教学", "元件怎么摆放", "教我画PCB",
  "PCB新手", "帮我检查PCB", "走线检查", "DRC优化", "滤波电容距离",
  "天线禁止铺铜", "电源加宽", "PCB review", "schematic review", "PCB layout coach".
---

# PCB 新手原理图与画板教学助手（PCB Beginner Coach）

本 Skill 面向硬件新手，提供从 **原理图深度识别 + 联网查数据手册检错**，到 **分步交互式 PCB 布局排版教学**，再到 **走线体检与 DRC 优化** 的全流程老工程师私教指导。Skill 内置暗色高对比度 **交互式 HTML 工作台模板**（[templates/pcb_coach_interactive.html](./templates/pcb_coach_interactive.html)）与构建引擎（[scripts/build_interactive_coach.py](./scripts/build_interactive_coach.py)）：**界面、画布与动画已固化在模板中，AI 只需根据真实工程数据生成核验结论与布局教程 JSON**，即可一键生成单文件离线交互式 HTML。

---

## 核心铁律（三阶段严格门禁 + 查证原则）

1. **三阶段严格隔离（严禁跨阶段误导！）**：
   - **阶段 0（原理图深度识别 + 联网查数据手册体检）**：只要拿到原理图，**第一步必须先查原理图与 BOM 有没有硬伤**（也可在用户单独要求“检查原理图/核对数据手册”时独立运行）！若发现致命原理图错误（芯片电平不兼容、电源/极性接反、Type-C 缺 CC 电阻、BOM/LCSC 编号与标称阻容值不符导致 SMT 贴错料、网络标签拼写错误），**必须先让用户修正原理图**，避免把错误带进 PCB。
   - **阶段 A（交互式分步布局与排版教学）**：原理图核验通过（或无阻塞性硬伤），且尚未开始布线（仅有原理图，或 `pcb_raw.json` 中 `tracks.length === 0`）→ **只执行阶段 A**！**绝对不要**运行 `analyze_pcb.py` 查线，不要用一堆未布线的 DRC/走线报错吓唬新手。
   - **阶段 B（交互式走线体检与优化）**：仅当 `pcb_raw.json` 中已有走线（`tracks.length > 0`）且用户请求检查/Review 时，才执行阶段 B。
2. **联网查数据手册用证据说话（绝不瞎猜芯片引脚！）**：
   - 对 `analyze_sch.py` 输出的 `datasheetLookupQueue` 中的每一颗关键芯片（MCU/无线模组、LDO/DC-DC、电平转换、ADC/传感器、MOSFET/三极管、TVS/保护二极管），必须使用联网搜索查阅官方 Datasheet / 立创商城规格书，**逐项核对真实引脚号→网络映射、耐压范围、VIH/VIL 逻辑电平、Strapping/Boot 启动脚与外围分压公式**，并标注手册来源与具体参数值。
3. **先讲“为什么”，再讲“怎么摆/怎么改”**：每一步和每一条问题都讲透 **“位置/问题在哪 → 底层物理与数据手册/工艺原因 → 嘉立创EDA实操步骤与快捷键 → 新手避坑”**。
4. **用实测数据说话**：距离精确到 `mm / mil`；线宽精确到 `mil / mm`；优化前后给出总走线长度、顶底层占比、信号过孔数、GND 地孔数与 DRC 变化。
5. **绝不关闭用户会话**：`origin: "user"` 的嘉立创窗口只读提取；由 CLI `open` 创建的临时会话任务结束必须 `session close --session <id> --destroy`。

---

## 工作前准备：检测嘉立创 CLI 与连接状态

按 [references/lceda-cli-extraction.md](./references/lceda-cli-extraction.md) 检测客户端：

1. 直接通过系统 `PATH` 检查客户端与桥接状态（海外版替换为 `easyeda-pro`）：
   - Windows PowerShell：`lceda-pro doctor | Out-String`
   - macOS / Linux / Git Bash：`lceda-pro doctor`
   - 若用户额外安装了 `easyeda-cli` Skill，也可遵循其检测流程；不要硬编码本机目录或绕过脚本执行策略。
2. 检查 `lceda-pro session list`：
   - 已有 `origin: "user"` 会话直接只读复用（切勿关闭）；
   - 需要打开磁盘工程（`.eprj3` / `.eprj2` / `.epro`）时用 `lceda-pro open --path "<forward-slash-path>"`（默认 `--headless true` 无弹窗），结束后执行 `lceda-pro session close --session <id> --destroy`。
3. 确认 `Python 3.10+`（原理图审计、PCB 审计与交互式 HTML 生成器均为**零第三方依赖纯标准库**；仅可选导出静态 PNG 时才需 `matplotlib`、`numpy`、`Pillow`）。

---

## 阶段判断逻辑（拿到工程后先执行）

1. **提取深度原理图数据（v2.0）**：
   ```powershell
   lceda-pro invoke --session <sessionId> --code-file "<skill-dir>/scripts/extract_sch.js" | Out-String | Set-Content -Encoding utf8 sch_raw.json
   ```
   - 多板工程自动导出 `allSchematics` 清单并优先提取当前打开图页或 `Main`/主控原理图（可用 `--args '{\"schematicName\":\"...\"}'` 或 `--args '{\"allSchematics\":true}'` 指定）。
   - 自动解析 `={Manufacturer Part}` / `={Value}` 占位符，提取 `canonicalPart`、`manufacturerId`、立创 `supplierId (Cxxxxxx)`、引脚 `pinType`/`noConnected`、文字批注与实时原理图 ERC（`eda.sch_Drc.check`）。
2. **运行阶段 0 原理图预检与数据手册核验队列**：
   ```powershell
   py "<skill-dir>/scripts/analyze_sch.py" --input sch_raw.json --output sch_audit.json
   ```
3. **如工程存在 PCB 文档且用户涉及布局/查线，再提取 PCB 数据**：
   ```powershell
   lceda-pro invoke --session <sessionId> --code-file "<skill-dir>/scripts/extract_pcb.js" | Out-String | Set-Content -Encoding utf8 pcb_raw.json
   ```
4. **分支路由**：
   - 用户仅问原理图检错 / 核对数据手册，或阶段 0 检出严重原理图错误 → **先完成并交付阶段 0（原理图与数据手册体检）**。
   - 原理图通过，且无 PCB 或 `pcb_raw.json` 中 `tracks.length === 0` → **仅执行阶段 A（交互式分步布局教学，可附带 `--sch-audit sch_audit.json` 在侧栏展示核验结果）**。
   - `pcb_raw.json` 中 `tracks.length > 0` 且用户要求检查画完的板子 → **执行阶段 B（交互式走线体检与优化）**。

---

## 阶段 0：原理图深度识别与联网数据手册检错

阅读 [references/schematic-review-and-datasheet.md](./references/schematic-review-and-datasheet.md)，严格执行：

1. **审查 `sch_audit.json` 静态预检结果**（官方 ERC、BOM/MPN/LCSC 编号与阻容值冲突、网络标签拼写错误、关键引脚无 NC 悬空、Type-C 双独立 5.1kΩ CC 下拉、I2C 上拉、LED 限流电阻、MOSFET 栅极下拉、IC 去耦电容）。
2. **逐一联网查阅 `datasheetLookupQueue` 中的关键芯片官方数据手册**：
   - 使用联网搜索工具（如 `search_web`）按队列提供的 `searchQueries`（芯片型号 `part` + 立创编号 `lcsc` + `datasheet`）查询官方规格书；
   - 对照用户的 `instances[].pins` 引脚→网络映射表，逐项核查 **8 大维度**：
     1. 封装引脚编号与顺序（如 `AMS1117` 1=GND/2=OUT/3=IN vs `LM317`、`SOT-23` MOSFET G/S/D vs BJT B/E/C）；
     2. 供电电压、最大耐压与 LDO 压差（Dropout）；
     3. 逻辑电平兼容性 `VIH / VIL` 与 5V 耐压（如 3.3V 驱 5V `WS2812B` 须用 TTL 阈值 `74AHCT1G125` 而非 `74HC`）；
     4. 使能/复位/启动脚（`ESP32-C3/S3` Strapping 脚、`EN` RC 延时、`OE#` 有效电平）；
     5. 外围公式与推荐参数（反馈分压公式、如 `HX711` `AVDD = 1.25×(1+R1/R2) < VSUP-0.1V`、晶振负载电容）；
     6. MOSFET `Vgs(th)` 与在 3.3V 下的 `Rds(on)`、续流二极管极性；
     7. ADC 有效线性输入范围（如 `ESP32-C3` ~2.5V 上限）与传感器偏置；
     8. TVS `VRWM` / 保险丝 `Ihold` 选型与极性。
3. **把联网核验结果写回 `sch_audit.json`**（填充 `datasheetFindings` 数组，若有错误同步追加至 `issues`），按需生成独立原理图体检 HTML 或挂入阶段 A 布局工作台：
   ```powershell
   # 仅交付阶段 0 原理图与数据手册体检工作台：
   py "<skill-dir>/scripts/build_interactive_coach.py" --mode schematic --sch sch_raw.json --sch-audit sch_audit.json --output schematic_review.html
   ```

---

## 阶段 A：交互式分步布局与排版教学（未布线时执行）

### 第 1 步：结合原理图、真实工程范式与教材制定 `coach_plan.json`

阅读 [references/placement-methodology.md](./references/placement-methodology.md)（含 **7 步黄金顺序** + **成熟工程“左模拟·中主控·右功率·下供电”四象限分区、单面正交排版、阻容成排对齐与丝印功能标注规范**），规划每个器件目标位置 `(x, y, rotation)` 并输出 `coach_plan.json`：

```json
{
  "projectTitle": "工程名称（如 ESP32-C3 智能温湿度节点）",
  "subtitle": "从原理图到引脚对齐布局 · 7步法交互私教",
  "boardOutline": [[1080, 2420], [3020, 2420], [3120, 2320], [3120, 1440], [2760, 1000], [1340, 1000], [980, 1440], [980, 2320]],
  "mountingHoles": [
    { "name": "MH1", "x": 1120, "y": 2280, "holeDiameter": 126, "outerDiameter": 165 }
  ],
  "antennaKeepouts": [
    { "name": "ANTENNA KEEPOUT", "bbox": [1800, 2130, 2300, 2420] }
  ],
  "placements": {
    "U1": { "x": 2050, "y": 1930, "rotation": 0 },
    "C3": { "x": 1730, "y": 2024, "rotation": 180 }
  },
  "steps": [
    {
      "step": 1,
      "badge": "①",
      "title": "定板框与定位孔（结构硬约束）",
      "zone": { "bbox": [980, 1000, 3120, 2420], "color": "#38bdf8", "label": "板框与 M3 安装孔" },
      "components": [],
      "where": "把板框尺寸、四角倒角和 4 颗 M3 定位孔锁定在四周安全边缘...",
      "why": "外壳与螺丝孔是不可妥协的机械硬约束，M3 螺帽外圈需留至少 1.5mm 避让区...",
      "how": ["在嘉立创EDA切换到「板框层」，画矩形并添加 2~3mm 倒角...", "放置 4 个 3.2mm 非金属化安装孔并锁定..."],
      "pitfalls": "螺丝孔旁边绝不能紧贴放置 0603 陶瓷电容，拧螺丝时极易压裂电容导致短路！",
      "checklist": ["板框已闭合且尺寸符合外壳要求", "定位孔外圈已留出 ≥1.5mm 禁布区"]
    }
  ]
}
```

### 第 2 步：一键生成交互式布局教学 HTML（可融合阶段 0 原理图核验报告）

```powershell
# 有 PCB 文件时（优先，100% 真实封装焊盘 + 可选附带原理图核验抽屉）：
py "<skill-dir>/scripts/build_interactive_coach.py" --mode placement --pcb pcb_raw.json --coach coach_plan.json --sch-audit sch_audit.json --output pcb_layout_coach.html

# 仅原理图时（自动按封装合成焊盘）：
py "<skill-dir>/scripts/build_interactive_coach.py" --mode placement --sch sch_raw.json --coach coach_plan.json --sch-audit sch_audit.json --output pcb_layout_coach.html
```

### 第 3 步：回复引导

呈现原理图数据手册核验结论 + `pcb_layout_coach.html` 路径，**并明确提示**：“你目前还没有开始布线，所以只为你开启了「原理图核验 + 分步布局教学」。等你按 HTML 里的 7 步摆好元件并连完线后，再把工程交给我，我就会为你开启「走线体检与 DRC 优化」！”

---

## 阶段 B：交互式走线体检与优化（仅在用户布好线后执行）

当确认 `pcb_raw.json` 中已有走线（`tracks.length > 0`）且用户要求检查时：

### 第 1 步：运行升级版自动体检引擎

参考 [references/routing-and-review-checklist.md](./references/routing-and-review-checklist.md)（含 **80/20 双面板分层走线纪律、公制友好线宽体系、细脚扇出渐变、双规格过孔与局部电源铺铜范式**），运行：

```powershell
py "<skill-dir>/scripts/analyze_pcb.py" --input pcb_raw.json --output audit_report.json
```

审计覆盖：真实 90°/锐角拐角（已智能排除焊盘/过孔内转角与 45° T 型分支误报）、公制兼容电源线宽（识别局部电源铺铜与细脚短扇出）、去耦电容距 IC 电源脚距离（智能区分电源入口/接口滤波电容）、无线模组及贴片陶瓷天线净空区、长线绕行比、过孔 DFM/换层次数与单双面板自适应 GND 缝合地孔、底层贴片工艺提示、悬空线头、板边间距及实时 `pcb_Drc.checkDetailed()` 翻译。

### 第 2 步：生成交互式走线体检 HTML（支持优化前后一键对比）

```powershell
# 仅体检当前板子：
py "<skill-dir>/scripts/build_interactive_coach.py" --mode audit --pcb pcb_raw.json --audit audit_report.json --output pcb_routing_audit.html

# 若同时提供优化后的 PCB（前后量化对比）：
py "<skill-dir>/scripts/build_interactive_coach.py" --mode audit --pcb pcb_raw.json --audit audit_v1.json --optimized pcb_v2.json --optimized-audit audit_v2.json --output pcb_routing_audit.html
```

### （可选）导出静态高清 PNG 工程图

按需调用 [scripts/render_pcb_diagrams.py](./scripts/render_pcb_diagrams.py) 导出暗色高清 PNG（`--mode placement | audit | routing`）。

---

## 附属文件索引

- **交互式 HTML 外观与前端模板**：[templates/pcb_coach_interactive.html](./templates/pcb_coach_interactive.html)
- **交互式 HTML 生成器（支持 `--mode auto|schematic|placement|audit`）**：[scripts/build_interactive_coach.py](./scripts/build_interactive_coach.py)
- **原理图提取脚本（v2.0 多板识别+占位符解析+实时 ERC）**：[scripts/extract_sch.js](./scripts/extract_sch.js)
- **原理图静态预检与数据手册队列引擎**：[scripts/analyze_sch.py](./scripts/analyze_sch.py)
- **原理图识别与联网数据手册核验指南**：[references/schematic-review-and-datasheet.md](./references/schematic-review-and-datasheet.md)
- **PCB 与 DRC 提取脚本（v1.1 多板识别）**：[scripts/extract_pcb.js](./scripts/extract_pcb.js)
- **PCB 自动审计分析脚本**：[scripts/analyze_pcb.py](./scripts/analyze_pcb.py)
- **布局与排版方法论百科（含真实工程范式）**：[references/placement-methodology.md](./references/placement-methodology.md)
- **走线检查、布线范式、DRC 与工艺标准百科**：[references/routing-and-review-checklist.md](./references/routing-and-review-checklist.md)
- **嘉立创 CLI 提取与坐标规范**：[references/lceda-cli-extraction.md](./references/lceda-cli-extraction.md)
- **静态暗色高清工程图渲染器**：[scripts/render_pcb_diagrams.py](./scripts/render_pcb_diagrams.py)
