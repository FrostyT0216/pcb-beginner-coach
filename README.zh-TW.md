# PCB Beginner Coach — 嘉立創 EDA 新手畫板教學 Skill

<p align="center">
  <a href="./README.md">简体中文</a> ·
  <a href="./README.en.md">English</a> ·
  <a href="./README.ja.md">日本語</a> ·
  <strong>繁體中文</strong> ·
  <a href="./README.ko.md">한국어</a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/JLCEDA_Pro_%7C_EasyEDA_Pro-CLI_v4.1.70+-2563eb?style=for-the-badge" alt="JLCEDA Pro CLI" />
  <img src="https://img.shields.io/badge/Python-3.10+-22c55e?style=for-the-badge&logo=python&logoColor=white" alt="Python" />
  <img src="https://img.shields.io/badge/Agent_Skill-Antigravity-7c3aed?style=for-the-badge" alt="Agent Skill" />
  <img src="https://img.shields.io/badge/License-Attribution_%26_Restricted-dc2626?style=for-the-badge" alt="Custom Attribution License" />
</p>

> **幫助硬體新手跨過「畫完原理圖，不知道 PCB 從哪下手」的第一道門檻。**  
> 透過 **嘉立創 EDA 專業版 / EasyEDA Pro CLI** 直接讀取你的真實原理圖與 PCB 資料，內建 **單檔離線互動式 HTML 教學工作台**（外觀與互動寫在 Skill 範本中，AI 只需產出教學步驟與座標），並嚴格執行 **階段隔離**：**未開始佈局/佈線時只教一步一步擺放元件，畫完走線後才開啟走線體檢與 DRC 優化。**

---

## ✨ 核心功能（三階段嚴格門禁）

| 階段 | 觸發條件 | 新手痛點 | 本 Skill 為你做什麼 |
| :--- | :--- | :--- | :--- |
| **階段 0：原理圖識別 + 聯網查資料手冊檢錯** | 取得原理圖後先行檢查，或直接要求「檢查原理圖有沒有錯」 | 擔心晶片腳位接錯、3.3V/5V 電平不相容、Type-C 漏 CC 電阻、複製阻容只改文字沒換 LCSC 編號導致 SMT 貼錯料 | ① `extract_sch.js` v2.0 多板辨識、解析 `={Manufacturer Part}`/`={Value}`、擷取 NC 標記與即時 ERC<br>② `analyze_sch.py` 揪出 BOM/LCSC 衝突、網路標籤拼字錯誤、關鍵腳位懸空與 Type-C CC 錯誤<br>③ **自動產生關鍵晶片清單並聯網查閱官方 Datasheet**，逐顆核對腳位、耐壓、VIH/VIL 電平、Strapping 與分壓公式 |
| **階段 A：互動式分步佈局與排版教學** | 原理圖無硬傷，且 PCB 尚未走線（`tracks = 0`） | 數十顆零件擠在一起、飛線像蜘蛛網，不知道先擺誰、怎麼排版整齊 | ① 融入真實成熟工程的「左類比·中主控·右功率·下供電」四象限分區與單面正交排版規範<br>② **嚴格只教佈局，絕不提前跳出走線/DRC 報錯**<br>③ 產出 **互動式 HTML 分步佈局私教**（支援一鍵切換檢視階段 0 資料手冊核驗報告） |
| **階段 B：互動式走線體檢與優化** | 已完成走線（`tracks > 0`） | 勉強連完飛線，但不確定有沒有犯大忌（細電源線、遠去耦電容、直角走線、天線區鋪銅、繞遠長線） | ① 一鍵擷取 PCB 幾何（板框、焊盤、走線、過孔、覆銅、禁止區）與即時 DRC<br>② 執行 **升級版 PCB 自動體檢引擎**（80/20 分層走線紀律、公制友善線寬、細腳扇出漸變、電源鋪銅與單雙面板自適應）<br>③ 產出 **互動式 HTML 體檢工作台**：點擊問題卡自動縮放定位病灶，並支援 **初版 ↔ 優化驗收版** 一鍵切換對比 |

---

## 🖼️ 互動式 HTML 實戰範例

以一塊典型的 **ESP32-C3 智慧溫濕度監控節點**（Type-C 供電、保險絲與防反接保護、AMS1117 穩壓、ESP32-C3 無線模組、I2C 感測器排針、MOSFET 功率驅動與 4 顆 M3 定位孔）為例：

### 階段 A：互動式 HTML 7 步法佈局私教（未佈線時僅開啟此模式）

![互動式 HTML 分步佈局教學工作台](./assets/05_interactive_html_layout_coach.png)

靜態高對比暗色佈局圖（**紅=5V主電源**、**橙=3.3V電源**、**綠/青=訊號線**、**灰=GND**）：

![7步法建議佈局與功能分區圖](./assets/01_placement_guide_zones.png)

![純淨版引腳對齊佈局與飛線預檢圖](./assets/02_placement_clean_ratsnest.png)

---

### 階段 B：互動式 HTML 走線體檢與優化對比（佈線完成後開啟）

#### 1. 互動式 HTML 體檢工作台與診斷標註圖

![互動式 HTML 走線體檢工作台](./assets/06_interactive_html_routing_audit.png)

![初版 PCB 體檢問題診斷圖](./assets/03_pcb_beginner_v1_audit.png)

自動揪出天線區未設禁止鋪銅且被走線穿越、電源線僅 `8 mil` 過細、去耦電容 `C3` 距電源腳遠達 `10.2 mm`、`LED_STAT` 繞遠達 `5.16×` 與多餘過孔、90°/銳角走線、懸空線頭（Stub）及缺少 GND 縫合過孔。

#### 2. 整改優化後驗收對比圖

![整改優化後驗收走線圖](./assets/04_pcb_verified_v2_routing.png)

| 核心工程指標 | 整改前（初版 V1） | 整改後（驗收版 V2） | 改善說明 |
| :--- | :---: | :---: | :--- |
| **走線總長度** | `445.0 mm` | **`309.2 mm`** | **縮短 30.5%** |
| **電源線寬（5V / 3.3V）** | `8 mil` / `10 mil` ❌ | **`26~30 mil` / `18~20 mil`** ✅ | 滿足載流與低壓降需求 |
| **去耦電容 `C3` 距離** | `10.2 mm` ❌ | **`≤ 2.5 mm`** ✅ | 緊貼 MCU 電源腳 |
| **天線淨空區** | 漏設禁銅 + 2 線穿越 ❌ | **全層 `ANTENNA_KEEPOUT` + `0 traces`** ✅ | 射頻輻射零遮擋 |
| **嚴重繞遠長線** | `3` 條（最高 `5.16×`）❌ | **`0` 條** ✅ | 引腳對齊最短直連 |
| **GND 縫合過孔** | `1` 顆 ❌ | **`14` 顆** ✅ | 雙面地平面緊密縫合 |

---

## 🚀 安裝與環境需求

- **嘉立創 EDA 專業版 (`lceda-pro`)** 或 **EasyEDA Pro (`easyeda-pro`)** 桌面用戶端 `v4.1.70+`
- **Python 3.10+**（互動式 HTML 僅需標準函式庫即可執行；若額外匯出靜態 PNG 需安裝：`pip install matplotlib numpy pillow`）

```bash
git clone https://github.com/FrostyT0216/pcb-beginner-coach.git ~/.agents/skills/pcb-beginner-coach
```

---

## 📄 授權條款與使用限制（License）

> [!IMPORTANT]
> 本專案採用 **[PCB Beginner Coach Attribution & Restricted-Use License (v1.0)](./LICENSE)**：
> 1. **強制署名（Attribution Required）**：任何使用、修改、衍生作品、教學文章或二次散佈均必須保留版權聲明與完整授權全文，並清楚署名原作者 `FrostyT0216` 及本專案網址。
> 2. **嚴格禁止使用主體**：明確排除 **Anthropic 公司（Anthropic PBC）及其相關產品、服務、模型**，以及**任何仍持有有效／存活 Claude 帳號的個人或組織使用者**對本專案之任何使用、複製、執行、修改、散佈或訓練權限。詳情請見 [LICENSE](./LICENSE)。
