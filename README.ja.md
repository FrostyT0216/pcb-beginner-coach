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
> **EasyEDA Pro / JLCEDA Pro CLI** を通じて実際の回路図・PCB データを直接読み取り、**機能ブロック配置の順番・物理的な配置理由・配線ミス自動診断・DRC 最適化**を丁寧に解説し、高コントラストなダークモード技術図を自動生成します。

---

## ✨ 主な機能

| ステージ | 初心者の悩み | この Skill が提供すること |
| :--- | :--- | :--- |
| **ステージ A：回路図 → 部品配置ガイド** | 部品が一箇所に固まりラッツネスト（飛線）が絡み合っていて、何から置けばよいか分からない | ① CLI で回路図の部品・ネットリストを自動取得<br>② **7ステップ標準配置手順** と電気・物理的な配置理由を解説<br>③ ネット役割別に色分けされた **ピン整列配置＆飛線チェック図** を生成 |
| **ステージ B：配線完了後の自動診断＆最適化** | 一応配線できたが、電源線幅不足・デカップリングコンデンサの遠さ・直角配線・アンテナ禁止領域の違反が心配 | ① 基板外形・パッド・配線・ビア・ベタ・禁止領域およびリアルタイム DRC を抽出<br>② **10項目の初心者向け自動ルール監査** を実行<br>③ **問題診断オーバーレイ図** と **最適化前後の定量比較図** を生成 |

---

## 🖼️ 実行例とビジュアル解説

**ESP32-C3 スマート温湿度ノード**（USB-C 給電、PTC ヒューズ＋ショットキー逆接保護、AMS1117-3.3 LDO、ESP32-C3 無線モジュール、I2C センサ端子、MOSFET 負荷駆動、M3 固定穴×4）を例とした出力結果です。

### ステージ A：7 ステップ推奨配置＆ラッツネスト確認図

**①基板外形・固定穴 → ②外部コネクタ → ③メイン MCU ＆アンテナ禁止領域 → ④デカップリングコンデンサ・リセット回路 → ⑤電源保護＆レギュレータ → ⑥弱信号／大電流ゾーニング → ⑦飛線の回転微調整** の順に、配置理由付きでガイド図を生成します。

![7ステップ推奨配置＆機能ゾーニング図](./assets/01_placement_guide_zones.png)

ネット別カラー（**赤=5V主電源**、**橙=3.3V電源**、**緑/水色=信号線**、**灰=GND**）によるクリーン版ラッツネスト確認図：

![ピン整列配置＆ラッツネスト確認図](./assets/02_placement_clean_ratsnest.png)

---

### ステージ B：初版 PCB の自動診断 → 改善後の定量比較

#### 1. 初版 PCB 問題診断オーバーレイ図

`analyze_pcb.py` が検出した初心者特有のミスを、ダークモード基板図上に直接ハイライト表示します：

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
2. Python 3.10+ と必要ライブラリをインストールします：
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
