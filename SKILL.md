---
name: pcb-beginner-coach
description: >-
  Interactive PCB design coach for beginners using JLCEDA Pro / EasyEDA Pro CLI
  (嘉立创EDA专业版). Reads the user's schematic or PCB via CLI, strictly gates by
  design stage: when the user hasn't started layout/routing yet, teaches ONLY
  step-by-step PCB placement (7-step order, functional zoning, pin-aligned
  ratsnest, why each part goes where) via a self-contained interactive HTML
  coaching app; once the user finishes routing traces, audits the PCB for 10
  beginner mistakes (90°/acute corners, long detours, far decoupling caps,
  antenna keepout violations, thin power traces, excessive vias, missing GND
  stitching, stubs, edge clearance, and live DRC) and builds an interactive
  dark-mode audit & before/after comparison HTML workbench.
  Trigger on: "画完原理图怎么画PCB", "PCB布局教学", "元件怎么摆放",
  "教我画PCB", "PCB新手", "帮我检查PCB", "走线检查", "DRC优化",
  "滤波电容距离", "天线禁止铺铜", "电源加宽", "PCB review", "PCB layout coach".
---

# PCB 新手画板教学助手（PCB Beginner Coach）

本 Skill 面向刚画完原理图、准备进入 PCB 布局，或刚画完走线需要“老工程师手把手体检和讲解”的新手用户。Skill 内置了完整的暗色高对比度 **交互式 HTML 教学模板**（[templates/pcb_coach_interactive.html](./templates/pcb_coach_interactive.html)）与构建引擎（[scripts/build_interactive_coach.py](./scripts/build_interactive_coach.py)）：**HTML 界面外观、画布交互与动画逻辑已固化在 Skill 模板中，AI 只需根据提取的真实工程数据生成教程文本与器件坐标 JSON（`coach_plan.json`）**，即可一键生成单文件离线交互式 HTML 教程。

---

## 核心铁律（阶段严格隔离 + 教学原则）

1. **阶段严格隔离（严禁未布线先查线！）**：
   - 先判断用户工程所处阶段：
     - **未开始布局 / 未布线**（仅有原理图，或提取到的 PCB 中 `tracks` 数量为 `0`）：**只执行阶段 A（交互式分步布局教学）**！**绝对不要**运行 `analyze_pcb.py` 查线，不要用一堆 DRC / 走线报错吓唬还没开始摆元件的新手。
     - **已布好走线**（`tracks.length > 0` 且用户请求检查/Review）：才进入 **阶段 B（交互式走线体检与优化）**。
2. **先讲“为什么”，再讲“怎么摆/怎么改”**：每一步布局和每一条问题，都必须讲透 **“摆在哪里/问题在哪 → 底层物理与工艺原因 → 嘉立创EDA实操步骤与快捷键 → 新手避坑”**。
3. **用实测数据说话**：距离精确到 `mm / mil`（如 `10.2 mm / 400 mil`，建议 `≤ 3.0 mm`）；线宽精确到 `mil / mm`；优化前后给出总走线长度、信号过孔数、GND 地孔数与 DRC 变化。
4. **交付交互式 HTML 为核心，静态图按需补充**：
   - HTML 内置暗色 PCB 画布（紫色倒角板框、同心圆定位孔、橄榄色虚线天线净空区、按网络角色分色的焊盘与飞线、顶层红/底层蓝走线、发光绿环信号过孔），支持拖拽缩放、悬停看引脚网络与坐标、点击控件/问题卡自动聚焦定位。
5. **绝不关闭用户会话**：`origin: "user"` 的嘉立创窗口只读提取；由 CLI `open` 创建的临时会话任务结束必须 `session close --session <id> --destroy`。

---

## 工作前准备：检测嘉立创 CLI 与连接状态

每次进入本 Skill，先按 [references/lceda-cli-extraction.md](./references/lceda-cli-extraction.md) 检测客户端：

1. 探测已安装的桌面客户端版本（`lceda-pro` 或 `easyeda-pro`）及本地桥接状态：
   - 直接通过系统 `PATH` 检查：
     - Windows PowerShell：`lceda-pro doctor | Out-String`（海外版使用 `easyeda-pro doctor | Out-String`）
     - macOS / Linux / Git Bash：`lceda-pro doctor`（海外版使用 `easyeda-pro doctor`）
   - 若用户环境中额外安装了可选的 `easyeda-cli` Skill，也可遵循该 Skill 自身的检测流程来定位客户端可执行文件；若未安装该 Skill，则直接通过 `PATH` 或请用户提供客户端可执行路径，不要硬编码本机目录或绕过脚本执行策略。
2. 检查 `session list`：
   - 若用户已在编辑器中打开目标工程，直接使用该 `sessionId`（只读提取，切勿关闭用户会话）。
   - 若需要打开磁盘上的 `.eprj3` / `.eprj2` 工程，使用 `open --path "<forward-slash-path>"`，并在结束时 `session close --session <id> --destroy`。
3. 确认环境依赖：`Python 3.10+`（交互式 HTML 生成器仅依赖标准库；若需额外导出静态 PNG 才需要 `matplotlib`、`numpy`、`Pillow`）。

---

## 阶段判断逻辑（拿到工程后先做这步）

1. 先提取原理图数据：
   ```powershell
   lceda-pro invoke --session <sessionId> --code-file "<skill-dir>/scripts/extract_sch.js" | Out-String | Set-Content -Encoding utf8 sch_raw.json
   ```
2. 若工程中已有 PCB 文档，再提取 PCB 数据：
   ```powershell
   lceda-pro invoke --session <sessionId> --code-file "<skill-dir>/scripts/extract_pcb.js" | Out-String | Set-Content -Encoding utf8 pcb_raw.json
   ```
3. 判断分支：
   - **没有 PCB 文档，或 `pcb_raw.json` 中 `tracks.length === 0`** → **仅执行阶段 A（布局教学）**。
   - **`pcb_raw.json` 中 `tracks.length > 0` 且用户要求检查画完的板子** → **执行阶段 B（走线体检与优化）**。

---

## 阶段 A：交互式分步布局教学（未开始布局 / 未布线时仅执行此阶段）

### 第 1 步：结合原理图与教材制定 `coach_plan.json`

阅读 [references/placement-methodology.md](./references/placement-methodology.md)，根据 `sch_raw.json`（及可选的 `pcb_raw.json` 真实焊盘尺寸），按 **7 步标准布局顺序** 规划每个器件的目标位置 `(x, y, rotation)` 并编写教学 JSON `coach_plan.json`：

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

> **AI 只需产出 `coach_plan.json` 中的教程步骤与 `placements` 坐标**：
> - 如果用户已有初步 PCB（哪怕元件还堆在板框外），传 `--pcb pcb_raw.json`，脚本会自动读取**100% 真实封装焊盘**，按 `placements` 刚性旋转平移，并把未摆放状态放入左侧“待放置元件区”，实现“从待放置区一步步飞入板内”的动画效果！
> - 如果用户连“原理图转 PCB”都还没点（仅有 `sch_raw.json`），传 `--sch sch_raw.json`，脚本会自动根据封装名（`0603`/`0805`/`SOT-223`/`ESP32`/`TYPE-C` 等）合成精确焊盘并绑定网表飞线！

### 第 2 步：一键生成交互式布局教学 HTML

```powershell
# 有 PCB 文件时（优先）：
py "<skill-dir>/scripts/build_interactive_coach.py" --mode placement --pcb pcb_raw.json --coach coach_plan.json --output pcb_layout_coach.html

# 仅原理图时：
py "<skill-dir>/scripts/build_interactive_coach.py" --mode placement --sch sch_raw.json --coach coach_plan.json --output pcb_layout_coach.html
```

生成的 HTML 自动锁定在 **阶段 A（布局教学模式）**：
- 用户可点击「上一步 / 下一步」、时间轴角标 `①~⑦`、键盘 `← / →` 或「▶ 自动演示」，亲眼看着元件逐批飞入板框、飞线自动连上、高亮引脚对齐辅助线；
- 点击右侧任意器件标签可在板图聚焦闪烁；悬停任意焊盘实时显示网络与 `mil / mm` 坐标；右侧同步展示“摆在哪里 / 为什么摆这 / 嘉立创实操步骤 / 避坑提醒 / 自检勾选项”。

### 第 3 步：回复引导

将生成的 `pcb_layout_coach.html` 路径与摘要呈现给用户，**并明确提示**：“你目前还没有开始布线，所以只为你开启了「分步布局教学」。等你按 HTML 里的 7 步把器件摆好并连完线后，再把工程发给我，我就会为你开启「走线体检与 DRC 优化」！”

---

## 阶段 B：交互式走线体检与优化（仅在用户布好线后执行）

当确认 `pcb_raw.json` 中已有走线（`tracks.length > 0`）且用户要求检查时：

### 第 1 步：运行 10 大规则自动体检引擎

参考 [references/routing-and-review-checklist.md](./references/routing-and-review-checklist.md)，运行：

```powershell
py "<skill-dir>/scripts/analyze_pcb.py" --input pcb_raw.json --output audit_report.json
```

审计覆盖：90°/锐角拐角、电源线宽不足、去耦电容距 IC 电源脚距离、天线净空区禁铜与走线侵入、长线绕行比（相对 MST）、过孔 DFM 尺寸与换层次数、GND 缝合地孔数量、悬空线头（Stub）、板边间距及官方 `pcb_Drc.checkDetailed()` 违规翻译。

### 第 2 步：生成交互式走线体检 HTML（支持可选的优化前后对比切换）

```powershell
# 仅体检当前板子：
py "<skill-dir>/scripts/build_interactive_coach.py" --mode audit --pcb pcb_raw.json --audit audit_report.json --output pcb_routing_audit.html

# 若同时提供优化后的 PCB（或复检前后对比）：
py "<skill-dir>/scripts/build_interactive_coach.py" --mode audit --pcb pcb_raw.json --audit audit_v1.json --optimized pcb_v2.json --optimized-audit audit_v2.json --output pcb_routing_audit.html
```

生成的 HTML 自动进入 **阶段 B（走线体检与优化工作台）**：
- 右侧可按 `全部 / 严重 CRITICAL / 警告 WARNING / 建议 INFO` 过滤问题；
- 点击任意问题卡片，画布会自动平移放大并闪烁锁定病灶（直角圈、细电源品红光晕、远电容虚线测距、天线入侵红色斜线区、绕远黄色虚线），同时展开嘉立创EDA整改步骤；
- 若传入 `--optimized`，右上角自带「🔍 初版问题版 ↔ ✨ 优化验收版」一键切换对比与量化降幅统计。

### （可选）导出静态高清 PNG 工程图

若用户需要把图片贴进报告或文档，仍可按需调用 [scripts/render_pcb_diagrams.py](./scripts/render_pcb_diagrams.py) 导出暗色高清 PNG（`--mode placement | audit | routing`）。

---

## 附属文件索引

- **交互式 HTML 外观与前端模板**：[templates/pcb_coach_interactive.html](./templates/pcb_coach_interactive.html)
- **交互式 HTML 生成器（支持 `--mode auto|placement|audit`）**：[scripts/build_interactive_coach.py](./scripts/build_interactive_coach.py)
- **布局方法论百科**：[references/placement-methodology.md](./references/placement-methodology.md)
- **走线检查、DRC 与工艺标准百科**：[references/routing-and-review-checklist.md](./references/routing-and-review-checklist.md)
- **嘉立创 CLI 提取与坐标规范**：[references/lceda-cli-extraction.md](./references/lceda-cli-extraction.md)
- **原理图提取脚本**：[scripts/extract_sch.js](./scripts/extract_sch.js)
- **PCB 与 DRC 提取脚本**：[scripts/extract_pcb.js](./scripts/extract_pcb.js)
- **PCB 自动审计分析脚本**：[scripts/analyze_pcb.py](./scripts/analyze_pcb.py)
- **静态暗色高清工程图渲染器**：[scripts/render_pcb_diagrams.py](./scripts/render_pcb_diagrams.py)
