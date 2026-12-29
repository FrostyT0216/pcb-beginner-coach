# PCB Beginner Coach — EasyEDA Pro / JLCEDA Pro용 PCB 입문자 배치·배선 코칭 Skill

<p align="center">
  <a href="./README.md">简体中文</a> ·
  <a href="./README.en.md">English</a> ·
  <a href="./README.ja.md">日本語</a> ·
  <a href="./README.zh-TW.md">繁體中文</a> ·
  <strong>한국어</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/EasyEDA_Pro_%7C_JLCEDA_Pro-CLI_v4.1.70+-2563eb?style=for-the-badge" alt="EasyEDA Pro CLI" />
  <img src="https://img.shields.io/badge/Python-3.10+-22c55e?style=for-the-badge&logo=python&logoColor=white" alt="Python" />
  <img src="https://img.shields.io/badge/Agent_Skill-Antigravity-7c3aed?style=for-the-badge" alt="Agent Skill" />
  <img src="https://img.shields.io/badge/License-Attribution_%26_Restricted-dc2626?style=for-the-badge" alt="Custom Attribution License" />
</p>

> **회로도를 완성한 뒤 "PCB 배치를 어디서부터 시작해야 할지 모르겠는" 하드웨어 입문자를 위한 인터랙티브 코칭 Skill입니다.**  
> **EasyEDA Pro / JLCEDA Pro CLI**로 실제 회로도와 PCB 데이터를 읽어와 **단일 오프라인 인터랙티브 HTML 코칭 워크벤치**를 생성하며(**단계 엄격 분리**: 배치를 시작하기 전에는 **단계별 배치만 교육**하고, 배선을 마친 뒤에만 배선 감사 및 DRC 검사를 실행합니다), 고대비 다크모드 엔지니어링 다이어그램도 지원합니다.

---

## ✨ 핵심 기능 (3단계 엄격 분리)

| 단계 | 실행 조건 | 입문자의 어려움 | 본 Skill이 제공하는 기능 |
| :--- | :--- | :--- | :--- |
| **단계 0: 회로도 심층 인식 & 온라인 데이터시트 검증** | 회로도 로드 시 우선 실행, 또는 회로도 오류 검사 요청 시 | IC 핀 배열 오연결, 3.3V/5V 논리 레벨 불일치, USB-C CC 저항 누락, 부품 복사 후 LCSC 번호 미변경으로 인한 SMT 오장착 우려 | ① `extract_sch.js` v2.0 멀티보드 인식, `={Manufacturer Part}` 해석, NC 마커 및 실시간 ERC 추출<br>② `analyze_sch.py`로 BOM/LCSC 불일치, 넷 이름 오타, 핵심 핀 플로팅, USB-C CC 저항 자동 점검<br>③ **핵심 IC 공식 데이터시트를 온라인 조회하여 핀맵·내압·VIH/VIL·부트 핀·분압 공식을 교차 검증** |
| **단계 A: 인터랙티브 단계별 배치 & 정렬 코칭** | 회로도 검증 통과 후 미배선 PCB (`tracks = 0`) | 부품을 PCB로 불러왔을 때 랫츠네스트가 뒤엉켜 무엇부터 어디에 놓아야 할지 막막함 | ① 실제 검증 보드에서 도출한 4분면 구역 분할·단면 직교 정렬·실크스크린 규범 반영<br>② **배치 교육만 수행 — 미배선 단계에서 불필요한 DRC 오류 경고 없음**<br>③ **인터랙티브 HTML 배치 코치** 생성 (단계 0 데이터시트 검증 리포트 전환 패널 내장) |
| **단계 B: 인터랙티브 배선 진단 & 최적화** | 배선 완료 (`tracks > 0`) | 배선은 끝냈지만 얇은 전원선, 먼 디커플링 커패시터, 90° 직각 배선, 안테나 금지구역 침범 등이 걱정됨 | ① 보드 외곽선·패드·트랙·비아·동박·금지구역 및 실시간 DRC 추출<br>② **실전 튜닝 PCB 자동 감사 엔진** (80/20 레이어 배분·미터법 친화 선폭·파인피치 넥다운·전원 동박 및 단면 보드 자동 인식)<br>③ **인터랙티브 HTML 진단 워크벤치** 생성: 문제 카드 클릭 시 자동 줌인 & **개선 전/후 전환 비교** |

---

## 🖼️ 인터랙티브 HTML 및 실행 예시

**ESP32-C3 스마트 온습도 노드** (USB-C 전원, PTC 퓨즈 + 쇼트키 역전압 보호, AMS1117-3.3 LDO, ESP32-C3 무선 모듈, I2C 센서 헤더, MOSFET 부하 드라이버, M3 마운팅 홀 4개) 기준 예시입니다.

### 단계 A: 인터랙티브 HTML 단계별 배치 코치 (미배선 시 단독 실행)

![인터랙티브 HTML 단계별 배치 코치](./assets/05_interactive_html_layout_coach.png)

정적 다크모드 엔지니어링 다이어그램 (**빨강=5V 주전원**, **주황=3.3V 전원**, **초록/청록=신호**, **회색=GND**):

![7단계 권장 배치 및 기능 구역도](./assets/01_placement_guide_zones.png)

![핀 정렬 배치 및 랫츠네스트 점검도](./assets/02_placement_clean_ratsnest.png)

---

### 단계 B: 인터랙티브 HTML 배선 진단 → 최적화 검증 비교 (배선 완료 후 실행)

#### 1. 인터랙티브 HTML 배선 진단 워크벤치

![인터랙티브 HTML 배선 진단 워크벤치](./assets/06_interactive_html_routing_audit.png)

![초안 PCB 문제 진단 오버레이도](./assets/03_pcb_beginner_v1_audit.png)

안테나 금지구역 미설정 및 배선 관통, `8 mil` 과소 전원선, `10.2 mm` 떨어진 `C3` 디커플링 커패시터, `5.16×` 우회 장거리 배선(`LED_STAT`) 및 과다 비아, 90°/예각 코너, 미연결 스터브(Stub), GND 스티칭 비아 부족 등을 자동으로 검출·표시합니다.

#### 2. 최적화 후 검증 배선도 및 정량 비교

![최적화 후 검증 배선도](./assets/04_pcb_verified_v2_routing.png)

| 핵심 지표 | 개선 전 (초안 V1) | 개선 후 (검증판 V2) | 개선 효과 |
| :--- | :---: | :---: | :--- |
| **총 배선 길이** | `445.0 mm` | **`309.2 mm`** | **30.5% 단축** |
| **전원 선폭 (5V / 3.3V)** | `8 mil` / `10 mil` ❌ | **`26–30 mil` / `18–20 mil`** ✅ | 안전한 전류 용량 및 저전압 강하 |
| **디커플링 `C3` 거리** | `10.2 mm` ❌ | **`≤ 2.5 mm`** ✅ | MCU 전원 핀 밀착 배치 |
| **안테나 금지구역** | 금지구역 누락 + 2선 관통 ❌ | **전층 `ANTENNA_KEEPOUT` + `0 traces`** ✅ | RF 방사 간섭 제거 |
| **심각한 우회 배선** | `3`개 넷 (최대 `5.16×`) ❌ | **`0`개 넷** ✅ | 핀 정렬 최단 직결 |
| **GND 스티칭 비아** | `1`개 ❌ | **`14`개** ✅ | 견고한 양면 접지 귀환 경로 |

---

## 🚀 설치 방법

- **EasyEDA Pro (`easyeda-pro`)** 또는 **JLCEDA Pro (`lceda-pro`)** 데스크톱 클라이언트 `v4.1.70+`
- **Python 3.10+** (인터랙티브 HTML 생성은 표준 라이브러리만 사용하며, 정적 PNG 출력 시에만 필요: `pip install matplotlib numpy pillow`)

```bash
git clone https://github.com/FrostyT0216/pcb-beginner-coach.git ~/.agents/skills/pcb-beginner-coach
```

---

## 📄 라이선스 및 사용 제한

> [!IMPORTANT]
> 본 프로젝트는 **[PCB Beginner Coach Attribution & Restricted-Use License (v1.0)](./LICENSE)**에 따라 배포됩니다:
> 1. **출처 표기 필수 (Attribution Required)**: 사용, 수정, 파생 저작물, 튜토리얼 또는 재배포 시 저작권 표시와 라이선스 전문을 유지하고 원저작자 `FrostyT0216` 및 저장소 주소를 명확히 표기해야 합니다.
> 2. **사용 금지 대상**: **Anthropic사(Anthropic PBC) 및 관련 제품·서비스·AI 모델**, 그리고 **활성(유효/생존) Claude 계정을 보유한 모든 개인 또는 조직 사용자**에게는 본 소프트웨어의 사용, 복제, 실행, 수정, 배포, 학습 등 어떠한 권한도 부여되지 않으며 사용이 엄격히 금지됩니다. 자세한 내용은 [LICENSE](./LICENSE)를 참조하세요.
