# HackNyang Admin Design System (HADS) v1.0

HackNyang Admin Center 제품군(LAC, FAC Aegis 등)이 **같은 디자인 언어**를 쓰기 위한 공통 규칙이다.
LAC v1.1 의 Juice-1 디자인 작업(2026-12-12)에서 나왔고, **추가 Juice 호출·크레딧 없이** 재사용하도록 모든 것을 이 저장소 안에 파일로 보존했다.

> 이 문서는 LAC 의 현재 구현과 일치하게 쓰였다. LAC 가 아닌 제품에 대한 내용(§3 브랜드 파일, §7 새 제품 시작)은 **규칙과 템플릿**이며, 해당 제품의 공식 색·마스코트는 아직 받지 않았으므로 **채우지 않았다**.

## 0. 파일 지도

| 무엇 | 어디 | 역할 |
|---|---|---|
| 공통 토큰 | `lac/static/hn/hn-tokens.css` | 색·글꼴·간격·모서리·크기·모션의 `--hn-*` 변수 (라이트/다크). **제품 색·마스코트 없음** |
| 브랜드 파일 (LAC) | `lac/static/hn/brands/lac.css` | LAC 의 포인트색(에메랄드) 5개 슬롯 |
| 브랜드 템플릿 | `lac/static/hn/brands/_template.css` | 다른 제품이 복사해 채우는 빈 브랜드 파일 (중립 잉크) |
| 참조 컴포넌트 | `lac/static/hn/hn-components.css` | `.hn-*` 클래스: 셸, 버튼, 패널, 지표 타일, 표, 파일 탐색기, 탭, 편집기, 상태 칩. LAC 는 로드하지 않음 |
| 참조 화면 | `docs/design-system/reference/dashboard.html`, `files.html` | 위 3개 CSS 만으로 만든 정적 페이지 (브라우저에서 바로 열기, 테마·브랜드 전환 버튼) |
| Juice 원본 | `docs/design-system/juice/{dash-A,dash-B,files}/` | 생성된 HTML 그대로(`design.html`), 브리프·메타(`meta.json`), 스크린샷(`shot.webp`), `SHA256SUMS` |
| LAC 구현 | `lac/static/css/app.css` | LAC 의 옛 클래스명(`.card`, `.btn`, `.nav`…)을 HADS 토큰에 연결해 구현. 토큰 블록은 `--hn-*` 의 별칭만 둔다 |
| 로드 순서 | `index.html` | `hn-tokens.css` → `brands/lac.css` → `app.css` |

## 1. 출처와 원칙

* 방향: Juice-1 시안 **B** (사용자 선택). A(보라 포인트·면 채운 차트)는 채택하지 않았고 원본만 보존했다.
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
┌ 사이드바 236 ┬ 상단 바 52  (대상 칩 · 이동 경로 · … · 활동 · 언어)
│ 브랜드        ├ 내용  padding 20/24, max-width 1480, 패널 간격 16
│ 서버 카드     │   페이지 머리(eyebrow · h1 22 · 설명 14) → 지표 타일 4열 → 패널들
│ 검색 Ctrl K   └ 하단 바 36  (마지막 명령 · exit 칩 · 계정@호스트)
│ 메뉴 그룹
└ 사용자·테마·로그아웃
```

* 평평한 셸: 사이드바 | (상단 바 / 내용 / 하단 바). 흰 카드 속 카드(inset) 구조를 쓰지 않는다.
* **대상 칩**: 어두운 mono 호스트 배지 + 라벨. 모든 페이지 상단에 "지금 이 화면이 어느 서버인가"를 고정한다. 원격 대상은 칩 테두리·아이콘이 달라진다.
* **하단 바 exit 칩**: 마지막 작업이 *실제 명령*이고 종료 코드가 있을 때만 `exit N` 을 보인다 (내부 API 단계·미실행 작업에는 숨김). 가짜 값 금지.
* 지표 타일: 라벨 · 큰 값(26) · 보조 mono 한 줄 · 우상단 30 px 링. 링은 잉크색, 75 %↑ 경고 점색, 90 %↑ 오류 점색.
* 반응형: ≤ 1280 px 주+보조 열이 한 열로, ≤ 1180 px 지표 2열, ≤ 860 px 사이드바 숨김(LAC 는 햄버거), ≤ 640 px 1열. 가로 넘침 0 이 기준.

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
| `.gauge-tile` `.ring` | `.hn-metric` `.hn-ring` |
| `.badge` `.dot` `.mono-chip` `.chip` | `.hn-badge` `.hn-dot` `.hn-chip` |
| `table.t` `.ex-table` `.table-foot` | `.hn-table` `.hn-table-foot` |
| `.explorer` `.pathbar` `.crumbs` `.places` `.fname` `.perm` `.oct` | `.hn-explorer` `.hn-pathbar` `.hn-crumbs` `.hn-places` `.hn-fname` `.hn-perm` `.hn-oct` |
| `.tabs` `.ws-pane` | `.hn-tabs` `.hn-panel` |
| `.svc-row` `.health-item` | `.hn-row` |

## 7. 새 제품(FAC Aegis 등) 시작 순서

1. `lac/static/hn/` 의 `hn-tokens.css`, `hn-components.css`, `brands/_template.css` 를 새 제품의 `static/hn/` 로 **복사**한다 (한 폴더, 수정하지 않음).
2. `brands/_template.css` → `brands/<product>.css` 로 복사하고 **공식 포인트색 5값만** 채운다. 값이 없으면 채우지 않는다 (§3).
3. HTML: `hn-tokens.css` → `brands/<product>.css` → `hn-components.css` 순으로 링크, `<body class="hn">`, `@font-face`(Pretendard, JetBrains Mono — LAC 의 `static/vendor/fonts/` 파일을 같이 복사) 선언.
4. 화면은 `docs/design-system/reference/*.html` 에서 필요한 블록을 복사한다. 같은 정보 구조(대상 칩, 마지막 명령 + exit, 선택 경로 푸터)를 유지한다.
5. 마스코트는 공식 이미지를 잘라 `.hn-mascot` 에 넣는다 (그 전에는 `.placeholder`).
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
* Juice 시안을 다시 만들 필요는 없다. 새 화면은 §4–5 규칙과 참조 화면으로 직접 만든다. 새 방향이 필요할 때만 Juice 를 호출하고, 그때도 `docs/design-system/juice/dash-B` 를 `reference_ids` 로 넘기면 같은 시각 체계로 이어진다 (생성 ID는 각 `meta.json`).
