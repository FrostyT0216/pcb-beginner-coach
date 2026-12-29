#!/usr/bin/env python3
"""
analyze_sch.py — Deterministic Schematic Pre-Check & Datasheet Verification Queue Builder.

Reads schematic JSON extracted via `extract_sch.js` (v1.0 or v2.0), performs 7 automated
schematic error checks BEFORE the user enters PCB layout, and builds a structured
`datasheetLookupQueue` so the AI agent can look up official datasheets online and verify
pinouts, voltage ratings, logic thresholds (VIH/VIL), strapping/boot pins, and formulas.

Checks:
  S1. Official JLCEDA Pro Schematic ERC/DRC translation (CHECKFLOATPIN, ONENETNAME, etc.)
  S2. BOM / LCSC C-number / MPN vs. Schematic Value mismatch (prevents JLCPCB SMT disasters!)
  S3. Power & Ground topology sanity, decoupling cap presence, and net-label typo detector
  S4. Floating critical pins (VCC/VDD/GND/EN/RST/OE/BOOT/CC1/CC2/VBG without NC marker)
  S5. USB Type-C CC1/CC2 independent 5.1k pull-down verification
  S6. Common interface & passive checks (I2C pull-ups, LED series R, MOSFET gate R, XTAL caps)
  S7. Key active-IC Datasheet Lookup Queue (MPN + LCSC + pin-to-net map + search queries)

Usage:
  py analyze_sch.py --input sch_raw.json --output sch_audit.json
"""

from __future__ import annotations
import argparse
import json
import math
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

# ---------- Net & Component Classification Patterns ----------

GND_RE = re.compile(r"(^|\b|_)(GND|AGND|DGND|PGND|VSS|0V|SHIELD|GND_SWITCH)(\b|_|$)", re.I)
SIGNAL_OVERRIDE_RE = re.compile(
    r"(DIN|DOUT|PWM|CTRL|GATE|SIG|STAT|SCL|SDA|TX|RX|MOSI|MISO|SCK|SCLK|CLK|CS|INT|ADC|SENSE|FB|RST|KEY|BTN|LED_)",
    re.I,
)
POWER_NET_RE = re.compile(
    r"(^|\b|_)(\+?3V3|3\.3V|\+?5V|VBUS|VBUS_IN|VCC|VDD|AVDD|DVDD|AVCC|VBAT|VIN|12V|24V|5V0|5V_IN|5V_FUSED|5V_PROT|VSUP|PWR)(\b|_|$)",
    re.I,
)
AUTO_NET_RE = re.compile(r"^(\$|\d+N|NET|N\$)", re.I)

CRITICAL_FLOAT_PIN_RE = re.compile(
    r"^(VCC|VDD|VDD3P3|3V3|5V|VBUS|VIN|VSUP|AVDD|DVDD|AVCC|GND|AGND|DGND|VSS|EP|EPAD|EN|CHIP_PU|RST|NRST|RESET|OE|OE#|/OE|CE|BOOT0?|CC1|CC2|VBG|VFB|XI|RATE)$",
    re.I,
)
I2C_NET_RE = re.compile(r"(^|_)(I2C_?)?(SDA|SCL)($|_|\d)", re.I)
MOSFET_PART_RE = re.compile(r"(AO34\d|SI23\d|IRF\d|IRLZ\d|2N7002|BSS138|DMG\d|CJ34\d|NCE\d|NMOS|PMOS|MOSFET)", re.I)
BJT_PART_RE = re.compile(r"(SS8050|SS8550|S8050|S8550|2N2222|2N3904|2N3906|MMBT\d|BC8\d|TIP\d|S901\d)", re.I)
ADDR_LED_RE = re.compile(r"(WS2812|SK6812|APA102|2812B|RGBC|NEOPIXEL)", re.I)
RF_MCU_RE = re.compile(r"(ESP32|ESP8266|STM32|RP2040|NRF52|CH32|ATMEGA|GD32|MSP430|STC\d|BL602|ASR\d|CI13\d)", re.I)
REGULATOR_RE = re.compile(r"(AMS1117|LM1117|ME6211|RT9013|XC6206|LM317|LM2596|MP1584|SY8089|TPS54\d|XL4015|ETA\d|MT3608|7805|78L05|LDO|BUCK|BOOST)", re.I)
LOGIC_LVL_RE = re.compile(r"(74AHCT|74HCT|74LVC|74HC|TXS010|TXB010|SN74|CD40\d|MAX3232|MAX485|CH340|CP2102|FT232)", re.I)
ANALOG_ADC_RE = re.compile(r"(HX711|ADS1115|ADS12\d|INA219|INA226|LM358|LM324|TLV\d|OPA\d|AD620|MAX6675|MAX31865|SHT\d|BME280|BMP280|MPU6050)", re.I)
PROT_DIODE_RE = re.compile(r"(SMAJ|SMBJ|PESD|USBLC6|SR05|SRV05|B5819|SS14|SS34|1N5819|1N4007|1N4148|MB6S|TVS|ESD|ZENER)", re.I)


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


def unwrap_sch(raw: dict[str, Any]) -> dict[str, Any]:
    if isinstance(raw, dict) and "ok" in raw and "value" in raw and isinstance(raw["value"], dict):
        return raw["value"]
    return raw


def is_gnd(net: str) -> bool:
    return bool(net and GND_RE.search(net.strip()))


def is_power(net: str) -> bool:
    n = (net or "").strip()
    if not n or is_gnd(n) or SIGNAL_OVERRIDE_RE.search(n):
        return False
    return bool(POWER_NET_RE.search(n))


def levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if len(a) < len(b):
        a, b = b, a
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        curr = [i]
        for j, cb in enumerate(b, 1):
            curr.append(min(prev[j] + 1, curr[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = curr
    return prev[-1]


# ---------- Passive Value & EIA Code Parsers ----------

def parse_resistance_ohms(text: str) -> float | None:
    s = (text or "").strip().upper().replace("Ω", "").replace("OHM", "").replace(" ", "")
    if not s or s in ("NC", "DNP", "NM", "NP"):
        return None
    # e.g. 4K7, 5K1, 10R, 0R
    m_eu = re.match(r"^(\d+)([RKM])(\d+)$", s)
    if m_eu:
        mult = {"R": 1.0, "K": 1e3, "M": 1e6}[m_eu.group(2)]
        return float(f"{m_eu.group(1)}.{m_eu.group(3)}") * mult
    m = re.match(r"^(\d+(?:\.\d+)?)([RKM])?$", s)
    if m:
        val = float(m.group(1))
        unit = m.group(2) or "R"
        mult = {"R": 1.0, "K": 1e3, "M": 1e6}[unit]
        return val * mult
    return None


def parse_capacitance_pf(text: str) -> float | None:
    s = (text or "").strip().upper().replace("Μ", "U").replace("µ", "U").replace(" ", "")
    if not s or s in ("NC", "DNP", "NM", "NP"):
        return None
    m = re.match(r"^(\d+(?:\.\d+)?)(PF|P|NF|N|UF|U|MF|F)$", s)
    if m:
        val = float(m.group(1))
        u = m.group(2)
        if u in ("PF", "P"):
            return val
        if u in ("NF", "N"):
            return val * 1e3
        if u in ("UF", "U"):
            return val * 1e6
        if u == "MF":
            return val * 1e9
        if u == "F":
            return val * 1e12
    return None


def decode_eia_resistor_mpn(mpn: str) -> float | None:
    """Decode common SMD resistor MPNs (UniOhm 0603WAF1002T5E, FOJAN FRC0603F1002TS, Yageo RC0603FR-0710KL)."""
    s = (mpn or "").strip().upper()
    if not s:
        return None
    # Pattern 1: 4-digit EIA code after WAF/W8F/J/F/FRC (e.g. 0603WAF5101T5E -> 510 * 10^1 = 5100)
    m4 = re.search(r"(?:0201|0402|0603|0805|1206)[A-Z]{1,4}(\d{3})(\d)(?:[A-Z]|$)", s)
    if m4:
        sig, exp = int(m4.group(1)), int(m4.group(2))
        if exp <= 6:
            return sig * (10.0 ** exp)
    # Pattern 2: 3-digit EIA after package+tolerance (e.g. 0603WAJ0103T5E)
    m3 = re.search(r"(?:0201|0402|0603|0805|1206)[A-Z]{1,4}0?(\d{2})(\d)(?:T|F|J|K|$)", s)
    if m3:
        sig, exp = int(m3.group(1)), int(m3.group(2))
        if exp <= 6:
            return sig * (10.0 ** exp)
    # Pattern 3: Explicit value inside MPN (e.g. MF1/4W-10K, RC0603FR-074K7L)
    m_exp = re.search(r"[-_](\d+(?:\.\d+)?[RKM]\d*)", s)
    if m_exp:
        return parse_resistance_ohms(m_exp.group(1))
    return None


def decode_eia_cap_mpn(mpn: str) -> float | None:
    """Decode common MLCC MPNs (CL10A105..., CC0603KRX7R9BB104, CGA0603X5R106K..., GRM188R61A106...)."""
    s = (mpn or "").strip().upper()
    if not s:
        return None
    # Samsung CLxxA/B + 3-digit pF code (CL10A105KO8NNNC -> 10 * 10^5 pF = 1uF)
    m_cl = re.search(r"CL\d{2}[A-Z](\d{2})(\d)[A-Z]", s)
    if m_cl:
        return int(m_cl.group(1)) * (10.0 ** int(m_cl.group(2)))
    # Yageo CC0603...104 / Murata GRM...106 / TDK CGA...106 / FH 0603B104...
    m_tail = re.search(r"(?:X7R|X5R|C0G|NP0|BB|B|F)\d?[A-Z]{0,2}(\d{2})(\d)(?:[KMJZF]|$)", s)
    if m_tail:
        exp = int(m_tail.group(2))
        if exp <= 8:
            return int(m_tail.group(1)) * (10.0 ** exp)
    return None


def fmt_ohms(v: float) -> str:
    if v >= 1e6:
        return f"{v / 1e6:g}MΩ"
    if v >= 1e3:
        return f"{v / 1e3:g}kΩ"
    return f"{v:g}Ω"


def fmt_cap(pf: float) -> str:
    if pf >= 1e6:
        return f"{pf / 1e6:g}uF"
    if pf >= 1e3:
        return f"{pf / 1e3:g}nF"
    return f"{pf:g}pF"


def classify_part_for_datasheet(comp: dict[str, Any]) -> tuple[str, list[str]] | None:
    des = (comp.get("designator") or "").strip().upper()
    part = (comp.get("canonicalPart") or comp.get("manufacturerId") or comp.get("name") or comp.get("value") or "").strip()
    fp = (comp.get("footprint") or "").strip()
    blob = f"{des} {part} {fp}"

    # Skip pure passives, test points, mounting holes, generic pin headers
    if re.match(r"^(R|C|L|TP|MH|H|FID|M)\d+", des) and not re.search(r"(POT|NTC|PTC)", blob, re.I):
        return None
    if re.match(r"^(J|P|CN)\d+", des) and not re.search(r"(USB|TYPE-?C|TF|SD|SIM|HDMI|RJ45)", blob, re.I):
        return None
    if re.match(r"^(SW|KEY|K|BTN|S)\d+", des):
        return None

    if RF_MCU_RE.search(blob):
        return (
            "MCU_RF",
            [
                "核对供电电压范围（如 3.0~3.6V）及 Wi-Fi/BLE 发射峰值电流（≥ 500mA）",
                "核对所有 Strapping / Boot 启动配置引脚的默认上拉/下拉电平是否冲突",
                "核对 EN / CHIP_PU / NRST 复位电路是否按手册配齐 RC 延时（如 10kΩ + 0.1~1μF）",
                "核对烧录/调试接口（USB D+/D- 或 UART TX/RX）与 GPIO 非 5V 耐压限制",
                "核对 ADC 输入线性量程（如 ESP32-C3 仅 ~2.5V）及板载天线净空要求",
            ],
        )
    if REGULATOR_RE.search(blob):
        return (
            "POWER_REG",
            [
                "核对封装引脚顺序（如 AMS1117 1=GND/2=OUT/3=IN vs LM317 1=ADJ/2=OUT/3=IN，切忌接反）",
                "核对输入耐压上限 Vin_max、最小压差 Dropout（Vin ≥ Vout + Vdrop）与最大输出电流",
                "核对输入/输出滤波电容容值与 ESR 要求（防止 LDO 自激振荡）",
                "若为可调稳压/DC-DC，按手册公式核算分压电阻 Vout = Vref × (1 + R1/R2) 及电感饱和电流",
            ],
        )
    if LOGIC_LVL_RE.search(blob):
        return (
            "LOGIC_LEVEL",
            [
                "核对 VCC 供电范围及输入高电平阈值 VIH（3.3V 驱动 5V 器件必须选 TTL 阈值如 AHCT/HCT，不可误用 HC/LVC）",
                "核对使能脚 OE# / CE / DIR 有效电平极性（低有效接 GND，高有效接 VCC，绝不可悬空）",
                "核对输出驱动电流与端口是否需要串联阻尼/限流电阻",
            ],
        )
    if ANALOG_ADC_RE.search(blob):
        return (
            "ANALOG_ADC",
            [
                "核对模拟供电 AVDD / 参考电压 VREF 公式与范围（如 HX711: AVDD = VBG×(R1+R2)/R2 < VSUP-0.1V）",
                "核对差分输入滤波、基准旁路电容（如 VBG 脚 0.1μF）及时钟/速率引脚配置（XI/RATE）",
                "核对数字口 DVDD 电平是否与主控 MCU 逻辑电平匹配",
            ],
        )
    if MOSFET_PART_RE.search(blob) or (re.match(r"^Q\d+", des) and not BJT_PART_RE.search(blob)):
        return (
            "MOSFET_BJT",
            [
                "核对 SOT-23/TO-252 等封装的 G/S/D（或 B/E/C）实际引脚编号是否与符号一致",
                "核对 Vgs(th) 与实际 MCU 驱动电压（3.3V GPIO 必须看手册 Vgs=2.5V/3.3V 下的 Rds(on)！）",
                "核对额定电流 Id、漏源耐压 Vds 与导通损耗 I²·Rds(on) 温升，感性负载是否加续流二极管",
            ],
        )
    if BJT_PART_RE.search(blob) or re.match(r"^Q\d+", des):
        return (
            "MOSFET_BJT",
            [
                "核对 NPN vs PNP 极性及封装 B/E/C 引脚顺序（防止 E/C 接反导致 β 暴跌或击穿）",
                "核对基极限流电阻与 Ic/Vceo 额定值",
            ],
        )
    if re.search(r"(USB|TYPE-?C)", blob, re.I):
        return (
            "CONNECTOR_USB",
            [
                "核对 CC1/CC2 各自独立 5.1kΩ 下拉到 GND（不可共用一颗电阻）",
                "核对 VBUS/GND/D+/D- 引脚映射及防过流/TVS 保护器件耐压（VRWM ≥ 5.0V）",
            ],
        )
    if ADDR_LED_RE.search(blob):
        return (
            "ADDR_LED",
            [
                "核对数据输入高电平阈值 VIH（5V 供电 WS2812B 要求 ≥ 0.7×VDD = 3.5V，3.3V MCU 需电平转换）",
                "核对 DIN/DOUT 串联方向、首颗串联 220~470Ω 保护电阻与每颗/每组 100nF 去耦电容",
            ],
        )
    if PROT_DIODE_RE.search(blob) or (re.match(r"^D\d+", des) and not re.search(r"LED", blob, re.I)):
        return (
            "PROTECTION_DIODE",
            [
                "核对正负极性（TVS/续流二极管正常工作时应反向截止：阴极接正电源、阳极接 GND/漏极）",
                "核对 TVS 反向截止电压 VRWM ≥ 正常工作电压上限，肖特基正向电流与反向耐压裕量",
            ],
        )
    if re.match(r"^(U|IC|ANT|X|Y|CARD|TF)\d*", des):
        return (
            "IC_OTHER",
            [
                "核对芯片供电电压、引脚定义与封装引脚编号一一对应",
                "核对使能/复位/模式引脚电平及推荐典型应用电路外围阻容参数",
            ],
        )
    return None


def analyze_schematic(sch: dict[str, Any]) -> dict[str, Any]:
    components = sch.get("components") or []
    nets = sch.get("nets") or {}
    erc = sch.get("erc") or {"total": 0, "items": []}
    annotations = sch.get("annotations") or []

    issues: list[dict[str, Any]] = []
    issue_seq = {"CRITICAL": 0, "WARNING": 0, "INFO": 0}

    def add_issue(
        severity: str,
        category: str,
        title: str,
        detail: str,
        fix: str,
        designator: str = "",
        net: str = "",
        measured: str = "",
        recommended: str = "",
    ):
        issue_seq[severity] += 1
        prefix = {"CRITICAL": "S", "WARNING": "SW", "INFO": "SI"}[severity]
        issues.append(
            {
                "id": f"{prefix}{issue_seq[severity]}",
                "severity": severity,
                "category": category,
                "title": title,
                "designator": designator,
                "net": net,
                "measured": measured,
                "recommended": recommended,
                "detail": detail,
                "fix": fix,
            }
        )

    # Index components and rebuild net-to-component map cleanly
    comp_by_des: dict[str, dict[str, Any]] = {}
    net_pins: dict[str, list[tuple[dict[str, Any], dict[str, Any]]]] = defaultdict(list)
    for c in components:
        des = (c.get("designator") or "").strip()
        if des:
            comp_by_des[des] = c
        for p in c.get("pins") or []:
            n = (p.get("net") or "").strip()
            if n:
                net_pins[n].append((c, p))

    # ---------- CHECK S1: Official JLCEDA Pro Schematic ERC/DRC ----------
    erc_items = erc.get("items") or []
    attr_mismatch_cnt = 0
    for ev in erc_items:
        rule = str(ev.get("rule") or "ERC").upper()
        etype = str(ev.get("type") or "warn").lower()
        enet = str(ev.get("net") or "")
        if rule == "ERC_UNAVAILABLE":
            continue
        if rule == "ATTRMATCHCODE":
            attr_mismatch_cnt += 1
            continue
        sev = "CRITICAL" if etype in ("fatalerror", "error") or rule in ("ONENETNAME", "REPEATREFDES", "OUT-OUT") else "WARNING"
        rule_zh = {
            "CHECKFLOATPIN": "存在悬空引脚（未连线且未放非连接标识 ×）",
            "ONENETNAME": "同一导线网络被赋予了多个不同网络名（疑似误短接）",
            "REPEATREFDES": "器件位号重复",
            "IRRREFDES": "器件位号格式非法",
            "AUTOREFDES": "器件尚未分配位号",
            "OUT-OUT": "两个输出引脚直接短接（可能烧毁 IO 口）",
            "IN-IN": "输入引脚缺少驱动源",
        }.get(rule, f"原理图 ERC 规则 `{rule}` 告警")
        add_issue(
            severity=sev,
            category="SCH_ERC",
            title=f"官方原理图 ERC：{rule_zh}",
            net=enet,
            measured=f"规则 {rule} ({etype})",
            recommended="原理图 ERC 错误清零后再转 PCB",
            detail=f"嘉立创 EDA 原理图检查报出 `{rule}`" + (f"（网络 `{enet}`）" if enet else "") + "。",
            fix="在嘉立创 EDA 原理图界面运行「设计 → 检查 DRC」，双击条目定位修复；刻意不用的悬空脚请放置「非连接标识 (×)」。",
        )
    if attr_mismatch_cnt > 0:
        add_issue(
            severity="INFO",
            category="SCH_ERC",
            title=f"有 {attr_mismatch_cnt} 个器件触发立创标准化属性提示 (ATTRMATCHCODE)",
            measured=f"{attr_mismatch_cnt} 处属性与供应商编号不匹配",
            recommended="投片/SMT 前核对 LCSC 编号与标称值完全一致",
            detail="器件在原理图中手动修改了阻值/容值但保留了旧的供应商编号，导出 BOM 给立创 SMT 时极易贴错料！",
            fix="在嘉立创 EDA 中选中异常器件，右键「更换器件」或执行「器件标准化」，确保 LCSC C 编号与原理图值一致。",
        )

    # ---------- CHECK S2: BOM / MPN / LCSC vs Schematic Value Mismatch ----------
    lcsc_values: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))
    for c in components:
        des = (c.get("designator") or "").strip()
        val = str(c.get("value") or "").strip()
        mpn = str(c.get("manufacturerId") or "").strip()
        lcsc = str(c.get("supplierId") or "").strip().upper()
        if not val or val.startswith("={"):
            continue

        if re.match(r"^R\d+", des, re.I):
            v_ohms = parse_resistance_ohms(val)
            m_ohms = decode_eia_resistor_mpn(mpn)
            if v_ohms is not None and m_ohms is not None and v_ohms > 0 and m_ohms > 0:
                ratio = max(v_ohms, m_ohms) / min(v_ohms, m_ohms)
                if ratio > 1.15:
                    add_issue(
                        severity="CRITICAL",
                        category="BOM_MISMATCH",
                        title=f"电阻 {des} 原理图阻值与型号 MPN 严重不符！",
                        designator=des,
                        measured=f"标称值 {val} vs 型号 {mpn}（实际为 {fmt_ohms(m_ohms)}）",
                        recommended="重新从立创库选择对应阻值器件，避免 SMT 贴错阻值",
                        detail=f"电阻 `{des}` 原理图写的是 `{val}`，但关联制造商编号 `{mpn}` 解码实际为 `{fmt_ohms(m_ohms)}`！这通常是复制电阻后只改了文字没换库导致的，若走 SMT 贴片会直接贴成错误阻值。",
                        fix=f"在原理图中选中 `{des}`，重新关联阻值为 `{val}` 的立创标准器件（同步更新 MPN 与 LCSC 编号）。",
                    )
            if lcsc and v_ohms is not None:
                lcsc_values[lcsc][fmt_ohms(v_ohms)].append(des)

        elif re.match(r"^C\d+", des, re.I):
            v_pf = parse_capacitance_pf(val)
            m_pf = decode_eia_cap_mpn(mpn)
            if v_pf is not None and m_pf is not None and v_pf > 0 and m_pf > 0:
                ratio = max(v_pf, m_pf) / min(v_pf, m_pf)
                if ratio > 1.25:
                    add_issue(
                        severity="CRITICAL",
                        category="BOM_MISMATCH",
                        title=f"电容 {des} 原理图容值与型号 MPN 严重不符！",
                        designator=des,
                        measured=f"标称值 {val} vs 型号 {mpn}（实际为 {fmt_cap(m_pf)}）",
                        recommended="重新关联对应容值的电容型号与 LCSC 编号",
                        detail=f"电容 `{des}` 原理图写的是 `{val}`，但关联型号 `{mpn}` 实际容值为 `{fmt_cap(m_pf)}`！若用于晶振负载或电源滤波，贴错容值会导致不起振或电源震荡。",
                        fix=f"选中 `{des}` 更换为真实容值 `{val}` 且耐压 ≥ 1.5 倍工作电压的电容器件。",
                    )
            if lcsc and v_pf is not None:
                lcsc_values[lcsc][fmt_cap(v_pf)].append(des)

    for lcsc, val_map in lcsc_values.items():
        if len(val_map) > 1:
            summary = "；".join(f"{k}({','.join(ds[:4])}{'...' if len(ds)>4 else ''})" for k, ds in val_map.items())
            add_issue(
                severity="CRITICAL",
                category="BOM_LCSC_CONFLICT",
                title=f"同一立创编号 {lcsc} 被用于 {len(val_map)} 种不同阻容值！",
                measured=summary,
                recommended="每种阻值/容值必须绑定各自唯一的 LCSC 编号",
                detail=f"立创商城编号 `{lcsc}` 同时出现在不同标称值的元件上（{summary}）。立创 SMT 贴片严格按 LCSC 编号上料，所有元件都会被贴成同一种规格！",
                fix=f"逐个核对使用 `{lcsc}` 的元件，为不同阻值/容值分别重新选择对应的立创商城编号。",
            )

    # ---------- CHECK S3: Single-Pin Named Nets (Typo Detector) & Decoupling Presence ----------
    named_nets = [n for n in net_pins.keys() if n and not AUTO_NET_RE.match(n)]
    for net in named_nets:
        conns = net_pins[net]
        if len(conns) == 1:
            comp, pin = conns[0]
            des = comp.get("designator", "")
            # Ignore dedicated test points or single-pin net ties
            if re.match(r"^(TP|P|MH|FID)\d+", des, re.I):
                continue
            # Check fuzzy match against other named nets (typo detector: edit dist 1, or dist 2 for >=8-char names sharing different suffix carefully)
            def is_likely_typo(n1: str, n2: str) -> bool:
                u1, u2 = n1.upper(), n2.upper()
                if u1 == u2 or len(u1) < 3 or len(u2) < 3:
                    return False
                d = levenshtein(u1, u2)
                if d == 1:
                    return True
                if d == 2 and min(len(u1), len(u2)) >= 7:
                    # Avoid flagging distinct functional suffixes sharing a bus prefix (e.g., SPK_GAIN vs SPK_DIN)
                    t1, t2 = u1.split("_")[-1], u2.split("_")[-1]
                    if t1 != t2 and min(len(t1), len(t2)) <= 4 and levenshtein(t1, t2) >= 2:
                        return False
                    return True
                return False

            near = [other for other in named_nets if is_likely_typo(net, other)]
            if near:
                add_issue(
                    severity="CRITICAL",
                    category="NET_TYPO",
                    title=f"疑似网络标签拼写错误：`{net}` 仅连 1 个引脚（与 `{near[0]}` 极相似）",
                    designator=des,
                    net=net,
                    measured=f"仅连接 {des}.{pin.get('number', '')}({pin.get('name', '')})",
                    recommended=f"核对是否应改为 `{near[0]}`",
                    detail=f"命名网络 `{net}` 在整张原理图中只连到了 `{des}` 的第 {pin.get('number', '')} 脚，同时存在高度相似的网络 `{', '.join(near[:3])}`！这极可能是网络标签打错字母导致的隐性断路（DRC 往往不报断线错！）。",
                    fix=f"检查 `{des}` 处的网络标签 `{net}`，若为拼写笔误请更正为 `{near[0]}` 后重新生成网表。",
                )
            else:
                add_issue(
                    severity="WARNING",
                    category="SINGLE_PIN_NET",
                    title=f"悬空网络标签：`{net}` 仅连接 1 个引脚 ({des}.{pin.get('number', '')})",
                    designator=des,
                    net=net,
                    measured=f"仅 1 个连接点 ({des}.{pin.get('number', '')})",
                    recommended="确认另一端是否遗漏同名网络标签或为预留测试点",
                    detail=f"网络 `{net}` 只有 1 个引脚连接，无法形成有效电气通路（除非是跨页连接但另一页漏放了同名网络端口/标签）。",
                    fix=f"在原理图中搜索 `{net}`，补齐对端连接，或确认无用后删除该网络标签并放置非连接标识 ×。",
                )

    # Check whether each IC power rail has at least one bypass cap to GND
    rails_with_cap: set[str] = set()
    for c in components:
        if re.match(r"^C\d+", c.get("designator", ""), re.I):
            p_nets = [(p.get("net") or "").strip() for p in c.get("pins") or []]
            if any(is_gnd(n) for n in p_nets):
                for n in p_nets:
                    if is_power(n):
                        rails_with_cap.add(n)

    checked_ic_rails: set[str] = set()
    for c in components:
        des = (c.get("designator") or "").strip()
        if not re.match(r"^U\d+", des, re.I) or len(c.get("pins") or []) < 4:
            continue
        for p in c.get("pins") or []:
            n = (p.get("net") or "").strip()
            if is_power(n) and n not in rails_with_cap and n not in checked_ic_rails:
                checked_ic_rails.add(n)
                add_issue(
                    severity="WARNING",
                    category="MISSING_DECOUPLING",
                    title=f"芯片供电网络 `{n}` 未检测到去耦/滤波电容",
                    designator=des,
                    net=n,
                    measured=f"{des} 使用 `{n}`，但该网络无对地电容",
                    recommended="每个 IC 电源引脚就近配置 100nF (0.1μF) 陶瓷去耦电容到 GND",
                    detail=f"芯片 `{des}` 接入了电源 `{n}`，但网表中未发现连接在 `{n}` 与 `GND` 之间的滤波电容，芯片工作时极易因电源纹波导致复位或通信异常。",
                    fix=f"在 `{des}` 的 `{n}` 引脚旁并联一颗 100nF (0603/0402 X7R) 陶瓷电容到 GND。",
                )

    # ---------- CHECK S4: Floating Critical Pins without NC Marker ----------
    for c in components:
        des = (c.get("designator") or "").strip()
        if not re.match(r"^(U|USB|Q)\d+", des, re.I):
            continue
        float_crit = []
        for p in c.get("pins") or []:
            pnet = (p.get("net") or "").strip()
            pname = (p.get("name") or "").strip()
            nc = bool(p.get("noConnected", False))
            if not pnet and not nc and CRITICAL_FLOAT_PIN_RE.match(pname):
                float_crit.append(f"Pin{p.get('number', '')}({pname})")
        if float_crit:
            add_issue(
                severity="CRITICAL",
                category="FLOATING_CRITICAL_PIN",
                title=f"器件 {des} 存在关键引脚悬空：{', '.join(float_crit[:4])}",
                designator=des,
                measured=f"未连接且无 NC 标记：{', '.join(float_crit)}",
                recommended="按数据手册将电源/地/使能/复位/配置脚接入确定电平",
                detail=f"器件 `{des}` ({c.get('canonicalPart') or c.get('value')}) 的关键引脚 {', '.join(float_crit)} 当前悬空。CMOS 使能脚或电源脚悬空会导致芯片无法启动、间歇复位或静态功耗暴增！",
                fix=f"查阅 `{c.get('canonicalPart') or des}` 数据手册，将上述引脚正确接到电源、GND 或上/下拉电阻；若手册明确允许悬空，请在原理图放置非连接标识 (×)。",
            )

    # ---------- CHECK S5: USB Type-C CC1 / CC2 Independent 5.1k Pull-down ----------
    for c in components:
        des = (c.get("designator") or "").strip()
        blob = f"{des} {c.get('canonicalPart', '')} {c.get('footprint', '')} {c.get('name', '')}"
        pins = c.get("pins") or []
        cc1_pins = [p for p in pins if re.match(r"^CC1$", str(p.get("name") or "").strip(), re.I)]
        cc2_pins = [p for p in pins if re.match(r"^CC2$", str(p.get("name") or "").strip(), re.I)]
        if not (cc1_pins and cc2_pins) and not re.search(r"TYPE-?C|USB-?C", blob, re.I):
            continue
        if not (cc1_pins and cc2_pins):
            continue
        n1 = (cc1_pins[0].get("net") or "").strip()
        n2 = (cc2_pins[0].get("net") or "").strip()
        if not n1 or not n2:
            add_issue(
                severity="CRITICAL",
                category="TYPEC_CC",
                title=f"Type-C 接口 {des} 的 CC1/CC2 悬空（C-to-C 线无法供电！）",
                designator=des,
                measured=f"CC1={n1 or '悬空'}, CC2={n2 or '悬空'}",
                recommended="CC1 与 CC2 各自独立接一颗 5.1kΩ 下拉电阻到 GND",
                detail=f"Type-C 受电端 `{des}` 未连接 CC1/CC2 下拉电阻。使用普通 USB-A 转 C 线看似能亮，但换用主流 Type-C 转 Type-C 快充线/电脑 C 口时将完全无 5V 输出！",
                fix="为 CC1 和 CC2 分别各接一颗 5.1kΩ (±1%/±5%) 电阻到 GND（共 2 颗电阻）。",
            )
        elif n1 == n2:
            add_issue(
                severity="CRITICAL",
                category="TYPEC_CC",
                title=f"Type-C 接口 {des} 的 CC1 与 CC2 短接共用同一电阻！",
                designator=des,
                net=n1,
                measured=f"CC1 与 CC2 同属网络 `{n1}`",
                recommended="拆分为两个独立网络，各自串一颗 5.1kΩ 电阻到 GND",
                detail=f"`{des}` 把 CC1 和 CC2 直接连在一起共用下拉电阻。在带 E-Marker 芯片的 5A C-to-C 线缆上会破坏 Ra/Rd 识别导致无法输出 5V！",
                fix="断开 CC1 与 CC2 之间的连线，各自独立接一颗 5.1kΩ 电阻到 GND。",
            )
        else:
            # Verify each CC net goes through ~5.1k to GND
            for label, cnet in (("CC1", n1), ("CC2", n2)):
                r_ok = False
                found_vals = []
                for rc, _rp in net_pins.get(cnet, []):
                    if re.match(r"^R\d+", rc.get("designator", ""), re.I):
                        other_nets = [(op.get("net") or "").strip() for op in rc.get("pins") or []]
                        if any(is_gnd(x) for x in other_nets):
                            ohms = parse_resistance_ohms(str(rc.get("value") or ""))
                            found_vals.append(str(rc.get("value") or "?"))
                            if ohms is not None and 4600 <= ohms <= 5600:
                                r_ok = True
                if not r_ok:
                    add_issue(
                        severity="CRITICAL",
                        category="TYPEC_CC",
                        title=f"Type-C {des} 的 {label} 下拉电阻缺失或阻值非 5.1kΩ",
                        designator=des,
                        net=cnet,
                        measured=f"{label} 下拉阻值：{', '.join(found_vals) if found_vals else '未检测到对地电阻'}",
                        recommended="5.1kΩ 电阻接至 GND（USB Type-C Spec Rd 标准值）",
                        detail=f"USB Type-C 规范要求受电端 Rd = 5.1kΩ (±10%)。当前 `{des}` 的 `{label}`（网络 `{cnet}`）未匹配到正确的 5.1kΩ 对地电阻。",
                        fix=f"在 `{des}` 的 `{label}` 引脚与 GND 之间接入一颗 5.1kΩ 电阻。",
                    )

    # ---------- CHECK S6: I2C Pull-ups, LED Series Resistor, MOSFET Gate Pull-down ----------
    # 6a. I2C Pull-ups
    for net in named_nets:
        if not I2C_NET_RE.search(net):
            continue
        has_pullup = False
        for rc, _rp in net_pins.get(net, []):
            if re.match(r"^R\d+", rc.get("designator", ""), re.I):
                other_nets = [(op.get("net") or "").strip() for op in rc.get("pins") or [] if (op.get("net") or "").strip() != net]
                if any(is_power(x) for x in other_nets):
                    ohms = parse_resistance_ohms(str(rc.get("value") or ""))
                    if ohms is None or (1000 <= ohms <= 22000):
                        has_pullup = True
        if not has_pullup:
            add_issue(
                severity="WARNING",
                category="I2C_PULLUP",
                title=f"I2C 总线 `{net}` 未检测到上拉电阻",
                net=net,
                measured="板载未见 2.2kΩ~10kΩ 上拉至 3V3/VCC",
                recommended="SDA/SCL 各加 4.7kΩ 上拉电阻至同电压逻辑电源（若外接模块已自带上拉可忽略）",
                detail=f"I2C 为开漏输出总线，缺少外部上拉电阻时波形上升沿极慢甚至通信彻底失败。若 `{net}` 接的是自带 4.7k~10k 上拉的成品模块（如常见 OLED 屏），可忽略本提示。",
                fix=f"在 `{net}` 与主控同电平电源（通常为 `3V3`）之间补充一颗 4.7kΩ (0603) 上拉电阻。",
            )

    # 6b. 2-pin Indicator LED without current-limiting resistor
    for c in components:
        des = (c.get("designator") or "").strip()
        blob = f"{des} {c.get('canonicalPart', '')} {c.get('footprint', '')} {c.get('name', '')}"
        pins = c.get("pins") or []
        if not (re.match(r"^LED\d+", des, re.I) or (re.match(r"^D\d+", des, re.I) and "LED" in blob.upper())):
            continue
        if len(pins) != 2 or ADDR_LED_RE.search(blob):
            continue
        n0 = (pins[0].get("net") or "").strip()
        n1 = (pins[1].get("net") or "").strip()
        if (is_power(n0) and is_gnd(n1)) or (is_power(n1) and is_gnd(n0)):
            add_issue(
                severity="CRITICAL",
                category="LED_NO_RESISTOR",
                title=f"指示灯 {des} 直接跨接电源与 GND（缺少限流电阻，通电即烧！）",
                designator=des,
                measured=f"引脚直接连接 `{n0}` 与 `{n1}`",
                recommended="串联 330Ω ~ 2kΩ 限流电阻（5V 常用 1kΩ~2kΩ，3.3V 常用 510Ω~1kΩ）",
                detail=f"普通发光二极管正向压降仅 1.8~3.2V，直接跨接在 `{n0}` 与 `{n1}` 之间会产生极大过流，瞬间烧毁 LED 甚至拉垮电源。",
                fix=f"在 `{des}` 回路中串联一颗限流电阻 R = (VCC - Vf) / I_led（如 1kΩ）。",
            )

    # 6c. MOSFET Gate Pull-down check
    for c in components:
        des = (c.get("designator") or "").strip()
        blob = f"{des} {c.get('canonicalPart', '')} {c.get('name', '')} {c.get('value', '')}"
        if not (re.match(r"^Q\d+", des, re.I) and MOSFET_PART_RE.search(blob)):
            continue
        gate_pins = [p for p in c.get("pins") or [] if re.match(r"^(G|GATE|1)$", str(p.get("name") or "").strip(), re.I)]
        if not gate_pins:
            continue
        gnet = (gate_pins[0].get("net") or "").strip()
        if not gnet:
            continue
        # Walk up to 1 series gate resistor to see if a pull-down to GND/VCC exists
        candidate_nets = {gnet}
        for rc, _rp in net_pins.get(gnet, []):
            if re.match(r"^R\d+", rc.get("designator", ""), re.I):
                ohms = parse_resistance_ohms(str(rc.get("value") or ""))
                if ohms is not None and ohms <= 1000:
                    for op in rc.get("pins") or []:
                        if op.get("net"):
                            candidate_nets.add(op["net"].strip())
        has_bias_r = False
        for cn in candidate_nets:
            for rc, _rp in net_pins.get(cn, []):
                if re.match(r"^R\d+", rc.get("designator", ""), re.I):
                    ohms = parse_resistance_ohms(str(rc.get("value") or ""))
                    other_nets = [(op.get("net") or "").strip() for op in rc.get("pins") or []]
                    if (ohms is None or ohms >= 2000) and any(is_gnd(x) or is_power(x) for x in other_nets):
                        has_bias_r = True
        if not has_bias_r:
            add_issue(
                severity="WARNING",
                category="MOSFET_GATE_PULLDOWN",
                title=f"MOSFET {des} 栅极未检测到确定态下拉/上拉电阻",
                designator=des,
                net=gnet,
                measured=f"栅极网络 `{gnet}` 未见 10kΩ~100kΩ 下拉到 GND",
                recommended="NMOS 栅极加 10kΩ~100kΩ 下拉电阻到 GND（PMOS 上拉到源极）",
                detail=f"MCU 上电复位瞬间 GPIO 呈高阻态，若功率 MOSFET `{des}` 栅极无下拉电阻，寄生电容会使管子误导通，导致加热膜/电机上电抽动或误加热！",
                fix=f"在 `{des}` 栅极与 GND 之间并联一颗 10kΩ 电阻（并建议串联 22~100Ω 栅极限流电阻抑制振铃）。",
            )

    # ---------- CHECK S7: Build Key-IC Datasheet Lookup Queue ----------
    grouped_parts: dict[str, dict[str, Any]] = {}
    for c in components:
        cls = classify_part_for_datasheet(c)
        if not cls:
            continue
        category, checklist = cls
        des = (c.get("designator") or "").strip()
        raw_part = (c.get("canonicalPart") or c.get("manufacturerId") or c.get("name") or c.get("value") or des).strip()
        lcsc = (c.get("supplierId") or "").strip().upper()
        fp = (c.get("footprint") or "").strip()
        part = raw_part if (raw_part and not raw_part.startswith("={")) else (lcsc or fp or des)
        mfr = (c.get("manufacturer") or "").strip()
        key = f"{part.upper()}|{lcsc}|{category}"

        pin_summary = [
            {
                "pin": str(p.get("number", "")),
                "name": str(p.get("name", "")),
                "net": str(p.get("net", "")),
                "noConnected": bool(p.get("noConnected", False)),
            }
            for p in (c.get("pins") or [])[:48]
        ]

        if key not in grouped_parts:
            queries = []
            if part and not part.startswith("={"):
                queries.append(f"{part} datasheet pinout application circuit")
            if lcsc:
                queries.append(f"{lcsc} {part} LCSC datasheet".strip())
            grouped_parts[key] = {
                "designators": [des],
                "part": part,
                "lcsc": lcsc,
                "manufacturer": mfr,
                "footprint": fp,
                "category": category,
                "searchQueries": queries,
                "verifyChecklist": checklist,
                "instances": [{"designator": des, "pins": pin_summary}],
            }
        else:
            grouped_parts[key]["designators"].append(des)
            if len(grouped_parts[key]["instances"]) < 3:
                grouped_parts[key]["instances"].append({"designator": des, "pins": pin_summary})

    # Prioritize MCU/RF -> Power Reg -> Logic/Analog -> MOSFET -> USB/Protection -> Others
    cat_rank = {
        "MCU_RF": 0,
        "POWER_REG": 1,
        "ANALOG_ADC": 2,
        "LOGIC_LEVEL": 3,
        "MOSFET_BJT": 4,
        "CONNECTOR_USB": 5,
        "PROTECTION_DIODE": 6,
        "ADDR_LED": 7,
        "IC_OTHER": 8,
    }
    lookup_queue = sorted(grouped_parts.values(), key=lambda x: (cat_rank.get(x["category"], 9), x["designators"][0]))

    crit_n = issue_seq["CRITICAL"]
    warn_n = issue_seq["WARNING"]
    info_n = issue_seq["INFO"]
    score = max(0, min(100, 100 - crit_n * 18 - warn_n * 6 - info_n * 2))

    return {
        "schemaVersion": "1.0",
        "projectName": (sch.get("project") or {}).get("name", "Schematic"),
        "schematicName": (sch.get("schematic") or {}).get("name", "Schematic1"),
        "allSchematics": sch.get("allSchematics") or [],
        "score": score,
        "grade": (
            "PASS (静态预检通过，待完成联网数据手册核验)"
            if crit_n == 0 and warn_n == 0
            else ("REVIEW (有告警待确认，并需联网核验数据手册)" if crit_n == 0 else "BLOCK (发现严重原理图/BOM错误，务必先修正再画PCB！)")
        ),
        "metrics": {
            "component_count": len(components),
            "net_count": len(net_pins),
            "key_ic_count": len(lookup_queue),
            "erc_error_count": int((erc or {}).get("errorCount", 0)),
            "erc_warn_count": int((erc or {}).get("warnCount", 0)),
            "critical_count": crit_n,
            "warning_count": warn_n,
            "info_count": info_n,
        },
        "powerRails": sch.get("powerRails") or [],
        "annotations": [a.get("text", "") for a in annotations[:30] if a.get("text")],
        "issues": issues,
        "datasheetLookupQueue": lookup_queue,
        "datasheetFindings": [],  # Populated by AI after online datasheet verification
    }


def main():
    parser = argparse.ArgumentParser(description="Analyze schematic JSON and build online datasheet lookup queue.")
    parser.add_argument("--input", required=True, help="Path to schematic JSON (from extract_sch.js)")
    parser.add_argument("--output", required=True, help="Path to write sch_audit.json")
    args = parser.parse_args()

    sch = unwrap_sch(load_json_auto(Path(args.input)))
    report = analyze_schematic(sch)

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    m = report["metrics"]
    print(
        f"[OK] Schematic Pre-Check Complete: {report['schematicName']} | Score={report['score']}/100 | "
        f"Comps={m['component_count']} Nets={m['net_count']} KeyICs={m['key_ic_count']} | "
        f"Critical={m['critical_count']} Warning={m['warning_count']} Info={m['info_count']}"
    )


if __name__ == "__main__":
    main()
