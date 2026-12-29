# 原理图深度识别与联网数据手册（Datasheet）核验指南

**铁律：画 PCB 之前必须先确认原理图没有硬伤！** 原理图接错一根线或选错一颗电平不兼容的芯片，PCB 布得再漂亮打出来也是“废板”。

本指南规定了 **阶段 0（原理图识别 + 联网查数据手册检错）** 的标准执行流程，将 **本地确定性网表/BOM/ERC 检查** 与 **联网查阅官方数据手册核验** 深度结合。

---

## 一、标准 3 步原理图体检流水线

### 第 1 步：深度提取原理图（`extract_sch.js` v2.0）
```powershell
lceda-pro invoke --session <sessionId> --code-file "<skill-dir>/scripts/extract_sch.js" | Out-String | Set-Content -Encoding utf8 sch_raw.json
```
- **多板工程自动识别**：若工程包含多个原理图（如主板 `Schematic_Main`、灯板 `Schematic_LedRing`、加热板 `Schematic_Heater`），`allSchematics` 会列出全部清单，并优先提取当前打开的图页或主控板；可用 `--args '{\"schematicName\":\"...\"}'` 或 `--args '{\"allSchematics\":true}'` 精准切换。
- **自动解析占位符**：自动将嘉立创常见属性占位符 `={Manufacturer Part}` / `={Value}` 解析为真实芯片型号（`canonicalPart`）、标称阻容值（`value`）、制造商编号（`manufacturerId`）与立创商城编号（`supplierId`，如 `C2913202`）。
- **同步抓取实时 ERC**：调用 `eda.sch_Drc.check(true, false, true)` 读取官方悬空引脚、重名网络、输出短接、位号重复与属性不匹配告警。

### 第 2 步：运行静态预检与数据手册核验队列生成（`analyze_sch.py`）
```powershell
py "<skill-dir>/scripts/analyze_sch.py" --input sch_raw.json --output sch_audit.json
```
脚本自动完成 **7 项确定性排查**：
1. **官方 ERC 翻译（S1）**：翻译 `CHECKFLOATPIN`、`ONENETNAME`、`OUT-OUT`、`REPEATREFDES` 等告警。
2. **BOM / LCSC / MPN 与阻容值一致性审计（S2，极高频真实坑！）**：
   - 很多新手习惯复制一颗 `10kΩ` 电阻或 `100nF` 电容后**只改文字 `Value` 为 `1kΩ` / `10pF` / `22uF`**，却忘了更换 `manufacturerId` 或立创 `C 编号`（如 `C14663`）；
   - 立创 SMT 贴片**严格按 LCSC C 编号上料**，会导致晶振 10pF 被贴成 100nF 直接不起振！脚本会自动解码 EIA 编码并拦截此类冲突。
3. **网络标签拼写错误检测（S3）**：找出全图仅连接 1 个引脚的命名网络，并通过编辑距离（Levenshtein ≤ 2）揪出隐性错别字（如 `OLED_SCA` vs `OLED_SCL`）。
4. **关键引脚悬空检测（S4）**：揪出无非连接标识 (`×`) 且未连线的 `VCC/VDD/GND/EN/CHIP_PU/RST/OE/BOOT/CC1/CC2/VBG` 引脚。
5. **USB Type-C CC1/CC2 独立 5.1kΩ 下拉检测（S5）**：拦截漏接 CC 电阻、阻值错误或两脚短接共用一颗电阻（会导致 C-to-C 线无法输出 5V）。
6. **常见总线与外围保护检查（S6）**：I2C 上拉电阻、普通 LED 漏串限流电阻、功率 MOSFET 漏栅极下拉电阻、IC 电源轨漏去耦电容。
7. **自动生成 `datasheetLookupQueue`（S7）**：筛选出全部需要联网查手册的关键芯片（MCU/无线模组、LDO/DC-DC、电平转换/逻辑门、ADC/传感器、MOSFET/三极管、TVS/保护二极管、Type-C/可寻址灯珠），并附带每个实例的 **真实引脚→网络映射表** 与检索关键词。

### 第 3 步：联网查阅官方数据手册，逐芯核验电路错误（核心！）

拿到 `sch_audit.json` 中的 `datasheetLookupQueue` 后，**AI 必须使用联网搜索工具（如 `search_web`）逐一查询关键芯片的官方 Datasheet / 立创商城规格书**（严禁凭记忆瞎猜冷门芯片引脚或电压阈值！），对照用户的 `instances[].pins` 引脚网络表，逐项执行 **8 维数据手册交叉验证**：

---

## 二、8 维数据手册交叉验证清单（AI 联网核验必查项）

| 核验维度 | 查阅数据手册的哪些章节 | 典型新手致命错误（真实高频案例） |
| :--- | :--- | :--- |
| **1. 引脚编号与封装映射** | Pin Configuration / Pinout（对照实际封装如 `SOT-223` / `SOT-23` / `QFN`） | `AMS1117`（1=GND, 2=OUT, 3=IN）与 `LM317`（1=ADJ, 2=OUT, 3=IN）或 `7805` 引脚弄混；`SOT-23` NMOS（1=G, 2=S, 3=D）误接成三极管 B/E/C；`USB-UART` 的 `TXD/RXD` 没交叉直连导致无法下载 |
| **2. 供电电压、压差与绝对最大额定值** | Absolute Maximum Ratings / Recommended Operating Conditions | 5V 系统误用 3.3V 耐压器件；`AMS1117-3.3` 最小压差 ~1.1~1.3V（若从 3.7V 锂电池供电会导致输出掉到 2.5V！应换低 dropout 如 `ME6211`/`RT9013`）；电解/陶瓷电容耐压未留 ≥1.5× 裕量 |
| **3. 逻辑电平兼容性 (`VIH` / `VIL`)** | Electrical Characteristics (`VIH`, `VIL`, `I/O 5V-tolerant`) | **经典坑**：3.3V MCU 驱动 5V 供电的 `WS2812B`（`VIH ≥ 0.7×5V = 3.5V > 3.3V`），若电平转换误选 `74HC1G125`（CMOS 阈值 `3.5V`）仍无法可靠触发，必须选 TTL 阈值 **`74AHCT1G125`（`VIH = 2.0V`）**；ESP32 GPIO 非 5V 耐压直接接 5V 传感器 |
| **4. 使能、复位与启动配置脚 (Strapping / Boot)** | Strapping Pins / Power-on Reset / Chip Enable | `ESP32-C3`（GPIO2/8/9）或 `ESP32-S3`（GPIO0/3/45/46）接了强下拉/上拉外设导致上电卡死进下载模式；`EN/CHIP_PU` 缺少手册要求的 `10kΩ + 0.1~1μF` RC 延时导致冷启动失败；`OE#` 低有效误接 VCC 导致输出永远高阻 |
| **5. 外围推荐电路与计算公式** | Typical Application Circuit / Feedback Formula | 反馈分压公式算错（如 `HX711`：`AVDD = VBG × (R1+R2)/R2 = 1.25V × (1 + R1/R2)` 必须 `< VSUP - 0.1V`；DC-DC `Vout = Vfb × (1 + Rtop/Rbot)`）；晶振负载电容 $C_1 = C_2 \approx 2(C_L - C_{\text{stray}})$ 选错；`VBG`/`VREF` 漏接旁路电容 |
| **6. MOSFET / 驱动级载流与栅极电压** | `Vgs(th)`, `Rds(on) @ Vgs=2.5V/3.3V/4.5V`, `Id`, `SOA` | 用 3.3V GPIO 直接驱动需要 `Vgs = 10V` 才能完全导通的 `IRF540N`（半导通剧烈发烫烧毁！3.3V 驱动应选 `AO3400A` / `SI2302` 等低阈值逻辑电平管）；大功率感性/发热负载漏续流二极管或肖特基方向接反 |
| **7. ADC 输入量程与传感器偏置** | ADC Electrical Characteristics / Sensor Datasheet | **经典坑**：`ESP32-C3` ADC 在 11/12dB 衰减下有效线性上限仅约 `2.5V`（若 NTC 分压上拉到 `3.3V`，低温高阻态时分压接近 3V 会进入饱和非线性区）；NTC/电桥分压电阻阻值选配失衡导致灵敏度极差 |
| **8. 保护器件参数与极性** | TVS `VRWM` / `VBR`, PTC `Ihold` / `Itrip`, Fuse Rating | 5V 电源误选 `SMAJ3.3A`（正常 5V 通电即击穿短路！）或单向 TVS 正反接反；自恢复保险丝 `Ihold` 小于实际负载峰值电流（如电热膜+Wi-Fi 需 ≥ 1.5~2A 保持电流） |

---

## 三、数据手册核验结果写入格式（供交互式 HTML 展示）

完成联网核验后，将每颗关键芯片的核验结论追加回 `sch_audit.json` 的 `datasheetFindings`（以及如有错误同步追加到 `issues` 中，类别设为 `DATASHEET_ERROR` / `DATASHEET_WARNING`）：

```json
{
  "datasheetFindings": [
    {
      "designator": "U3",
      "part": "SN74AHCT1G125DBVR",
      "lcsc": "C9055",
      "status": "PASS",
      "source": "TI SN74AHCT1G125 Datasheet (SCLS377)",
      "summary": "VCC=5V，TTL 输入阈值 VIH=2.0V 完美兼容 3.3V ESP32 GPIO；Pin1 OE# 接地常使能，Pin2 A=LED_DIN_3V3，Pin4 Y 经 330Ω 驱动 WS2812B 正确。",
      "checks": [
        "供电范围 4.5V~5.5V（实接 5V ✅）",
        "VIH_min = 2.0V ≤ 3.3V（电平转换有效 ✅）",
        "Pin1 OE# 接 GND 低电平使能 ✅"
      ]
    }
  ]
}
```

> **证据铁律**：
> 1. 每一条数据手册核验结论都必须标注**来源手册型号与具体参数值**（如 `VIH = 2.0V`、`AVDD = 1.25×(20k+8.2k)/8.2k = 4.30V < 4.9V`、`VRWM = 5.0V`）；
> 2. 若某颗芯片因型号残缺（如仅写 `U1` 且无 MPN/LCSC）无法联网确认，必须明确标记 `status: "UNVERIFIED"` 并提醒用户补充型号，**绝不假装核验通过**；
> 3. 若发现 **CRITICAL 级原理图错误**（如电源反接、芯片电平不兼容、CC 脚缺失、BOM 贴错料），必须**先提醒用户修正原理图**，再进入阶段 A 的 PCB 布局教学！
