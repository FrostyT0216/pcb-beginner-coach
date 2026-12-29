# 嘉立创EDA专业版 CLI 数据提取与坐标规范

本参考文档说明如何通过 `lceda-pro`（大陆版）或 `easyeda-pro`（海外版）CLI 安全、准确地读取原理图和 PCB 数据，供 `pcb-beginner-coach` 的分析脚本与绘图脚本消费。

---

## 一、前置检测与会话管理

1. **优先探测客户端安装和运行状态**：
   ```powershell
   # Windows PowerShell（海外版将 lceda-pro 替换为 easyeda-pro）
   lceda-pro --help | Out-String
   lceda-pro doctor | Out-String
   ```
   ```bash
   # macOS / Linux / Git Bash
   lceda-pro --help
   lceda-pro doctor
   ```
   记录客户端版本（需 `v4.1.70+`）与 `doctor.connected` 状态。若用户已安装可选的 `easyeda-cli` Skill，也可以按该 Skill 提供的标准流程检测安装路径；未安装时无需依赖它，直接从 `PATH` 调用或让用户提供可执行文件路径即可。
2. **PowerShell 输出捕获与 JSON 参数转义注意**：
   - `lceda-pro` / `easyeda-pro` 在 Windows PowerShell 中直接赋值给变量可能为空，务必配合 `| Out-String`（保存文件时建议 `| Set-Content -Encoding utf8`，同时本 Skill 的 Python 脚本也原生兼容 UTF-16 与 UTF-8）。
   - 在 Windows PowerShell 5.1 中向 `--args` 传递 JSON 对象时，双引号需用反斜杠转义：
     ```powershell
     lceda-pro invoke --session <sid> --args '{\"pcbName\":\"PCB_Main\"}' --code-file extract_pcb.js | Out-String | Set-Content -Encoding utf8 pcb_raw.json
     ```
3. **会话选择原则**：
   - 查看 `session list`，若已有 `origin: "user"` 且打开了目标工程，可直接用其 `sessionId` 做只读查询，**绝对不要关闭用户窗口**。
   - 若要打开指定 `.eprj3` / `.eprj2` 文件，用 `open --path "C:/path/to/Project.eprj3"`（所有路径一律使用正斜杠 `/`），操作完毕后务必执行：
     `lceda-pro session close --session <sessionId> --destroy`

---

## 二、单位与坐标系统约定（非常关键！）

实测 **JLCEDA Pro v4.1.x** PCB 画布与 DRC API 的几何单位均为 **`mil`（1 mil = 0.0254 mm，1 mm = 39.3700787 mil）**，个别底层接口或历史字段存在 `10 mil` 单位（例如 `IPCB_DrcViolation.minDistance` 和 `clearance` 的文档明确说明“单位为 10 mil，换算为 mil 需乘以 10”）。

`scripts/extract_pcb.js` 会原样导出 PCB 的 `mil` 坐标并在顶层记录 `units: "mil"`，同时 `scripts/analyze_pcb.py` 和 `scripts/render_pcb_diagrams.py` 均内置 `MIL_TO_MM = 0.0254` 换算常量，确保：
- 坐标轴刻度与嘉立创EDA画布 `mil` 坐标完全一致（例如 `1000 ~ 3300 mil`）；
- 所有报告数值（总走线长度、电容距离、线宽、板框尺寸）同时给出 `mm` 和 `mil`，方便新手在嘉立创EDA中直接对照检查！

---

## 三、数据提取脚本使用说明

### 1. 提取原理图数据 (`scripts/extract_sch.js` v2.0)
```powershell
lceda-pro invoke --session <sessionId> --code-file "<skill-dir>/scripts/extract_sch.js" | Out-String | Set-Content -Encoding utf8 sch_raw.json
```
- **多板工程智能识别**：导出工程全部原理图索引 `allSchematics`，默认优先读取当前激活图页（或名称含 `Main`/`主控` 的主控板），并支持 `--args '{\"schematicName\":\"...\",\"pageName\":\"...\"}'` 或 `--args '{\"allSchematics\":true}'`；
- **属性占位符自动解析**：自动将 `={Manufacturer Part}` / `={Value}` 解析为真实芯片型号 `canonicalPart`、阻容值 `value`、制造商编号 `manufacturerId` 与立创编号 `supplierId`（`Cxxxxxx`），直接供 `analyze_sch.py` 做 BOM 一致性检查与联网数据手册检索；
- **引脚与网表深度提取**：读取全部器件引脚的 `pinType`、非连接标识 `noConnected`（区分刻意 NC 与漏连悬空脚）、原理图文字批注 `annotations`、电源轨 `powerRails` 与官方 `SCH_Netlist.getNetlist('JLCEDA')` 网表；
- **实时原理图 ERC/DRC**：直接调用 `eda.sch_Drc.check(true, false, true)` 捕获 `CHECKFLOATPIN`、`ONENETNAME`、`OUT-OUT`、`REPEATREFDES`、`ATTRMATCHCODE` 等告警。

### 2. 提取 PCB 与 DRC 数据 (`scripts/extract_pcb.js` v1.1)
```powershell
lceda-pro invoke --session <sessionId> --code-file "<skill-dir>/scripts/extract_pcb.js" | Out-String | Set-Content -Encoding utf8 pcb_raw.json
```
- 导出全部 PCB 列表 `allPcbs`，默认优先激活当前正在查看的 PCB（或主控板 `PCB_Main`，亦可通过 `--args '{\"pcbName\":\"...\"}'` 指定），等待 `DMT_EditorControl.waitForDocumentReady(tabId)`；
- 读取：
  - `boardOutline`：`EPCB_LayerId.BOARD_OUTLINE (11)` 上的折线、直线、圆弧；
  - `components`：所有封装器件的位号、名称、坐标、旋转、图层、焊盘列表（通过 `getAllPins()` 提取每个焊盘的真实世界坐标、尺寸、形状与网络）；
  - `freePads`：不属于封装的独立焊盘/定位孔（如 NPTH/PTH 螺丝孔）；
  - `tracks`：所有铜层直线（`PCB_PrimitiveLine`）和圆弧（`PCB_PrimitiveArc`）的起止点、层 ID（`1=TOP`, `2=BOTTOM`）、线宽和网络；
  - `vias`：所有过孔的坐标、孔径、外径、网络；
  - `pours`：所有覆铜边框（`PCB_PrimitivePour`）的图层、网络、多边形顶点；
  - `regions`：所有禁止区域/约束区域（`PCB_PrimitiveRegion`）的图层、规则类型、名称和多边形顶点；
  - `drc`：实时调用 `eda.pcb_Drc.checkDetailed({ includeGroups: true })` 返回的 DRC 违规清单（包含安全捕获，防止不完整结果中断提取）。

---

## 四、API 版本差异回退原则

嘉立创EDA CLI 的 API 会随版本演进。如果某个方法名在新旧版本中报错：
1. 立即用 `lceda-pro doc api --search <keyword>` → `--class-name <Class>` → `--method-name <method>` 逐步确认；
2. 切勿运行无参数的 `doc api`（会倾倒数百个类撑爆上下文）；
3. `extract_sch.js` 和 `extract_pcb.js` 均对每个可选 getter 做了 `typeof obj.getState_X === 'function'` 防御式调用，确保跨版本高兼容性。
