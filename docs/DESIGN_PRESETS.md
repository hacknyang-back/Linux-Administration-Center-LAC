# 디자인 프리셋 — Ember Refined · Orbit Refined (실험 단계)

[HADS](DESIGN_SYSTEM.md) 토큰 위에 얹는 **밝은 테마 프리셋 2개**다. 화면 구조·기능·상태 색은 그대로 두고 바탕·글자·선·브랜드 포인트·그림자·모서리만 바꾼다.
아직 실험 단계라 이식 패키지(`packages/hacknyang-design-system/`)에는 넣지 않았고 값이 바뀔 수 있다. 다크 변형은 없다(향후 과제).

| | Ember Refined | Orbit Refined |
|---|---|---|
| 인상 | 따뜻한 흰 카드가 연한 블러시 바탕 위에 떠 있음 | 세이지빛 셸 안의 평평한 흰 카드 |
| 구획 방법 | 큰 모서리(16 px), 부드럽고 따뜻한 그림자, 옅은 선 | 작은 모서리(7 px), 그림자 없음, 또렷한 선, 색조 있는 머리 |
| 포인트 | 코랄(표식) + 점토색(글자) | 회색기 있는 깊은 틸 |
| 활성 메뉴 | 떠 있는 흰 알약 | 흰 바탕 + 왼쪽 3 px 포인트 막대 |

방향은 공개 데모 화면(codexrui.com 의 Dashboard v29·v28)을 **눈으로만** 참고해 정했다. 소스·이미지·아이콘·글꼴은 가져오지 않았고, 값은 모두 이 저장소에서 새로 정했다.

## 1. 동작 (LAC)

| 버튼 | 지금 모드 | 누르면 |
|---|---|---|
| 해/달 | 기본 라이트 / 기본 다크 | 라이트 ↔ 다크 |
| 해/달 | Ember 또는 Orbit | 프리셋 해제, 저장된 기본 모드(`lac.theme`)로 복귀 |
| 팔레트 | 기본 라이트 / 기본 다크 | Ember Refined |
| 팔레트 | Ember → Orbit, Orbit → Ember | 둘 사이만 순환 |

* 위치: 상단 바의 해/달 바로 옆, 로그인 화면 하단, 명령 팔레트("디자인 프리셋 전환"), 설정 → 환경 설정("디자인 프리셋" 줄에서 직접 선택).
* 저장: `localStorage['lac.theme']` = `light|dark` (기존 의미 그대로, 프리셋이 덮어쓰지 않음), `localStorage['lac.preset']` = `ember|orbit` (없거나 다른 값이면 프리셋 없음).
* DOM: 프리셋 중에는 `<html data-theme="light" data-preset="ember|orbit">`. 편집기·구문 색 등 라이트 전용 스타일이 그대로 적용된다.
* 코드: `lac/static/js/theme.js` 한 곳. 바뀔 때마다 기존 `lac:theme` 이벤트가 발생한다. API 재호출이나 화면 재생성은 없다.

## 2. 규칙

1. **상태 토큰은 바꾸지 않는다**: `--hn-ok* --hn-warn* --hn-err* --hn-info* --hn-perm*`. 데이터 계열 `--hn-chart-1..4`, 코드 `--hn-code-*`, 파일 종류 `--hn-folder` `--hn-archive` 도 같다. "초록 = 정상, 빨강 = 오류"와 토폴로지의 실선·점선·`?`·`×` 는 어느 모드에서나 같은 뜻이어야 한다.
2. 재정의할 수 있는 것은 §3 표의 토큰뿐이다. `!important` 금지.
3. 포인트색은 `brands/lac.css` 에 적힌 용도(링크, 포커스 링, 활성 메뉴 아이콘, 정렬 화살표 …)에만 쓴다. 상태 표시에 쓰지 않는다.
4. 모든 바탕에서 글자와 상태 글자 4.5:1 이상, 포인트 표식 3:1 이상. 포인트색은 상태색과 충분히 떨어져야 한다. `python3 scripts/check_presets.py` 가 계산하고 `tests/test_presets.py` 가 검사한다.
5. 마스코트와 HackNyang LAC 워드마크는 프리셋이 바꾸지 않는다.

## 3. 토큰 값

| 토큰 | 용도 | 기본 라이트 | Ember Refined | Orbit Refined |
|---|---|---|---|---|
| `--hn-bg-page` | 내용 영역 바탕 | `#e9e8ec` | `#fdf1eb` | `#f5f9f7` |
| `--hn-bg-side` | 사이드바·바깥 셸 | `#f0eef0` | `#fff8f4` | `#ecf5f1` |
| `--hn-bg-bar` | 상단·하단 바 | `#f0eef1` | `#fffaf7` | `#ffffff` |
| `--hn-bg-panel` | 카드 | `#f7f6f9` | `#fffdfc` | `#ffffff` |
| `--hn-bg-head` | 카드·표 머리, 눌린 영역 | `#f0eef2` | `#fff9f6` | `#edf5f2` |
| `--hn-bg-surface` | 입력·버튼·메뉴·대화상자 | `#ffffff` | `#ffffff` | `#ffffff` |
| `--hn-bg-hover` | hover | `#eeedf1` | `#fdf3ee` | `#f2f7f5` |
| `--hn-bg-muted` | 막대·세그먼트 트랙 | `#e7e6eb` | `#fdf1eb` | `#ecf5f1` |
| `--hn-bg-active` | 활성 메뉴 | `#dedde2` | `#ffffff` | `#ffffff` |
| `--hn-bg-select` | 선택한 표 행 | `#ebe9f0` | `#fdf2ec` | `#eff6f3` |
| `--hn-ink` | 주 버튼·토스트 | `#17171a` | `#2b1f1a` | `#17302c` |
| `--hn-ink-hover` | 주 버튼 hover | `#2a2a2f` | `#40302a` | `#24453f` |
| `--hn-on-ink` | 잉크 위 글자 | `#ffffff` | `#fffdfc` | `#ffffff` |
| `--hn-text` | 본문 | `#17171a` | `#261b17` | `#13211e` |
| `--hn-text-2` | 보조 글자 | `#5f5c67` | `#66544c` | `#475a54` |
| `--hn-text-3` | 약한 글자 | `#66636e` | `#705d55` | `#53665f` |
| `--hn-text-nav` | 비활성 메뉴 | `#3a3840` | `#493a34` | `#2f423d` |
| `--hn-text-inv` | 반전 글자 | `#ffffff` | `#fffdfc` | `#ffffff` |
| `--hn-line` | 경계선 | `#dedde2` | `#f2e2da` | `#cbdad4` |
| `--hn-line-strong` | 입력 테두리 | `#cfcfd6` | `#dcc3b7` | `#a9beb6` |
| `--hn-line-soft` | 행 구분선 | `#e6e5ea` | `#f7ece7` | `#dde8e3` |
| `--hn-brand` | 아이콘·포커스 등 표식 | `#059669` | `#df6a4a` | `#35706f` |
| `--hn-brand-strong` | 링크 hover | `#047857` | `#74372a` | `#1c4644` |
| `--hn-brand-soft` | 브랜드 배지 바탕 | `#e9f8f1` | `#fce5d9` | `#e0eceb` |
| `--hn-brand-text` | 링크·브랜드 글자 | `#047857` | `#8f4332` | `#2b5f5e` |
| `--hn-brand-ring` | 포커스 링 | `rgba(5, 150, 105, .32)` | `rgba(223, 106, 74, .34)` | `rgba(53, 112, 111, .34)` |
| `--hn-shadow-1` | 카드·버튼 | `0 1px 2px rgba(23, 23, 26, .04)` | `0 1px 2px rgba(116, 55, 42, .06), 0 10px 22px -14px rgba(116, 55, 42, .28)` | `0 0 0 transparent` |
| `--hn-shadow-2` | 떠 있는 요소 | `0 8px 24px -6px rgba(23, 23, 26, .14), 0 2px 6px rgba(23, 23, 26, .05)` | `0 10px 28px -8px rgba(116, 55, 42, .20), 0 2px 6px rgba(116, 55, 42, .06)` | `0 6px 18px -6px rgba(19, 48, 43, .22)` |
| `--hn-shadow-3` | 대화상자·서랍 | `0 24px 64px -12px rgba(23, 23, 26, .28), 0 4px 14px rgba(23, 23, 26, .08)` | `0 28px 70px -14px rgba(84, 40, 30, .34), 0 6px 18px rgba(84, 40, 30, .10)` | `0 20px 48px -12px rgba(19, 48, 43, .34), 0 2px 8px rgba(19, 48, 43, .10)` |
| `--hn-r-chip` | 칩·배지 | `4px` | `7px` | `3px` |
| `--hn-r-btn` | 버튼·입력 | `6px` | `10px` | `5px` |
| `--hn-r-panel` | 카드 | `10px` | `16px` | `7px` |
| `--hn-r-dialog` | 대화상자 | `12px` | `20px` | `9px` |
| `--hn-chart-grid` | 그래프 눈금선 | `#e2e1e6` | `#f4e7e0` | `#dfe9e5` |

### 토큰으로 안 되는 예외 규칙 (LAC 클래스, 프리셋 파일 안에 있음 — `app.css` 는 고치지 않았다)

| 규칙 | 프리셋 | 이유 |
|---|---|---|
| `.wordmark b` 색 `#047857` | 둘 다 | 워드마크는 공식 에메랄드를 유지 |
| `.toast.success > .i` → `--hn-ok-dot` | 둘 다 | `app.css` 는 여기에 포인트색을 쓴다. 코랄 체크는 오류처럼 보인다 |
| `.nav a.active` 테두리·그림자 | 둘 다 | 바탕색 차이만으로는 활성 메뉴가 약하다 |
| `.card .table-foot:last-child`, `.card .tree-row:last-child`, 접힌 `details.card` 머리의 모서리 | Ember | 16 px 카드에서 아래 막대의 각진 모서리가 튀어나온다 |

## 4. 로드 순서

`hn-tokens.css` → `brands/<product>.css` → `presets/ember.css`, `presets/orbit.css` → `hn-gauge.css` → 제품 CSS

선택자가 `html[data-preset="…"]` 라서 `data-preset` 이 없으면 아무 영향이 없다. 두 파일을 함께 로드하고 속성만 바꾸면 된다.

## 5. 다른 프로젝트에서 쓰기 (학생용)

`lac/static/hn/` 에서 `hn-tokens.css`, `hn-components.css`, `brands/_template.css`, `presets/ember.css`, `presets/orbit.css` 를 복사한다. 프리셋 파일 아래쪽 "Exceptions" 블록은 LAC 클래스용이므로 지워도 된다.
프리셋은 브랜드 슬롯도 채우므로 자기 제품 색을 유지하려면 `--hn-brand*` 줄도 지운다.

### 순수 HTML

```html
<!DOCTYPE html>
<html lang="ko" data-theme="light" data-preset="ember">
<head>
  <meta charset="utf-8">
  <link rel="stylesheet" href="hn/hn-tokens.css">
  <link rel="stylesheet" href="hn/brands/_template.css">
  <link rel="stylesheet" href="hn/presets/ember.css">
  <link rel="stylesheet" href="hn/presets/orbit.css">
  <link rel="stylesheet" href="hn/hn-components.css">
</head>
<body class="hn">
  <section class="hn-panel"><div class="hn-panel-head"><h3>서버 상태</h3></div></section>
  <button class="hn-btn" id="preset">디자인 바꾸기</button>
  <script src="preset.js"></script>
</body>
</html>
```

```js
// preset.js — 저장하고 새로고침 뒤에도 유지
const root = document.documentElement, saved = localStorage.getItem('my.preset');
if (['ember', 'orbit'].includes(saved)) root.dataset.preset = saved;
document.getElementById('preset').addEventListener('click', () => {
  root.dataset.preset = root.dataset.preset === 'ember' ? 'orbit' : 'ember';
  localStorage.setItem('my.preset', root.dataset.preset);
});
```

### Flask

`static/hn/` 에 복사하고 템플릿에서 링크한다.

```html
{% for f in ['hn-tokens.css', 'brands/_template.css', 'presets/ember.css', 'presets/orbit.css', 'hn-components.css'] %}
<link rel="stylesheet" href="{{ url_for('static', filename='hn/' ~ f) }}">
{% endfor %}
```

### FastAPI

```python
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

app = FastAPI()
app.mount("/static", StaticFiles(directory="static"), name="static")   # static/hn/… , static/index.html

@app.get("/")
def index():
    return FileResponse("static/index.html")                            # <link href="/static/hn/…">
```

다크 테마(`data-theme="dark"`)와 함께 쓰지 않는다: 프리셋은 밝은 값만 정의하므로 다크로 바꿀 때는 `data-preset` 을 먼저 지운다(`delete root.dataset.preset`).

## 6. 대비 계산 결과

`python3 scripts/check_presets.py` 의 출력이다. 숫자는 WCAG 대비(:1), 마지막 표는 OKLab 거리(×100)다.

### ember: contrast on each ground

| ground | text | text-2 | text-3 | text-nav | brand-text | brand-strong | ok | warn | err | info | perm | brand (mark) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| bg-page `#fdf1eb` | 15.15 | 6.45 | 5.60 | 9.78 | 6.28 | 8.16 | 4.53 | 4.53 | 4.90 | 4.67 | 5.71 | 3.01 |
| bg-side `#fff8f4` | 15.97 | 6.80 | 5.90 | 10.31 | 6.62 | 8.61 | 4.77 | 4.78 | 5.17 | 4.92 | 6.02 | 3.17 |
| bg-bar `#fffaf7` | 16.20 | 6.90 | 5.99 | 10.46 | 6.72 | 8.73 | 4.84 | 4.85 | 5.24 | 4.99 | 6.10 | 3.22 |
| bg-panel `#fffdfc` | 16.55 | 7.05 | 6.12 | 10.68 | 6.86 | 8.92 | 4.95 | 4.95 | 5.35 | 5.10 | 6.23 | 3.29 |
| bg-head `#fff9f6` | 16.09 | 6.85 | 5.95 | 10.39 | 6.67 | 8.67 | 4.81 | 4.81 | 5.20 | 4.96 | 6.06 | 3.20 |
| bg-surface `#ffffff` | 16.78 | 7.15 | 6.20 | 10.84 | 6.96 | 9.04 | 5.02 | 5.02 | 5.43 | 5.17 | 6.32 | 3.33 |
| bg-hover `#fdf3ee` | 15.37 | 6.55 | 5.68 | 9.92 | 6.37 | 8.28 | 4.59 | 4.60 | 4.97 | 4.73 | 5.79 | 3.05 |
| bg-muted `#fdf1eb` | 15.15 | 6.45 | 5.60 | 9.78 | 6.28 | 8.16 | 4.53 | 4.53 | 4.90 | 4.67 | 5.71 | 3.01 |
| bg-active `#ffffff` | 16.78 | 7.15 | 6.20 | 10.84 | 6.96 | 9.04 | 5.02 | 5.02 | 5.43 | 5.17 | 6.32 | 3.33 |
| bg-select `#fdf2ec` | 15.25 | 6.50 | 5.64 | 9.85 | 6.33 | 8.22 | 4.56 | 4.56 | 4.93 | 4.70 | 5.75 | 3.03 |

brand-text on brand-soft: 5.75:1
on-ink on ink: 15.76:1
on-ink on ink-hover: 12.37:1

Brand vs state colours (OKLab distance x100; floor = LAC emerald vs OK green today, 5.0)

| | ok | warn | err | info | perm | ok-dot | warn-dot | err-dot |
|---|---|---|---|---|---|---|---|---|
| brand `#df6a4a` | 27.7 | 10.9 | 12.6 | 35.8 | 27.1 | 25.4 | 14.0 | 6.5 |
| brand-text `#8f4332` | 21.4 | 9.3 | 12.5 | 30.5 | 21.8 | 30.6 | 29.9 | 17.4 |
| brand-strong `#74372a` | 22.5 | 15.5 | 18.0 | 31.1 | 23.6 | 34.5 | 36.1 | 23.7 |

### orbit: contrast on each ground

| ground | text | text-2 | text-3 | text-nav | brand-text | brand-strong | ok | warn | err | info | perm | brand (mark) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| bg-page `#f5f9f7` | 15.65 | 6.92 | 5.76 | 10.05 | 6.82 | 9.84 | 4.72 | 4.73 | 5.11 | 4.87 | 5.95 | 5.35 |
| bg-side `#ecf5f1` | 14.95 | 6.61 | 5.50 | 9.60 | 6.51 | 9.41 | 4.51 | 4.52 | 4.88 | 4.65 | 5.69 | 5.11 |
| bg-bar `#ffffff` | 16.61 | 7.35 | 6.12 | 10.67 | 7.24 | 10.45 | 5.02 | 5.02 | 5.43 | 5.17 | 6.32 | 5.68 |
| bg-panel `#ffffff` | 16.61 | 7.35 | 6.12 | 10.67 | 7.24 | 10.45 | 5.02 | 5.02 | 5.43 | 5.17 | 6.32 | 5.68 |
| bg-head `#edf5f2` | 14.99 | 6.63 | 5.52 | 9.63 | 6.53 | 9.43 | 4.52 | 4.53 | 4.90 | 4.66 | 5.70 | 5.12 |
| bg-surface `#ffffff` | 16.61 | 7.35 | 6.12 | 10.67 | 7.24 | 10.45 | 5.02 | 5.02 | 5.43 | 5.17 | 6.32 | 5.68 |
| bg-hover `#f2f7f5` | 15.35 | 6.79 | 5.65 | 9.86 | 6.69 | 9.66 | 4.63 | 4.64 | 5.01 | 4.77 | 5.84 | 5.24 |
| bg-muted `#ecf5f1` | 14.95 | 6.61 | 5.50 | 9.60 | 6.51 | 9.41 | 4.51 | 4.52 | 4.88 | 4.65 | 5.69 | 5.11 |
| bg-active `#ffffff` | 16.61 | 7.35 | 6.12 | 10.67 | 7.24 | 10.45 | 5.02 | 5.02 | 5.43 | 5.17 | 6.32 | 5.68 |
| bg-select `#eff6f3` | 15.15 | 6.70 | 5.58 | 9.73 | 6.60 | 9.53 | 4.57 | 4.58 | 4.95 | 4.71 | 5.76 | 5.18 |

brand-text on brand-soft: 5.99:1
on-ink on ink: 14.04:1
on-ink on ink-hover: 10.51:1

Brand vs state colours (OKLab distance x100; floor = LAC emerald vs OK green today, 5.0)

| | ok | warn | err | info | perm | ok-dot | warn-dot | err-dot |
|---|---|---|---|---|---|---|---|---|
| brand `#35706f` | 10.4 | 20.5 | 27.2 | 20.6 | 27.0 | 20.7 | 31.5 | 28.1 |
| brand-text `#2b5f5e` | 13.0 | 22.0 | 28.0 | 22.4 | 27.4 | 26.1 | 35.9 | 30.4 |
| brand-strong `#1c4644` | 19.5 | 26.6 | 31.4 | 27.5 | 30.2 | 34.5 | 43.3 | 35.5 |
