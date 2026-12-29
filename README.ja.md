# PCB Beginner Coach — EasyEDA Pro / JLCEDA Pro 向け PCB 初心者レイアウト・配線コーチング Skill

<p align="center">
  <a href="./README.md">简体中文</a> ·
  <a href="./README.en.md">English</a> ·
  <strong>日本語</strong> ·
  <a href="./README.zh-TW.md">繁體中文</a> ·
  <a href="./README.ko.md">한국어</a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/EasyEDA_Pro_%7C_JLCEDA_Pro-CLI_v4.1.70+-2563eb?style=for-the-badge" alt="EasyEDA Pro CLI" />
  <img src="https://img.shields.io/badge/Python-3.10+-22c55e?style=for-the-badge&logo=python&logoColor=white" alt="Python" />
  <img src="https://img.shields.io/badge/Agent_Skill-Antigravity-7c3aed?style=for-the-badge" alt="Agent Skill" />
  <img src="https://img.shields.io/badge/License-Attribution_%26_Restricted-dc2626?style=for-the-badge" alt="Custom Attribution License" />
</p>

> **回路図を書き終えた初心者が「PCB 基板設計で最初の一歩をどう踏み出せばいいか分からない」壁を突破するための対話型コーチング Skill です。**  
> **EasyEDA Pro / JLCEDA Pro CLI** で回路図・PCB データを読み取り、Skill 内蔵の **インタラクティブ HTML コーチング画面（`templates/pcb_coach_interactive.html`）** を自動生成します。**未配線時はステップ別配置ガイドのみを表示し、配線完了後にのみ 10 項目自動診断＆最適化比較を開放する厳格なステージ分離**を採用しています。

---

## ✨ 主な機能（3ステージ厳格分離）

| ステージ | 発動条件 | 初心者の悩み | この Skill が提供すること |
| :--- | :--- | :--- | :--- |
| **ステージ 0：回路図ディープ解析＆データシート照合** | 回路図取得時に先行実行、または回路図チェック依頼時 | ピン番号間違い、3.3V/5V 論理レベル不一致、USB-C CC 抵抗漏れ、部品コピーによる LCSC/MPN 不一致での SMT 誤実装が心配 | ① `extract_sch.js` v2.0 が複数基板の自動識別、`={Manufacturer Part}` 解決、NC フラグ＆リアルタイム ERC を抽出<br>② `analyze_sch.py` が BOM/LCSC 不一致、ネット名タイポ、重要ピン未接続、USB-C CC 抵抗を自動検出<br>③ **主要 IC の公式データシートをオンライン検索し、ピン配置・耐圧・VIH/VIL・起動ピン・分圧式を検証** |
| **ステージ A：対話型ステップ配置ガイド** | 回路図確認後、未配線 PCB（`tracks = 0`） | 部品が一箇所に固まりラッツネスト（飛線）が絡み合っていて、何から置けばよいか分からない | ① 実案件から学んだ 4 象限ゾーニング・片面直交整列・シルク設計則を適用<br>② **配置のみを指導し、未配線時の不要な DRC 警告は一切表示しない**<br>③ **対話型 HTML 配置コーチ** を生成（ステージ 0 データシート検証ドロワー統合対応） |
| **ステージ B：対話型配線診断＆最適化** | 配線完了後（`tracks > 0`） | 一応配線できたが、電源線幅不足・デカップリングコンデンサの遠さ・直角配線・アンテナ禁止領域の違反が心配 | ① 基板外形・パッド・配線・ビア・ベタ・禁止領域およびリアルタイム DRC を抽出<br>② **実戦チューニング済み PCB 自動監査エンジン**（80/20 層配分・メートル系線幅・細ピン扇出・電源ベタ・単層板対応）<br>③ **対話型 HTML 診断ワークベンチ** を生成：課題カードをクリックすると基板上の該当箇所へ自動ズーム＆ **改善前後トグル比較** |

---

## 🖼️ インタラクティブ HTML ＆ ビジュアル解説

**ESP32-C3 スマート温湿度ノード**（USB-C 給電、PTC ヒューズ＋ショットキー逆接保護、AMS1117-3.3 LDO、ESP32-C3 無線モジュール、I2C センサ端子、MOSFET 負荷駆動、M3 固定穴×4）を例とした出力結果です。

### ステージ A：対話型 HTML ステップ配置ガイド（未配線時）

`build_interactive_coach.py` により、未配置トレイから 1 ステップずつ基板へ部品が移動し、配置場所・物理的理由・ショートカット・チェックリストを同時に確認できる単一 HTML を出力します：

![対話型 HTML ステップ配置ガイド](./assets/05_interactive_html_layout_coach.png)

静的エンジニアリング図（7ステップ推奨配置＆クリーン版ラッツネスト図）も出力可能です：

![7ステップ推奨配置＆機能ゾーニング図](./assets/01_placement_guide_zones.png)

![ピン整列配置＆ラッツネスト確認図](./assets/02_placement_clean_ratsnest.png)

---

### ステージ B：対話型 HTML 配線診断 ＆ 改善前後の定量比較（配線完了後）

#### 1. 対話型 HTML 配線診断ワークベンチ

![対話型 HTML 配線診断ワークベンチ](./assets/06_interactive_html_routing_audit.png)

静的診断オーバーレイ図：

![初版 PCB 問題診断オーバーレイ図](./assets/03_pcb_beginner_v1_audit.png)

- **アンテナ禁止領域の違反（赤ハッチ警告）**：RF アンテナ直下に禁止領域が未設定でベタ銅が重なり、さらに `I2C_SCL`/`I2C_SDA` がアンテナ領域を横断。
- **電源パターンの線幅不足（マゼンタ強調）**：`VBUS`/`5V` が `8 mil (0.20 mm)`、`3V3` が `10 mil` と細すぎる状態。
- **デカップリングコンデンサの距離過大（アンバー破線矢印）**：`C3` (100nF) が電源ピンから **`10.2 mm`**、`C1` (10uF) が LDO から **`34.3 mm`** 離れている（推奨 `≤ 3.0 mm`）。
- **大回り長配線・不要な層変更ビア（黄破線強調）**：`LED_STAT` が最短距離の **5.16 倍**（`67.4 mm`）迂回し、不要なビアが 4 個。
- **90° 直角／鋭角コーナー（赤丸）**、**未接続スタブ配線（Stub）**、**GND ステッチングビア不足（1 個のみ）**。

#### 2. 最適化後の検証図と定量ビフォー・アフター

![最適化後の検証配線図](./assets/04_pcb_verified_v2_routing.png)

| 評価指標 | 改善前（初版 V1） | 改善後（検証版 V2） | 改善効果 |
| :--- | :---: | :---: | :--- |
| **総配線長** | `445.0 mm` | **`309.2 mm`** | **30.5% 短縮** |
| **電源線幅（5V / 3.3V）** | `8 mil` / `10 mil` ❌ | **`26–30 mil` / `18–20 mil`** ✅ | 十分な電流容量と低電圧降下 |
| **デカップリング `C3` 距離** | `10.2 mm` ❌ | **`≤ 2.5 mm`** ✅ | 高周波ノイズ抑制ループ最小化 |
| **アンテナ禁止領域** | 禁止区未設定＋2本横断 ❌ | **全層 `ANTENNA_KEEPOUT` ＋ `0 traces`** ✅ | 無線特性への悪影響をゼロに |
| **大回り配線ネット数** | `3` ネット（最大 `5.16×`）❌ | **`0` ネット** ✅ | ピン整列による最短配線 |
| **GND ステッチングビア** | `1` 個 ❌ | **`14` 個** ✅ | 強固なリターンパスと放熱確保 |

---

## 🚀 インストール方法

1. **EasyEDA Pro (`easyeda-pro`)** または **JLCEDA Pro (`lceda-pro`)** デスクトップ版 `v4.1.70+` を用意します。
2. **Python 3.10+**（対話型 HTML 生成は標準ライブラリのみで動作します。静的 PNG も出力する場合のみ以下をインストール）：
   ```bash
   pip install matplotlib numpy pillow
   ```
3. Skill をクローンします：
   ```bash
   git clone https://github.com/FrostyT0216/pcb-beginner-coach.git ~/.agents/skills/pcb-beginner-coach
   ```

---

## 📄 ライセンスと利用制限

> [!IMPORTANT]
> 本プロジェクトは **[PCB Beginner Coach Attribution & Restricted-Use License (v1.0)](./LICENSE)** の下で提供されます：
> 1. **クレジット表記必須（Attribution Required）**：使用・改変・二次配布・記事や動画での紹介時は、著作権表示とライセンス全文を保持し、原作者 `FrostyT0216` および本リポジトリ URL を明記する必要があります。
> 2. **利用禁止対象**：**Anthropic 社（Anthropic PBC）およびその関連製品・サービス・モデル**、ならびに**有効（存続中）な Claude アカウントを保有する個人・組織ユーザー**に対する一切の使用・複製・実行・改変・配布・学習権限を明示的に除外（禁止）します。詳細は [LICENSE](./LICENSE) をご確認ください。
