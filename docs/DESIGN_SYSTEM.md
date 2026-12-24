# HackNyang Admin Design System (HADS) v1.0.0

HackNyang Admin Center 제품군(LAC, FAC Aegis 등)이 **같은 디자인 언어**를 쓰기 위한 공통 규칙이다.
LAC v1.1 의 Juice-1 디자인 작업(2026-12-12)에서 나왔고, **외부 디자인 도구 없이** 재사용하도록 모든 것을 이 저장소 안에 파일로 보존했다.

> 이 문서는 LAC 의 현재 구현과 일치하게 쓰였다. LAC 가 아닌 제품에 대한 내용(§3 브랜드 파일, §7 새 제품 시작)은 **규칙과 템플릿**이며, 해당 제품의 공식 색·마스코트는 아직 받지 않았으므로 **채우지 않았다**.

## 0. 파일 지도

> **2026-12-25 부터** LAC 의 화면은 이 HADS 1.0.0 을 이어받은 공통 기반 **HSF 1.3.0**(`lac/static/hsf/`, 고치지 않는 배포본)의 토큰, 틀, 게이지로 그린다. HADS 의 토큰 이름과 값은 HSF 에 그대로 들어 있다.
> `lac/static/hn/` 은 이식 패키지(§10)의 원본으로 남고, 화면이 직접 받는 것은 브랜드 파일(`brands/lac.css`)뿐이다. 디자인별 설명과 결정 기록: [DESIGNS.md](DESIGNS.md).

| 무엇 | 어디 | 역할 |
|---|---|---|
| 공통 토큰 | `lac/static/hn/hn-tokens.css` | 색·글꼴·간격·모서리·크기·모션의 `--hn-*` 변수 (라이트/다크). **제품 색·마스코트 없음** |
| 브랜드 파일 (LAC) | `lac/static/hn/brands/lac.css` | LAC 의 포인트색(에메랄드) 5개 슬롯 |
| 브랜드 템플릿 | `lac/static/hn/brands/_template.css` | 다른 제품이 복사해 채우는 빈 브랜드 파일 (중립 잉크) |
| 참조 컴포넌트 | `lac/static/hn/hn-components.css` | `.hn-*` 클래스: 셸, 버튼, 패널, 지표 타일, 표, 파일 탐색기, 탭, 편집기, 상태 칩. LAC 는 로드하지 않음 |
| 게이지 | `lac/static/hn/hn-gauge.css` + `hn-gauge.js` | 원형 사용률 게이지(76 px) + **정상/주의/위험 판단 규칙**(`usageState`, `sustained`). LAC 는 HSF 에 들어 있는 같은 것을 쓴다 (한도가 같은지 `tests/test_designs.py` 가 비교) |
| LAC 화면 디자인 | `lac/static/css/designs.css`, `orbit.css`, `skin-*.css` | 디자인별 컴포넌트와 Orbit. LAC 전용이며 [DESIGNS.md](DESIGNS.md) 에 설명. 이식 패키지에는 넣지 않음 |
| 테마 스위치 | `lac/static/hn/hn-theme.js` | 라이트/다크 전환·저장·접근성 라벨 (일반 스크립트). LAC 는 자체 버튼을 쓰고 같은 `data-theme` 규칙만 공유 |
| 참조 화면 | `docs/design-system/reference/dashboard.html`, `files.html` | 위 CSS/JS 만으로 만든 정적 페이지 (브라우저에서 바로 열기, 헤더 테마 스위치·브랜드 전환 버튼) |
| **이식 패키지** | `packages/hacknyang-design-system/` | 위 공통 파일만 뽑아 낸 독립형 묶음 (§10). `scripts/build_design_package.py` 로 **생성** — 손으로 고치지 않음 |
| LAC 구현 | `lac/static/css/app.css` | LAC 의 옛 클래스명(`.card`, `.btn`, `.nav`…)을 HADS 토큰에 연결해 구현. 토큰 블록은 `--hn-*` 의 별칭만 둔다 |
| 로드 순서 | `index.html` | `hsf/dist/hn-boot.js` → `hsf/dist/hn-foundation.css` → `hn/brands/lac.css` → `app.css` → `designs.css` (→ 고른 디자인의 파일) |

## 1. 출처와 원칙

* 방향: Juice-1 시안 **B** (사용자 선택). A(보라 포인트·면 채운 차트)는 채택하지 않았다.
* Juice HTML 은 **시각 참조**였다. 앱에 덮어쓰지 않았고, 기존 FastAPI + 바닐라 JS 구조와 기능·실데이터·공식 마스코트를 유지한 채 토큰과 컴포넌트 규칙만 옮겼다 (지시서 §6.3 이 Skill 의 "그대로 사용" 규칙보다 우선).
* **Juice 에서 의도적으로 바꾼 것** (읽기 편의·기능 보존): 보조 글자색을 한 단계 진하게(Juice `#6e6b76`/`#7b7882` → `#5f5c67`/`#66636e`, 모든 바탕에서 ≥ 4.35:1), 상태 글자색은 텍스트용 진한 색과 점·링용 Juice 색(`--hn-ok-dot` 등)을 분리, Google Fonts → 벤더링한 Pretendard/JetBrains Mono (CSP·오프라인), 서비스 표 대신 기존 행 목록 유지(좁은 화면), 가짜 숫자·가짜 mascot 없음.
* 장식 없음: 그라데이션·글로우·반복 애니메이션·진입 애니메이션 없음. 그림자는 헤어라인 수준. 모션은 hover/focus 상태 전환(120–160 ms)뿐이고 `prefers-reduced-motion` 을 따른다.
* 가볍게: 프레임워크·빌드 단계·외부 호스트 없음. CSS 는 토큰 6.3 KB + LAC 브랜드 0.9 KB + app.css 증감 약 +0.5 KB, JS 는 app.js +0.24 KB·dashboard.js +0.35 KB (gzip 미측정, 서버가 압축하지 않음).

## 2. 토큰

모든 값은 CSS 변수다. **컴포넌트에 색 리터럴을 쓰지 않는다.** 전체 값은 `hn-tokens.css`.

| 그룹 | 토큰 | 라이트 | 용도 |
|---|---|---|---|
| 바탕 | `--hn-bg-page` | `#e9e8ec` | 내용 영역 뒤 |
| | `--hn-bg-side` / `--hn-bg-bar` | `#f0eef0` / `#f0eef1` | 사이드바 / 상단·하단 바 |
| | `--hn-bg-panel` | `#f7f6f9` | 패널·카드 |
| | `--hn-bg-head` | `#f0eef2` | 패널 머리, 표 머리, 위치 레일, 눌린 영역 |
| | `--hn-bg-surface` | `#ffffff` | 입력, 밝은 버튼, 메뉴, 대화상자 (흰색은 컨트롤 전용) |
| | `--hn-bg-hover/-muted/-active/-select` | `#eeedf1/#e7e6eb/#dedde2/#ebe9f0` | hover / 트랙 / 활성 메뉴 / 선택 행 |
| 글자 | `--hn-text` `--hn-ink` | `#17171a` | 본문, 주 버튼 |
| | `--hn-text-2` / `--hn-text-3` | `#5f5c67` / `#66636e` | 보조 / 약한 글자 (모두 ≥ 4.35:1) |
| | `--hn-text-nav` | `#3a3840` | 비활성 메뉴 (≥ 10:1) |
| 선 | `--hn-line` / `-strong` / `-soft` | `#dedde2` / `#cfcfd6` / `#e6e5ea` | 경계 |
| 상태 | `--hn-ok/-warn/-err` (+`-soft`, `-ring`) | `#15803d / #b45309 / #cf1f1f` | **글자**용 (≥ 4.5:1) |
| | `--hn-ok-dot/-warn-dot/-err-dot` | `#3fb68b / #e8a23a / #e5484d` | 점·링·아이콘용 Juice 색 |
| 차트 | `--hn-chart-1/-2/-3/-4` | `#635bdc / #1fa8c2 / #e8a23a / #e5484d` | 1 = CPU·수신, 2 = 메모리·송신 |
| 코드 | `--hn-code-*` | 양쪽 테마 모두 어두움 | 명령·터미널 |
| 브랜드 | `--hn-brand`, `-strong`, `-soft`, `-text`, `-ring` | 제품 파일이 정함 | §3 |
| 글꼴 | `--hn-font-sans` / `-mono` | Pretendard Variable / JetBrains Mono | 경로·명령·권한·숫자 칩은 mono |
| 글자 크기 | `--hn-fs-2xs … 2xl` | 11 / 12 / 12.5 / 13.5 / 14.5 / 22 / 26 px | 본문 13.5, 페이지 제목 22, 큰 숫자 26 |
| 간격 | `--hn-sp-1…6` | 4·8·12·16·20·24 px | 4 px 리듬 |
| 모서리 | `--hn-r-chip/btn/panel/dialog` | 4 / 6 / 10 / 12 px | |
| 크기 | `--hn-h-control` `-sm` `-nav` | 32 / 28 / 30 px | 컨트롤 높이 |
| 레이아웃 | `--hn-w-sidebar` `--hn-h-topbar` `--hn-h-statusbar` | 236 / 52 / 36 px | |

다크 테마는 같은 이름에 다른 값(`[data-theme="dark"]`)이다. 테마는 `<html data-theme>` 로 바꾼다.

## 3. 제품 브랜드 분리 (마스코트·포인트색)

* 토큰 파일에는 **제품 색도 마스코트도 없다.** 제품은 `brands/<product>.css` 하나로 `--hn-brand*` 5개 슬롯만 채운다.
* 포인트색 사용처는 **정해져 있다**: 워드마크 강조, 포커스 링, 활성 메뉴 아이콘, 링크, 정렬 화살표, 분할선 hover, 선택된 탭 아이콘. 그 밖(버튼 배경, 카드 배경, 차트)에는 쓰지 않는다 — 주 버튼은 잉크(`--hn-ink`).
* **상태 색은 브랜드로 바꾸지 않는다.** 성공/경고/오류는 모든 제품에서 `--hn-ok/-warn/-err`. 그래서 "초록 = 정상"이 제품마다 달라지지 않는다.
* `--hn-brand-text` 는 `--hn-bg-panel`, `--hn-bg-surface` 위에서 **4.5:1 이상**이어야 한다 (LAC 의 `#047857` 은 5.09 / 5.48).
* 마스코트는 제품의 **공식 이미지를 잘라서만** 쓴다 (LAC: `docs/brand/PROVENANCE.md` 의 Prompt). 다시 그리거나 생성하지 않는다. 공식 이미지가 오기 전에는 `.hn-mascot.placeholder` (잉크 정사각형)를 쓴다.
* LAC = 에메랄드 + Prompt. FAC Aegis 등: **미정 — 사용자가 공식 값을 줄 때까지 `_template.css` 의 중립값을 그대로 둔다.** 색을 추정해서 넣지 않는다.

## 4. 레이아웃 규칙

```
┌ 사이드바 236 ┬ 상단 바 52  (대상 칩 · 이동 경로 · … · ☾/☀ 테마 · 권한 헬퍼 · 활동 · 언어)
│ 브랜드(마스코트 36) ├ 내용  padding 20/24, max-width 1480, 패널 간격 16
│ 서버 카드     │   (대시보드) 서버 카드 히어로(마스코트 72 · h1 28 · 빠른 작업 3열)
│ 검색 Ctrl K   │   페이지 머리(eyebrow · h1 22 · 설명 14) → 지표 타일 4열 → 패널들
│ 메뉴 그룹     └ 하단 바 36  (마지막 명령 · exit 칩 · 계정@호스트)
└ 사용자·로그아웃
```

* **프레임 셸**: 사이드바(캔버스색) 옆에 둥근 모서리·헤어라인·얕은 그림자의 내용 프레임(상단 바 / 내용 / 하단 바). v1.0.1 의 구조를 유지한다 — 최종 개선에서 Juice 의 "평평한 셸"은 **채택하지 않고** 기존 구조를 복원했다(정보 계층 보호). 프레임 안에 또 카드 프레임을 겹치지 않는다.
* **대상 칩**: 어두운 mono 호스트 배지 + 라벨. 모든 페이지 상단에 "지금 이 화면이 어느 서버인가"를 고정한다. 원격 대상은 칩 테두리·아이콘이 달라진다.
* **하단 바 exit 칩**: 마지막 작업이 *실제 명령*이고 종료 코드가 있을 때만 `exit N` 을 보인다 (내부 API 단계·미실행 작업에는 숨김). 가짜 값 금지.
* **사용률 타일(CPU·메모리·디스크)**: 왼쪽 라벨 + **상태 글자(정상/주의/위험) + 점** + 보조 한 줄, 오른쪽 **76 px 링**(중앙에 실제 %를 큰 숫자 22 px), 아래 mono 한 줄(부하·사용량·**여유 공간**). 링은 현재 값만큼 채워지고 색은 상태색. 타일 테두리도 주의/위험에서 상태색으로 바뀐다.
* **네트워크 타일**: 링크 최대 대역폭을 모르므로 **% 를 만들지 않는다.** 실시간 ↓/↑ 처리량 + 작은 스파크라인(면 채우기 없음)만.
* 반응형: ≤ 1280 px 주+보조 열이 한 열로(`minmax(0, 1fr)` — 캔버스 때문에 열이 넓어지지 않게), ≤ 1180 px 지표 2열, ≤ 860 px 사이드바 숨김(LAC 는 햄버거), ≤ 640 px 1열. 가로 넘침 0 이 기준.

## 5. 컴포넌트 규칙

| 컴포넌트 | 규칙 |
|---|---|
| 버튼 | 높이 32(작게 28), 모서리 6, 밝은 버튼 = 흰 바탕 + 헤어라인, **주 버튼 = 잉크**, 위험 = 오류색 글자·테두리, 아이콘 전용도 32 px (눈에 보이는 경계) |
| 패널 | `--hn-bg-panel` 바탕, `--hn-bg-head` 머리 + 아래 헤어라인, 제목 14.5 / 650 |
| 표 | 머리 sticky + 머리색, 행 hover, **선택 행 = 선택색 + 왼쪽 3 px 잉크 막대** (색만으로 구분하지 않음), 숫자 열 우측 정렬·tabular, 푸터 = 개수·선택 경로 |
| 파일 탐색기 | 경로바(위로·홈·경로 입력/브레드크럼·새 폴더/새 파일) → 보조바(대상 칩·필터·숨김 파일) → 위치 레일 + 표 → 푸터. 이름·경로·권한·소유자는 mono. 열 우선순위: 이름·권한·소유자 유지, 수정 시각 → 그룹 → 크기 순으로 숨김, 좁으면 위치 레일은 아이콘만 |
| 권한 표기 | `-rw-r-----` (mono 13) + 8진수 칩 `0640` (mono 12, 헤어라인 칩) |
| 칩·배지 | 모서리 4, 상태 배지 = 연한 바탕 + 같은 계열 테두리 + 진한 글자. 사실 칩(`student:student`, `UTF-8`, `sha256 …`)은 mono 헤어라인 칩 |
| 탭 | 밑줄 2 px 잉크, 선택은 650, 수정됨 = 주황 점 |
| 편집기 | 흰 바탕, 거터는 패널색, 줄 21 px, 푸터에 줄·열·언어·EOL·인코딩 |
| 상태 점검 행 | 아이콘 + 라벨 + 오른쪽 **실측값 칩**(`28%`, `max 78%`, `0`) — 측정하지 않은 값은 칩을 만들지 않는다 |
| 서비스 행 | mono 이름 + `active · enabled · 설명` + **글자 버튼**(재시작/중지). 아이콘만 있는 투명 버튼은 쓰지 않는다 |
| 포커스 | 2 px 브랜드색 링, 모든 컨트롤에서 보인다 |

### 5.1 사용률 상태 규칙 (`hn-gauge.js` — 링·상태 글자·상태 점검 행이 모두 같은 규칙)

| 상태 | 조건 (사용한 비율) | 표시 |
|---|---|---|
| 정상 | < 75 % | 초록 링 + "정상" |
| 주의 | 75 % ≤ 값 < 90 % | 주황 링 + "주의", 타일 테두리 주황 |
| 위험 | ≥ 90 % | 빨강 링 + "위험", 타일 테두리 빨강 |
| 데이터 없음 | 값이 숫자가 아님 | 회색 + "데이터 없음", 빈 링 |

* **기준의 출처**: LAC 에 이미 있던 값 — 옛 링의 `warn ≥ 75`, `err ≥ 90`. 상태 점검 행은 "90 % 미만" 문구인데 코드가 `<= 90` 이어서 정확히 90 % 가 통과하던 불일치를 `≥ 90 = 위험` 으로 바로잡았다(값 90 → 문구와 일치).
* **CPU 는 순간값이 아니다**: 상태는 최근 **15개 표본(2초 간격 = 30초) 평균**으로 판단하고, 링은 현재 값만큼 채운다. 실측: 두 코어를 약 46초 태웠을 때 현재값 100 % 인 구간에도 평균 22→68 % 동안 "정상", 평균 80 % 에서 "주의"(약 24초), 91 % 에서 "위험"(약 28초). 짧은 급등 한 번은 상태를 바꾸지 않는다(단위 테스트: 14×10 % + 99 % → 정상).
* **메모리** = (MemTotal − MemAvailable) / MemTotal. **디스크** = `df` 의 사용 비율, 아래 줄에 "전체 38.6 GB 중 17.7 GB 남음"처럼 **여유 공간을 따로 글자로** 적어 사용/여유를 혼동하지 않게 한다. 읽기 전용 파일시스템(squashfs 등)은 점검 행에서 제외.
* 색만으로 전달하지 않는다: 링 옆 상태 글자, 링 `role="meter"` + `aria-valuenow` + `aria-valuetext="62% — 정상"`, 타일의 `title` 에 임계치.
* 링 채움 = `stroke-dashoffset = 2πr·(1 − 비율)` — 브라우저에서 DOM 값과 `/api/dashboard` 값 일치를 확인했다.
* 차트: 면 채우기·그라데이션 없음, 선 2 px, CPU/메모리(보라/청록)·수신/송신 구분, **시간축 `-5m … 현재`**, 범례, 설명 "최근 5분 · 2초 간격", 단위(`%`, B/s) 유지. 차트 라이브러리 없음.

### 5.2 테마 스위치

* 위치: **모든 화면 공통 상단 바 오른쪽, 권한 헬퍼 상태 배지의 왼쪽**. 라이트 = 달, 다크 = 해 (누르면 바뀔 모드). 툴팁과 `aria-label` 은 같은 문구이며 누르면 일어날 일을 말한다. 키보드(Enter) 가능, 390 px 에서도 보인다. 바로 옆 팔레트 버튼은 화면 디자인 선택이다([DESIGNS.md](DESIGNS.md)).
* 저장: 기존 방식 그대로 `localStorage['lac.theme']`. 설정 페이지의 라이트/다크 선택과 **양방향 동기화**(`lac:theme` 이벤트): 헤더에서 바꾸면 열려 있는 설정의 선택이 따라가고, 설정에서 바꾸면 헤더 아이콘·툴팁이 바뀐다.
* 사이드바 하단의 옛 테마 버튼은 **제거**했다: 상단 바가 모든 화면·모바일에 항상 보여 접근성이 같거나 낫고, 두 곳에 두면 상태가 어긋날 여지가 생기기 때문. (로그인 화면 하단 버튼은 유지 — 상단 바가 없다.)

## 6. LAC 클래스 ↔ HADS 클래스

LAC 는 안정성을 위해 자신의 클래스명을 유지하고 토큰만 공유한다. 다른 제품은 `hn-components.css` 를 그대로 쓰거나 아래 표대로 옮긴다.

| LAC (`app.css`) | HADS (`hn-components.css`) |
|---|---|
| `.app` `.sidebar` `.frame` `.topbar` `.main` `.statusbar` | `.hn-shell` `.hn-side` `.hn-frame` `.hn-topbar` `.hn-main` `.hn-statusbar` |
| `.host-card` `.search-trigger` `.nav a.active` | `.hn-server-card` `.hn-search` `.hn-nav a[aria-current]` |
| `.tgt-chip` | `.hn-target` |
| `.page-head` `.eyebrow` `h1` | `.hn-page-head` `.hn-eyebrow` `.hn-h1` |
| `.btn` `.btn.primary` `.btn.sm` `.btn.icon` `.seg` | `.hn-btn` `.hn-btn.primary` `.sm` `.icon` `.hn-seg` |
| `.card` `.card-head` | `.hn-panel` `.hn-panel-head` |
| `.gauge-tile` + `gauge()` | `.hn-metric` + `.hn-gauge` (`hn-gauge.css/js`) |
| `.dash-hero` `.quick` | `.hn-hero` (`.actions`) |
| `.theme-btn` | `.hn-theme-btn` + `data-hn-theme-toggle` (`hn-theme.js`) |
| `.badge` `.dot` `.mono-chip` `.chip` | `.hn-badge` `.hn-dot` `.hn-chip` |
| `table.t` `.ex-table` `.table-foot` | `.hn-table` `.hn-table-foot` |
| `.explorer` `.pathbar` `.crumbs` `.places` `.fname` `.perm` `.oct` | `.hn-explorer` `.hn-pathbar` `.hn-crumbs` `.hn-places` `.hn-fname` `.hn-perm` `.hn-oct` |
| `.tabs` `.ws-pane` | `.hn-tabs` `.hn-panel` |
| `.svc-row` `.health-item` | `.hn-row` |
| `.badge.prov.prov-*` (데이터 출처 칩: 점선 = 설정·기록, 실선 = 지금 관찰) | `.hn-prov.config/loaded/history/runtime/probe` |
| `.tabs.svc-tabs` (좁은 화면에서 줄바꿈) | `.hn-tabs.wrap` |
| `.card.stack-table` (860px 이하에서 행을 블록으로) | `.hn-table.stack` (셀에 `data-label`) |

## 7. 새 제품(FAC Aegis 등) 시작 순서

1. `lac/static/hn/` 의 `hn-tokens.css`, `hn-components.css`, `brands/_template.css` 를 새 제품의 `static/hn/` 로 **복사**한다 (한 폴더, 수정하지 않음).
2. `brands/_template.css` → `brands/<product>.css` 로 복사하고 **공식 포인트색 5값만** 채운다. 값이 없으면 채우지 않는다 (§3).
3. HTML: `hn-tokens.css` → `brands/<product>.css` → `hn-components.css` 순으로 링크, `<body class="hn">`, `@font-face`(Pretendard, JetBrains Mono — LAC 의 `static/vendor/fonts/` 파일을 같이 복사) 선언.
4. 화면은 `docs/design-system/reference/*.html` 에서 필요한 블록을 복사한다. 같은 정보 구조(대상 칩, 마지막 명령 + exit, 선택 경로 푸터)를 유지한다.
5. 마스코트는 공식 이미지를 잘라 `.hn-mascot` 에 넣는다 (그 전에는 `.placeholder`). 독립형 패키지로 옮길 때는 §10.
6. 확인: 라이트·다크, 1366×768 @100/110 %, 390 px 에서 가로 넘침 0, 텍스트 대비(§8), 키보드 포커스 링.

## 8. 접근성·가독성 기준 (LAC 에서 실측한 값)

| 항목 | 기준 | LAC v1.1 |
|---|---|---|
| 본문 글자 | ≥ 13.5 px (표 셀 13~13.5, 표 머리·캡션 12) | 충족 (12 px 미만 텍스트는 정렬 화살표 10 px 뿐 — 기존 v1.0.1 동일) |
| 대비 | 본문 ≥ 7, 보조 ≥ 4.5, 상태 글자 ≥ 4.5 | 본문 16.6~17.9, 보조 5.1~5.7, 비활성 메뉴 10.0, 상태 글자 4.7~5.0 (오류 `#cf1f1f` 는 Juice 의 `#e5484d`·LAC 옛 `#dc2626` 보다 진하게 조정 — 패널 위 4.49 로 기준 미달이었음) |
| 색만으로 구분 금지 | 상태는 점 + 글자, 선택 행은 색 + 3 px 막대 | 충족 |
| 클릭 영역 | 컨트롤 ≥ 28 px, 아이콘 버튼 32 px | 충족 |
| 모션 | 반복·진입 애니메이션 없음, reduced-motion 지원 | 충족 |

## 9. 유지·변경 규칙

* 값을 바꾸려면 `hn-tokens.css` 만 고친다 (LAC 는 별칭이라 자동 반영). LAC `app.css` 에 색 리터럴을 새로 넣지 않는다 (코드 영역·편집기 구문 색 제외).
* 새 토큰은 `--hn-*` 로 추가하고 이 문서 §2 에 적는다. 브랜드 슬롯은 5개에서 늘리지 않는다.
* LAC 의 `lac/` 를 바꾸면 Trust Center 가 "평가 이후 코드 변경" 으로 표시한다 (README 의 보안 평가 안내 참고). 이 디자인 작업은 `lac/core` 를 바꾸지 않았으므로 **root 헬퍼 재설치는 필요 없다**.
* 새 화면은 §4–5 규칙과 참조 화면으로 직접 만든다. 외부 디자인 도구를 다시 호출할 필요가 없다.

## 10. 독립형 이식 패키지 `hacknyang-design-system`

`packages/hacknyang-design-system/` (v1.0.0) — 새 제품이 **LAC 의 Python·API 없이** 공통 디자인만 가져가기 위한 묶음. 새 GitHub 저장소를 만들거나 공개하지 않았고, 로컬 파일과 문서뿐이다.

```
packages/hacknyang-design-system/
  VERSION  SHA256SUMS            (생성)
  css/  hn-tokens.css  hn-components.css  hn-gauge.css  hn-fonts.css  brands/_template.css  brands/lac.css(예시)
  js/   hn-gauge.js  hn-theme.js
  examples/  dashboard.html  files.html     (중립 브랜드 + 빈 마스코트, 샘플 데이터)
  README.md  INTEGRATION.md  LICENSES.md  fonts/README.md   (손으로 쓴 문서)
```

* **생성 원칙**: 파일은 LAC 가 실제로 실행하는 `lac/static/hn/` 에서 `python3 scripts/build_design_package.py` 가 복사·변환한다(`--check` 는 어긋남 검사, `--tarball` 은 글꼴 포함 `dist/*.tar.gz` + `.sha256`; `dist/` 는 git 무시). `tests/test_design_package.py` 가 동기화·제품 중립성(LAC 경로/API/마스코트 없음)·공통 CSS 의 색 리터럴 금지·브랜드 파일이 상태색을 덮지 않음·상태 규칙 경계값을 검사한다.
* **포함하지 않는 것**: Prompt 마스코트(LAC 공식 자산), LAC 의 Python/API, 제품별 화면. 글꼴 파일은 git 에 중복 저장하지 않고 tarball 에만 넣는다.
* **옮기는 절차**(요약, 전체는 패키지의 `INTEGRATION.md`): 아카이브 해시 확인 → 새 폴더에 풀기 → `examples/*.html` 을 `file://` 로 열어 확인 → 필요한 `css/ js/ fonts/` 만 대상 프로젝트로 복사 → 토큰만 먼저 연결(기존 클래스는 별칭으로) → 새 화면부터 `.hn-*` 사용 → 제품 브랜드 파일은 **소유자가 준 공식 값만**.
* **실제 확인한 것**: tarball 을 저장소 밖 빈 폴더에 풀어 두 예시를 `file://` 로 열었을 때 요청 실패 0, JS 오류 0, 글꼴 3개 로드, 가로 넘침 0, 테마 전환·저장(`hn.theme`)·재로드 유지, 게이지 3개 76 px. **다른 제품에 실제로 적용해 본 적은 없다**(FAC·DAC 의 공식 색·마스코트도 받지 않음).
