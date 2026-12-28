---
name: pcb-beginner-coach
description: >-
  Interactive PCB design coach for beginners using JLCEDA Pro / EasyEDA Pro CLI
  (嘉立创EDA专业版). Reads the user's schematic or PCB via CLI, teaches step-by-step
  PCB placement strategy (functional zoning, 7-step placement order, why each
  component goes where, pin-aligned ratsnest untangling), audits finished PCBs
  for common beginner mistakes (90°/acute corners, long/detoured tracks,
  far decoupling capacitors, antenna keepout / copper-pour violations, thin power
  traces, excessive vias, missing GND stitching, stubs, edge clearance, and live
  DRC errors), and renders dark-mode high-contrast engineering diagrams
  (Pin-Aligned Placement & Ratsnest, Diagnostic Audit Overlay, and Verified
  Layout & Routing with quantitative metrics).
  Trigger on: "画完原理图怎么画PCB", "PCB布局教学", "元件怎么摆放",
  "教我画PCB", "PCB新手", "帮我检查PCB", "走线检查", "DRC优化",
  "滤波电容距离", "天线禁止铺铜", "电源加宽", "PCB review", "PCB layout coach".
---

# PCB 新手画板教学助手（PCB Beginner Coach）

本 Skill 面向刚画完原理图、准备进入 PCB 布局布线，或刚画完初版 PCB 需要“老工程师手把手体检和讲解”的新手用户。通过 **嘉立创EDA专业版 / EasyEDA Pro CLI** 直接读取用户真实工程的原理图与 PCB 数据，结合自动化规则审计脚本和高对比度暗色工程示意图，提供**既有直观图纸、又有底层物理原因、还能照着快捷键一步步操作**的详尽教学。

---

## 核心教学原则（必须遵守）

1. **先讲“为什么”，再讲“怎么摆/怎么改”**：新手最怕只给结论不讲原理。每个布局建议和每条体检问题，都必须用 **“现象 → 底层原因（电流/干扰/工艺/装配） → 你板子上的具体位置（位号 + 网络 + 实测数据） → 嘉立创EDA实操步骤”** 四段式讲透。
2. **用数据说话，不用模糊感觉**：电容远不远要报出实测距离（如 `9.4 mm / 370 mil，建议 ≤ 3.0 mm`）；电源线细不细要报出实测线宽与建议线宽（如 `8 mil / 0.20 mm，5V 主干建议 ≥ 25~30 mil`）；优化前后要给出量化对比（总走线长度 mm、信号过孔数、DRC 违规数）。
3. **图文并茂，固定高对比度暗色工程风格**：
   - 阶段 A（原理图 → 布局教学）必须生成 **「引脚对齐布局与飞线预检图」**（暗色底板、紫色板框、同心圆定位孔、橄榄色虚线天线净空区、按电源/信号/地分色的焊盘与飞线、以及可选的功能分区与摆放顺序角标）。
   - 阶段 B（PCB 完工 → 走线体检与优化）必须先生成 **「PCB 问题诊断标注图」**（在真实走线图上用高亮标记圈出直角、细电源线、远电容、天线区入侵、绕远长线），优化后或提供示范方案时生成 **「VERIFIED 走线与指标对比图」**（顶层红/底层蓝、线宽成比例、发光绿环信号过孔、灰蓝地孔、标题附带 `Track=... | SigVias=... | DRC=...`）。
4. **绝不越权修改或破坏用户打开的窗口**：严格遵守 `easyeda-cli` 规范——不关闭 `origin: "user"` 的会话，先探测再执行，所有 CLI 返回先检查 `ok`。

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
   - 若需要打开磁盘上的 `.eprj3` / `.eprj2` 工程，使用 `open --path "<forward-slash-path>"`，并在任务结束后务必 `session close --session <id> --destroy` 关闭由 CLI 创建的临时会话。
3. 本 Skill 的脚本目录为 `<skill-dir>/scripts/`，Python 绘图与分析依赖 `matplotlib`、`numpy`、`Pillow`（Windows 优先使用 `py` 或可用的 `python`）。

---

## 阶段 A：原理图 → PCB 布局教学（新手不知如何下手时）

当用户问“我原理图画完了，接下来第一步干嘛？”“这些元器件怎么摆？”“帮我规划一下布局”时，执行以下流程：

### 第 1 步：读取原理图数据（并读取现有 PCB 封装信息，如有）

使用 CLI 将原理图中的器件、引脚、网络、封装与功能角色提取为 JSON：

```powershell
lceda-pro invoke --session <sessionId> --code-file "<skill-dir>/scripts/extract_sch.js" | Out-String > sch_raw.json
```

> 若用户已经执行过“原理图转 PCB”或已有初步 PCB（哪怕器件还堆在板框外），同时运行 `extract_pcb.js` 获取每个封装的真实焊盘尺寸与相对位置，这样生成的建议布局图焊盘尺寸 100% 真实！

### 第 2 步：功能模块化分组与 7 步摆放顺序推演

在给出布局建议前，先阅读 [references/placement-methodology.md](./references/placement-methodology.md)，将用户的原理图器件划分为清晰的功能区，并严格按 **「7 步标准布局顺序」** 组织教学：

1. **① 定板框、定位孔与机械禁区**（结构约束优先：外壳尺寸、倒角、M2/M3 定位孔螺帽避让区）。
2. **② 定对外接口与人机交互件**（USB/Type-C、电源端子、排针、按键、LED、显示屏必须靠板边且符合插拔方向）。
3. **③ 定核心主控与射频净空区**（MCU/ESP32/无线模块放中心或靠板边伸出天线，**同步划定 `ANTENNA KEEPOUT` 禁止铺铜/禁走线区**，并旋转芯片使高频/大批量引脚面朝对应外设，做到“引脚天然对齐”）。
4. **④ 紧贴主控放置“生命线”器件**（去耦/滤波电容 `100nF/1uF/10uF` 紧贴 VDD/VCC 引脚 ≤ 3mm；晶振与负载电容紧贴 XTAL 引脚；复位与 BOOT 电阻紧靠对应引脚）。
5. **⑤ 布置电源输入与转换链路**（按“USB/电源口 → 保险丝 F → 防反接/ESD 二极管 D → 输入大电容 → DC-DC/LDO → 输出滤波电容”一字排开，电流单向流动不回头）。
6. **⑥ 布置外设、采样与功率驱动模块**（如 ADC/HX711 模拟小信号区远离大电流/开关电源；MOSFET/继电器/加热驱动靠近大功率输出端子；I2C 上拉电阻靠近总线路径）。
7. **⑦ 飞线（Ratsnest）旋转微调与密度检查**（旋转电阻电容角度消除飞线交叉，留出合理走线通道与焊接间隙）。

### 第 3 步：生成暗色建议布局与飞线预检图

将规划好的建议布局（板框、定位孔、天线净空、按功能分区和引脚对齐排布的器件与焊盘、以及网络飞线）写入 `suggested_placement.json`（数据结构见 [scripts/render_pcb_diagrams.py](./scripts/render_pcb_diagrams.py) 顶部 Schema 注释），然后渲染高对比度暗色教学图：

```powershell
py "<skill-dir>/scripts/render_pcb_diagrams.py" --input suggested_placement.json --mode placement --show-zones --output placement_guide.png
```

如果需要纯净工程对比版（不含顺序角标，与经典 `New Pin-Aligned Placement & Ratsnest Check` 一致），可同时输出不带 `--show-zones` 的版本。

### 第 4 步：输出手把手布局教程

教学内容必须包含：
- **板级全局鸟瞰图**（嵌入/链接生成的 `placement_guide.png`）
- **一张“分步摆放总览表”**：步骤编号 | 模块名称 | 包含位号 | 推荐区域 | 核心理由
- **逐步骤深度讲解（① ~ ⑦）**：每一步讲清“先摆谁、旋转多少度、朝向哪边、为什么这样摆、如果不这样摆会出什么后果”
- **嘉立创EDA专业版实操锦囊**：如何一键原理图转 PCB、如何画带倒角板框、如何用快捷键 `R` 旋转、`Space` 翻转、开启“高亮同网络”、利用交互式布局（原理图框选 → PCB 自动选中该模块器件）。

---

## 阶段 B：PCB 完工检查与优化教学（用户画完板子来体检时）

当用户说“我画好了帮我检查一下”“看看有没有走长线、直角、电容远、电源细、天线区铺铜、DRC 报错”时，执行以下流程：

### 第 1 步：通过 CLI 提取完整 PCB 几何、网络与实时 DRC 数据

```powershell
lceda-pro invoke --session <sessionId> --code-file "<skill-dir>/scripts/extract_pcb.js" | Out-String > pcb_raw.json
```

该脚本会一次性提取：
- 板框多边形（`BOARD_OUTLINE` 层折线/直线/圆弧）
- 所有器件（位号、名称、封装、层、中心坐标、旋转角、边界框）及其全部焊盘（绝对坐标、尺寸、形状、网络）
- 独立焊盘/定位孔（NPTH / PTH）
- 所有导线（起止坐标、图层 TOP/BOTTOM/INNER、线宽 mil、所属网络）
- 所有过孔（坐标、孔径、外径、所属网络）
- 所有覆铜边框（`PCB_PrimitivePour`）与禁止/约束区域（`PCB_PrimitiveRegion`）
- 实时运行 `eda.pcb_Drc.checkDetailed({ includeGroups: true })` 得到的 DRC 违规清单

### 第 2 步：运行自动化 PCB 体检引擎

参考 [references/routing-and-review-checklist.md](./references/routing-and-review-checklist.md) 中的工程判定标准，运行：

```powershell
py "<skill-dir>/scripts/analyze_pcb.py" --input pcb_raw.json --output audit_report.json
```

自动化审计会输出完整的量化指标与分级问题列表（`CRITICAL` / `WARNING` / `INFO`）：
- **走线总长度（mm）与各网络绕线系数（Detour Ratio）** → 揪出无意义长线与绕大圈走线
- **直角/锐角走线清单（Corner Angle ≤ 95°）** → 精确到交点坐标 `(x, y)`、角度、网络和图层
- **去耦电容距离审计** → 自动匹配电源去耦电容与最近 IC 电源引脚，计算实际距离（mm/mil）
- **电源走线宽度审计** → 自动识别 `5V/VBUS/VCC/3V3/3.3V/VBAT/PWR/HEAT` 等网络，检查低于推荐宽度的线段
- **天线区域净空与禁止铺铜检查** → 检测无线模块（如 ESP32/ESP8266/BLE/Wi-Fi）天线区是否缺失禁止铺铜区、是否有走线/过孔/铜皮侵入天线净空
- **过孔与地孔检查** → 统计信号过孔 vs GND 缝合过孔数量、检查过孔尺寸是否符合嘉立创免费打样工艺（孔 ≥ 0.3mm / 外径 ≥ 0.6mm）、单网络换层过多提示
- **悬空线头（Stub）与板边距离检查** → 防止天线效应与铣边割伤铜皮
- **官方 DRC 违规翻译** → 将 JLCEDA DRC 报错分类整理为中文修复指南

### 第 3 步：渲染诊断标注图与优化示范图

1. **生成问题诊断图（必出）**——把体检出的问题直接画在用户当前 PCB 的暗色视图上：
   ```powershell
   py "<skill-dir>/scripts/render_pcb_diagrams.py" --input pcb_raw.json --audit audit_report.json --mode audit --output pcb_audit_annotated.png
   ```
2. **生成优化参考/验收图（推荐或复检后必出）**：
   - 当用户需要直观看到“改完后应该长什么样”，或者用户改完板子再次提交复检通过后，生成标准暗色验收图，并在标题自动展示前后量化对比：
   ```powershell
   py "<skill-dir>/scripts/render_pcb_diagrams.py" --input pcb_optimized.json --baseline audit_report.json --mode routing --output pcb_verified_routing.png
   ```
   标题格式示例：
   `VERIFIED PCB_Main Layout & Routing | Track=381.1mm (was 516.8mm) | SigVias=22 (was 38) | DRC=0`

### 第 4 步：输出详尽体检报告与逐项整改教程

报告必须结构清晰、循序渐进：
1. **体检总览仪表盘**：综合评分（0–100）、总走线长度、信号过孔数、GND 缝合孔数、官方 DRC 违规数、严重/警告/建议问题计数。
2. **视觉诊断图**（展示 `pcb_audit_annotated.png`，若有优化前后对比则并排或分步展示 `pcb_verified_routing.png`）。
3. **按优先级逐项讲解问题**（先 `CRITICAL` 致命/工艺问题 → 再 `WARNING` 电气与 EMC 隐患 → 最后 `INFO` 进阶美观优化）：
   - 每条问题严格写出：**问题编号 & 类型 | 位置（位号/网络/坐标） | 实测值 vs 推荐标准 | 为什么要改（通俗原理解析） | 嘉立创EDA怎么改（具体操作步骤）**。
4. **投板前最后 1 分钟 DFM 清单**（结合嘉立创 2 层板免费打样工艺要求：线宽线距、过孔规格、丝印不压焊盘、铺铜重铺、最终 DRC=0）。

---

## 附属文件索引（按需查阅）

- **布局方法论百科**：[references/placement-methodology.md](./references/placement-methodology.md)
- **走线检查、DRC 与工艺标准百科**：[references/routing-and-review-checklist.md](./references/routing-and-review-checklist.md)
- **嘉立创 CLI 提取与坐标规范**：[references/lceda-cli-extraction.md](./references/lceda-cli-extraction.md)
- **原理图提取脚本**：[scripts/extract_sch.js](./scripts/extract_sch.js)
- **PCB 与 DRC 提取脚本**：[scripts/extract_pcb.js](./scripts/extract_pcb.js)
- **PCB 自动审计分析脚本**：[scripts/analyze_pcb.py](./scripts/analyze_pcb.py)
- **暗色高清工程图渲染器**：[scripts/render_pcb_diagrams.py](./scripts/render_pcb_diagrams.py)
