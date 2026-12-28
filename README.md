# PCB Beginner Coach — 嘉立创 EDA 新手画板教学 Skill

<p align="center">
  <strong>简体中文</strong> ·
  <a href="./README.en.md">English</a> ·
  <a href="./README.ja.md">日本語</a> ·
  <a href="./README.zh-TW.md">繁體中文</a> ·
  <a href="./README.ko.md">한국어</a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/JLCEDA_Pro-CLI_v4.1.70+-2563eb?style=for-the-badge" alt="JLCEDA Pro CLI" />
  <img src="https://img.shields.io/badge/Python-3.10+-22c55e?style=for-the-badge&logo=python&logoColor=white" alt="Python" />
  <img src="https://img.shields.io/badge/Agent_Skill-Antigravity-7c3aed?style=for-the-badge" alt="Agent Skill" />
  <img src="https://img.shields.io/badge/License-Attribution_%26_Restricted-dc2626?style=for-the-badge" alt="Custom Attribution License" />
</p>

> **帮硬件新手跨过「画完原理图，不知道 PCB 从哪下手」的第一道门槛。**  
> 通过 **嘉立创 EDA 专业版 / EasyEDA Pro CLI** 直接读取你的真实原理图与 PCB 数据，内置 **单文件离线交互式 HTML 教学工作台**（样式与交互已固化在 Skill 模板中，AI 只需产出教程步骤与器件坐标），并严格执行 **阶段隔离**：**未开始布局/布线时只教你怎么一步步摆元件，布好线后才开启走线体检与 DRC 优化。**

---

## ✨ 核心能力（严格阶段隔离）

| 阶段 | 触发条件 | 新手痛点 | 本 Skill 为你做什么 |
| :--- | :--- | :--- | :--- |
| **阶段 A：交互式分步布局教学** | 仅画完原理图，或 PCB 尚未布线（`tracks = 0`） | 几十个元件堆在一起、飞线像蜘蛛网，不知道先摆谁、摆在哪 | ① 自动读取原理图器件与网表（支持仅原理图自动合成焊盘或读取真实 PCB 封装）<br>② **严格只教布局，绝不提前报走线/DRC 错**<br>③ 生成 **交互式 HTML 分步布局私教**：元件从「待放置区」按 ①~⑦ 步动画飞入板框、高亮引脚对齐线、点击定位器件与自检打卡 |
| **阶段 B：交互式走线体检与优化** | 已完成布线（`tracks > 0`） | 勉强连完了飞线，不确定有没有犯大忌（细电源线、远去耦电容、直角、天线区铺铜、绕长线） | ① 一键提取 PCB 几何（板框、焊盘、导线、过孔、覆铜、禁止区）与实时 DRC<br>② 自动运行 **10 大新手高频问题体检引擎**<br>③ 生成 **交互式 HTML 体检工作台**：点击任意问题卡自动缩放聚焦板图病灶，并支持 **初版 ↔ 优化验收版** 一键切换对比 |

---

## 🖼️ 交互式 HTML 效果与实战讲解

以下以一块典型的 **ESP32-C3 智能温湿度监控节点**（包含 Type-C 供电、防反接保护、AMS1117 稳压、ESP32-C3 Wi-Fi/BLE 模组、I2C 传感器接口、MOSFET 功率驱动及 4 颗 M3 定位孔）为例，展示本 Skill 的交互式 HTML 工作台与工程图纸效果。

### 阶段 A：交互式 HTML 分步布局私教（未布线时仅开启此模式）

当你刚画完原理图问「接下来怎么摆元件？」时，AI 会结合原理图生成 `coach_plan.json`，并调用 `build_interactive_coach.py` 注入 Skill 内置模板，输出可直接在浏览器离线打开的 **交互式分步布局工作台**：

- 左侧暗色 PCB 画布展示 **待放置元件区**、紫色倒角板框、M3 螺帽避让虚线、橄榄色 `ANTENNA KEEPOUT` 与实时飞线；
- 每点击一次 **「下一步」**（或键盘 `→` / `▶ 自动演示`），对应模块的元件便会飞入指定位置并亮起引脚对齐辅助线；
- 右侧同步讲解 **摆在哪里、为什么摆这里（物理/电流原因）、嘉立创 EDA 实操快捷键、新手避坑与自检清单**。

![交互式 HTML 分步布局教学工作台](./assets/05_interactive_html_layout_coach.png)

同时支持通过 `render_pcb_diagrams.py` 导出暗色高清静态图用于文档归档（**红=5V主电源**、**橙=3.3V电源**、**绿/青=信号线**、**灰=GND**）：

![7步法建议布局与功能分区图](./assets/01_placement_guide_zones.png)

![纯净版引脚对齐布局与飞线预检图](./assets/02_placement_clean_ratsnest.png)

> [!TIP]
> **为什么要「引脚对齐」？**  
> 例如 `ESP32-C3-MINI-1` 顶部为板载 PCB 天线（必须紧靠上板边并留全层 `ANTENNA KEEPOUT`），左侧为 `3V3` / `EN`，底部为 `I2C` / `PWM` / `LED`，右下为 `USB D+/D-`。把稳压与复位放左上、I2C 传感放左下、USB 放正下、MOSFET 驱动放右侧，飞线天然顺直，能直接减少 40% 以上过孔与交叉！

---

### 阶段 B：交互式 HTML 走线体检与优化对比（布好线后开启）

#### 1. 交互式 HTML 体检工作台（点击问题即定位板图病灶）

当你连完线后提交给 Skill，`analyze_pcb.py` 会定量排查 10 类问题并注入交互式 HTML：右侧支持按 **严重 / 警告 / 建议** 过滤，点击任意一条问题卡片，画布会自动平移放大并闪烁锁定病灶位置，同时展开嘉立创 EDA 整改步骤；右上角还支持一键切换 **「🔍 初版问题版 ↔ ✨ 优化验收版」**：

![交互式 HTML 走线体检工作台](./assets/06_interactive_html_routing_audit.png)

对应的静态高清诊断标注图（高亮天线净空违规、品红细电源光晕、琥珀色电容测距箭头、黄色绕远长线与红色直角圆环）：

![初版 PCB 体检问题诊断图](./assets/03_pcb_beginner_v1_audit.png)

**本示例自动检出的典型新手错误：**
- **天线净空区严重违规（红色斜线警示框）**：无线模块顶部未放置禁止铺铜区，底层 GND 铜皮直接盖在天线正下方，且 `I2C_SCL` / `I2C_SDA` 走线直接穿越天线区 → 会导致 Wi-Fi/BLE 信号衰减 15 dB 以上。
- **电源走线过细（品红高亮光晕）**：`VBUS`、`5V_FUSED`、`5V` 主供电全用 `8 mil (0.20 mm)` 细信号线，`3V3` 仅 `10 mil` → 大电流下压降大、发热甚至引起芯片掉电重启。
- **滤波/去耦电容距电源脚过远（琥珀色虚线测距箭头）**：`C3`（100nF）距电源引脚达 **`10.2 mm`**，`C1`（10uF）距 LDO `VIN` 达 **`34.3 mm`**（推荐 `≤ 3.0 mm`）→ 寄生电感削弱高频滤波效果。
- **严重绕远长线与过多过孔（黄色虚线高亮）**：`LED_STAT` 直线仅 `13.1 mm` 却绕板边走了 `67.4 mm`（绕行 **5.16×**）并打了 4 个无意义过孔；`I2C` 绕行达 `2.5×~3.1×`。
- **90° 直角与锐角酸角走线（红色圆环靶标）**：多条网络存在 90° 直角及 `< 65°` 锐角，蚀刻易形成酸角且拐角阻抗突变。
- **悬空线头（Stub）与缺少地过孔**：`ESP_EN` 留有未删除残枝，且整板仅 1 颗 GND 过孔。

#### 2. 整改优化后验收图（前后量化指标对比）

按照 Skill 给出的嘉立创 EDA 逐项操作建议整改后，再次运行体检并传入 `--baseline` 生成 **优化验收对比图**（顶层红色、底层蓝色、线宽按真实 mil 成比例、发光绿环表示信号过孔、灰蓝圆环表示 GND 缝合过孔）：

![整改优化后验收走线图](./assets/04_pcb_verified_v2_routing.png)

| 核心工程指标 | 整改前（新手初版） | 整改后（优化验收版） | 改善说明 |
| :--- | :---: | :---: | :--- |
| **走线总长度** | `445.0 mm` | **`309.2 mm`** | **缩短 30.5%**，通道更宽敞 |
| **电源线宽（5V / 3.3V）** | `8 mil` / `10 mil` ❌ | **`26~30 mil` / `18~20 mil`** ✅ | 满足 1oz 载流与低压降要求 |
| **去耦电容 `C3` 距离** | `10.2 mm` ❌ | **`≤ 2.5 mm`** ✅ | 紧贴 MCU 电源脚，高频滤波有效 |
| **天线净空区** | 漏设禁铜 + 2 线穿越 ❌ | **全层 `ANTENNA_KEEPOUT` + `0 traces`** ✅ | 射频辐射零遮挡 |
| **严重绕远长线** | `3` 条（最高 `5.16×`）❌ | **`0` 条** ✅ | 引脚对齐最短直连 |
| **GND 缝合过孔** | `1` 颗 ❌ | **`14` 颗** ✅ | 顶底层地平面紧密缝合、低阻回流 |

---

## 🔍 10 大自动体检规则一览

`scripts/analyze_pcb.py` 对提取的真实 PCB JSON 执行确定性几何与电气规则检查：

1. **90° 直角与锐角（< 90°）走线检测**：逐一计算同层同网络共端点导线内角，精准定位酸角与直角坐标。
2. **电源走线宽度审计**：自动识别主电源（`5V/VBUS/VCC/VBAT`）、二级电源（`3V3/AVCC`）与大功率负载网，自动排除 `PWM/CTRL/EN/SCL/SDA` 信号线避免误报。
3. **去耦/滤波电容距离审计**：自动匹配电源-地电容与最近 IC 电源引脚，计算实际欧氏距离（`mm` & `mil`）。
4. **天线净空区与禁铺铜检查**：自动识别 `ESP32/ESP8266/nRF52/Wi-Fi/BLE` 模组天线区域与 `PCB_PrimitiveRegion` 禁止区，检出漏设禁铜、走线穿越、过孔侵入及铜皮覆盖。
5. **长线与绕远检测**：对比各网络实际走线总长与最小生成树（MST）最短路径之比（Detour Ratio）。
6. **过孔工艺与地孔缝合检查**：核对嘉立创免费打样红线（内径 `≥ 0.3 mm` / 外径 `≥ 0.6 mm`）、检出单条信号线频繁换层及 GND 缝合地孔不足。
7. **悬空线头（Stub）检测**：揪出未连接任何焊盘/过孔/导线的残留天线残枝。
8. **板边安全距离检查**：检测走线距板框是否 `< 0.3 mm (12 mil)`，避免铣边/V-CUT 露铜。
9. **官方 DRC 实时读取与中文解读**：直接调用 `eda.pcb_Drc.checkDetailed()` 并将原始报错转化为新手能懂的排查步骤。
10. **综合健康评分（0–100）与前后指标对比**：自动生成可用于标题栏对比的 JSON 指标报告。

---

## 📦 目录结构

```text
pcb-beginner-coach/
├── SKILL.md                                # Skill 主指令（严格阶段门禁、HTML 工作流与调用规范）
├── README.md                               # 简体中文说明（默认）
├── README.en.md                            # English Documentation
├── README.ja.md                            # 日本語ドキュメント
├── README.zh-TW.md                         # 繁體中文說明
├── README.ko.md                            # 한국어 문서
├── LICENSE                                 # 署名与受限使用许可证
├── templates/                              # Skill 内置交互式 HTML 前端外观模板
│   └── pcb_coach_interactive.html          # 单文件暗色交互式工作台（阶段 A 布局 / 阶段 B 体检）
├── assets/                                 # README 示例展示图
│   ├── 01_placement_guide_zones.png
│   ├── 02_placement_clean_ratsnest.png
│   ├── 03_pcb_beginner_v1_audit.png
│   ├── 04_pcb_verified_v2_routing.png
│   ├── 05_interactive_html_layout_coach.png
│   └── 06_interactive_html_routing_audit.png
├── references/                             # 渐进式加载的硬件教学百科
│   ├── placement-methodology.md            # 7 步法 PCB 布局方法论与模块摆法速查
│   ├── routing-and-review-checklist.md     # 10 大常见病、1oz 线宽载流表与嘉立创工艺红线
│   └── lceda-cli-extraction.md             # 嘉立创 EDA CLI 提取、坐标单位与 PowerShell 规范
└── scripts/                                # 确定性提取、体检、HTML 生成与渲染脚本
    ├── extract_sch.js                      # CLI 原理图器件与网表提取脚本
    ├── extract_pcb.js                      # CLI PCB 几何、区域、覆铜与 DRC 提取脚本
    ├── analyze_pcb.py                      # 10 大规则 PCB 自动化体检引擎
    ├── build_interactive_coach.py          # 交互式 HTML 生成器（自动阶段识别 + 原理图合成焊盘）
    └── render_pcb_diagrams.py              # 可选静态暗色高清工程图渲染器（placement / audit / routing）
```

---

## 🚀 安装与环境要求

### 1. 前置依赖
- **嘉立创 EDA 专业版桌面客户端** `v4.1.70+`（大陆版 `lceda-pro` 或海外版 `easyeda-pro`，推荐使用 `v4.1.120+` 以获得完整 DRC 与 Source API 支持）。
- **Python 3.10+**：生成交互式 HTML 仅依赖 Python 标准库（零第三方依赖即可运行）；如需额外导出静态 PNG 工程图，安装：
  ```bash
  pip install matplotlib numpy pillow
  ```

### 2. 安装本 Skill

**全局安装（推荐，所有工作区可用）：**

```bash
# Windows (PowerShell / Git Bash)
git clone https://github.com/FrostyT0216/pcb-beginner-coach.git "$HOME/.agents/skills/pcb-beginner-coach"

# macOS / Linux
git clone https://github.com/FrostyT0216/pcb-beginner-coach.git ~/.agents/skills/pcb-beginner-coach
```

**仅当前项目安装：**

```bash
git clone https://github.com/FrostyT0216/pcb-beginner-coach.git .agents/skills/pcb-beginner-coach
```

---

## 💬 怎么向 AI 提问使用？

在嘉立创 EDA 专业版中打开你的工程后，直接对 AI 说：

- **场景 1（刚画完原理图，求布局指导）：**
  > 「我画完原理图了，接下来进入 PCB 怎么下手？请读取我当前嘉立创工程，给我一套建议布局图，并讲清楚每部分元件的摆放顺序和原因。」
- **场景 2（画完 PCB，求全面体检）：**
  > 「我把板子画完了，帮我用嘉立创 CLI 读一下 PCB 检查有没有问题：看看有没有走长线、直角走线、滤波电容离引脚太远、天线区忘设禁止铺铜、电源线没加宽，顺便帮我看看 DRC 怎么改。」
- **场景 3（改完复检，看优化对比）：**
  > 「我按你的建议改完线了，帮我重新跑一遍体检，生成一张优化前后的走线指标对比图。」

---

## 🛠️ 脚本独立命令行用法（开发者参考）

```powershell
# 1. 从当前嘉立创 EDA 会话提取原理图与 PCB 数据
lceda-pro invoke --session <sessionId> --code-file scripts/extract_sch.js | Out-String | Set-Content -Encoding utf8 sch.json
lceda-pro invoke --session <sessionId> --code-file scripts/extract_pcb.js | Out-String | Set-Content -Encoding utf8 pcb.json

# 2. 阶段 A（未布线时）：结合 AI 生成的 coach_plan.json 构建交互式分步布局 HTML
python scripts/build_interactive_coach.py --mode placement --pcb pcb.json --coach coach_plan.json --output pcb_layout_coach.html
# 或仅原理图（自动合成封装焊盘）：
python scripts/build_interactive_coach.py --mode placement --sch sch.json --coach coach_plan.json --output pcb_layout_coach.html

# 3. 阶段 B（已布线时）：运行 10 大规则体检并构建交互式体检与对比 HTML
python scripts/analyze_pcb.py --input pcb.json --output audit.json
python scripts/build_interactive_coach.py --mode audit --pcb pcb.json --audit audit.json --output pcb_routing_audit.html

# 4. （可选）导出静态暗色高清 PNG 工程图
python scripts/render_pcb_diagrams.py --input pcb.json --mode placement --show-zones --output placement.png
python scripts/render_pcb_diagrams.py --input pcb.json --audit audit.json --mode audit --output audit.png
python scripts/render_pcb_diagrams.py --input pcb_v2.json --audit audit_v2.json --baseline audit.json --mode routing --output verified.png
```

---

## 📄 许可证与使用限制（License）

> [!IMPORTANT]
> 本项目采用 **[PCB Beginner Coach Attribution & Restricted-Use License (v1.0)](./LICENSE)**：
> 1. **必须署名（Attribution Required）**：任何使用、修改、衍生作品、教学文章或二次分发均必须保留版权声明与完整许可证，并清晰署名原作者 `FrostyT0216` 及本项目地址。
> 2. **严格禁止使用主体**：明确排除 **Anthropic 公司（Anthropic PBC）及其相关产品、服务、模型**，以及**任何仍持有有效/存活 Claude 账号的个人或组织用户**对本项目的任何使用、复制、运行、修改、分发或训练权限。详见 [LICENSE](./LICENSE)。
