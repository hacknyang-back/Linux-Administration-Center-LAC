# 화면 디자인 — Ember · 클래식 · 아레나 · 한 화면 · Orbit

LAC 에는 **디자인 5개**가 있다. 색 테마가 아니라 메뉴, 머리글, 대시보드 구성, 카드·표·버튼의 모양이 다르다.
어느 디자인에서나 데이터, 명령, 권한 검사, 감사 기록은 같은 코드가 처리한다.

앞의 네 개는 HackNyang 제품이 함께 쓰는 **공통 기반(HackNyang Shared Foundation, HSF) v1.3.0** 의 디자인이고, Orbit 은 **LAC 에만 있는** 디자인이다(§5).

| | Ember | 클래식 | 아레나 | 한 화면 | Orbit |
|---|---|---|---|---|---|
| 무엇을 위한 화면인가 | 한눈에 상태 확인 | 이름이 보이는 메뉴로 작업 | 상태를 경기 전황처럼 보기 | 스크롤을 줄여 한꺼번에 보기 | 여러 화면을 오가며 작업 |
| 메뉴 | 떠 있는 어두운 아이콘 레일. 구역에 올리면 화면 목록 | 이름이 보이는 사이드바, 접기 가능 | 각진 아이콘 레일 | 어두운 2열 메뉴, 접기 가능 | 색이 있는 셸, 구역별 접기, 전체 접기 |
| 구역 안 이동 | 상단의 알약 메뉴 | 사이드바와 위쪽 경로 | 상단의 비스듬한 탭 | 사이드바와 위쪽 경로 | 사이드바와 위쪽 경로 |
| 서버 대시보드 | 큰 숫자 3개 + 종합 판정 카드 + 어두운 실시간 화면 | 게이지 4개 + 그래프 | Ember 구성. 판정이 맨 위 한 줄 | 클래식 구성을 촘촘하게 | 제목 있는 3열 |
| 받는 파일 | 없음 | 없음 | 고를 때 2개 | 고를 때 2개 | 고를 때 1개 |

밝기(라이트/다크)는 디자인과 별개이며 다섯 디자인 모두 두 밝기를 지원한다. 처음 여는 브라우저는 Ember 로 시작한다. 밝기를 고르지 않았으면 운영체제 설정을 따르고, 켜 둔 채로 설정이 바뀌어도 따라간다.

> README 의 화면 그림은 **v1.2.0 에서 찍은 것**이다. 지금의 클래식, 아레나, 한 화면은 그림에 없다.

## 1. 바꾸는 방법

* **상단 바의 팔레트 버튼**: 디자인 5개와 밝기를 고르는 창이 열린다. 골라도 창이 닫히지 않으므로 바로 비교할 수 있다. 로그인 화면에도 있다.
* 명령 팔레트(`Ctrl K`) "다음 디자인으로 바꾸기", 설정 → 환경 설정 "디자인".
* 해/달 버튼은 지금 디자인 안에서 밝기만 바꾼다.

앞의 네 디자인은 **틀 하나**를 같이 쓰므로 서로 바꿀 때 아무것도 다시 만들지 않는다. Orbit 으로 가거나 Orbit 에서 나올 때만 틀을 바꾸고, 열려 있던 화면은 그대로 옮긴다.
어느 쪽이든 입력 중인 양식, 커서가 있던 칸, 스크롤 위치, 저장하지 않은 편집 내용이 남고 서버에 다시 요청하지 않는다(서버 대시보드는 구성이 달라질 때만 이미 받은 데이터로 새로 그린다).
디자인의 파일을 받지 못하면 지금 디자인을 그대로 두고 "불러오지 못했습니다"라고 알린다.

## 2. 쓰던 사람에게 달라지는 것

저장된 선택(`lac.design`, `lac.theme`, 예전 `lac.preset`, 접은 메뉴 `lac.nav`·`lac.nav.folded`)은 **그대로 쓰고, 사람이 다시 고를 때까지 고쳐 쓰지 않는다.**

| 저장돼 있던 값 | 업데이트 뒤 |
|---|---|
| 없음, `ember` | Ember. 배치와 색은 같고 틀을 공통 기반이 그린다 |
| `classic` | 클래식. **모양이 달라진다**: v1.1 의 회색 바탕 대신 조용한 바탕 위의 흰 카드, 카드 제목의 회색 띠 없음, 조금 넓은 표. 메뉴의 순서와 이름, 접은 상태는 같다 |
| `orbit` | Orbit. 달라지지 않는다 |
| 모르는 값 | Ember 로 보이고 값은 남는다 |

* v1.2.4 로 되돌리면 아레나나 한 화면을 골랐던 브라우저는 Ember 로 보인다. 값은 남으므로 다시 올리면 고른 디자인이 돌아온다.
* `Ctrl K` 는 한글 입력 상태에서도 열린다. 키보드로 쓰면 맨 앞에 "본문으로 건너뛰기"가 있다.

## 3. 규칙

1. **상태 색의 뜻은 디자인이 바꾸지 않는다.** `--hn-ok* --hn-warn* --hn-err* --hn-info* --hn-perm*` 는 재정의 금지. 면 전체를 채우는 주의·위험 색은 실제 주의·위험 상태에만 쓴다.
   상태는 색과 함께 항상 낱말로도 적는다. (한 화면의 어두운 틀 안에서만 공통 기반이 어두운 바탕용 값을 쓴다.)
2. **판정은 한 곳에서 한다.** `pages/dashboard.js` 의 `judge()` 가 75 % / 90 % 와 CPU 30초 평균을 적용하고, 뷰는 받은 값을 그리기만 한다. 뷰에서 API 를 부르거나 한도를 새로 정하지 않는다.
3. **실제 값만 보여 준다.** 장식용 숫자나 그래프를 넣지 않는다. 새 표본이 10초 넘게 없으면 "실시간"이 "… 이후 갱신 안 됨"으로 바뀐다.
4. "LAC 이 관리자 작업을 할 수 있는가"(헬퍼)는 서버의 이상이 아니므로 종합 판정에 넣지 않고 별도 줄로 적는다.
5. **받아 온 파일은 고치지 않는다.** `lac/static/hsf/` 는 HSF 배포본 그대로다. 고칠 것은 LAC 의 CSS 나 HSF 저장소에서 고친다.
6. **디자인은 서로 넘어가지 않는다.** `orbit.css`, `skin-arena.css`, `skin-dense.css` 의 모든 규칙은 자기 디자인 안에만 있다. `designs.css` 의 규칙은 디자인 이름을 적거나 새 대시보드에만 있는 요소에 쓴다.
7. 글자는 배경과 4.5:1 이상, 그래프 선·막대·아이콘은 3:1 이상. LAC 의 초록색은 브랜드 파일에서 온다(아레나와 한 화면의 밝은 바탕에서만 글자용 초록을 한 단계 진하게 쓴다). 마스코트 Prompt 와 워드마크는 바꾸지 않는다.

`tests/test_designs.py` 와 `python3 scripts/check_designs.py`(대비 계산표 출력)가 1, 2, 5, 6, 7 을 검사한다.

## 4. 코드

| 파일 | 역할 |
|---|---|
| `lac/static/hsf/` | HSF v1.3.0 배포본(글꼴 제외). `hn-foundation.lock.json` 에 버전, 커밋, 파일별 SHA-256 |
| `lac/static/js/theme.js` | 선택을 저장하고 적용하는 유일한 곳. `lac.design` = `ember\|classic\|arena\|dense\|orbit`, `lac.theme` = `light\|dark`. 네 디자인은 HSF 에 맡기고 Orbit 은 직접 얹는다. 이벤트 `lac:design`, `lac:theme` |
| `lac/static/index.html` | `hn-boot.js` 가 그리기 전에 저장된 디자인과 밝기를 `<html data-design data-skin data-theme>` 에 적는다. 인라인 스크립트는 없다(CSP `script-src 'self'`) |
| `lac/static/js/shell.js` | 틀 두 개: `foundation()` 은 HSF 의 `createShell` 에 LAC 의 메뉴·대상 서버·도구를 넘긴다. `orbit()` 은 LAC 의 틀. 디자인 선택 창 |
| `lac/static/js/pages/dashboard.js`, `dashboard-views.js` | 대시보드 데이터·타이머·판정과 클래식 뷰 / Ember·Orbit 뷰. 아레나는 Ember 뷰, 한 화면은 클래식 뷰를 쓴다 |
| `lac/static/css/app.css` | LAC 의 컴포넌트. 옛 변수 이름은 모두 `--hn-*` 의 별칭 |
| `lac/static/css/designs.css` | 컴포넌트가 Ember·Orbit·클래식에서 달라지는 것, Ember 대시보드, 선택 창 |
| `lac/static/css/orbit.css`, `skin-arena.css`, `skin-dense.css` | 고른 때만 받는 파일 |

다른 화면은 공통 컴포넌트(`ui.js`)를 쓰므로 새 화면을 만들 때 디자인별로 할 일은 없다. 컴포넌트 규칙은 `:where([data-design="…"])` 로 써서 `app.css` 의 더 구체적인 규칙(터미널 카드, 콘솔 창, 상태 색)이 계속 이긴다.

HSF 를 새 버전으로 올릴 때(HSF 저장소에서):

```bash
python3 tools/vendor.py /path/to/LAC/lac/static/hsf            # 처음 고른 파일 목록과 글꼴 제외를 기억한다
python3 tools/vendor.py /path/to/LAC/lac/static/hsf --check    # 0 = 고치지 않은 이 버전 그대로
```

그다음 `tests/test_designs.py` 의 버전·커밋·합계와 아래 검사를 맞춘다.

## 5. 결정 기록: 공통 기반의 네 디자인을 받고 Orbit 을 남긴 이유 (2026-12-25)

**상황.** LAC v1.2 의 Ember·Orbit·클래식은 LAC 가 직접 그렸다. HSF 는 LAC 의 Ember 를 옮겨 만든 것이고, 1.3.0 은 Ember, 새로 다듬은 클래식, 아레나, 한 화면을 제공한다. Orbit 은 HSF 의 표준에 없으며, HSF 는 저장된 `orbit` 을 클래식으로 읽는다.

**결정.**

1. HSF 의 **틀과 토큰을 그대로** 쓴다. LAC 의 틀을 HSF 처럼 보이게 다시 칠하지 않는다. 같은 조직의 Kubernetes Administration Center(ADR 0007)가 쓴 방법이다: 배포본을 고치지 않고 넣기, 잠금 파일과 해시 시험, `createShell` 에 제품의 메뉴와 동작을 넘기기, 제품의 색 이름을 `--hn-*` 의 별칭으로 만들기, 고른 디자인의 파일만 받기, 대비를 계산으로 확인하기.
2. LAC 의 옛 Ember·클래식 틀과 Ember 토큰은 **지운다**. 같은 것을 두 번 받지 않기 위해서다.
3. **Orbit 은 LAC 전용 디자인으로 남긴다.** 쓰는 사람이 있고, 이름이 보이는 접는 메뉴와 3열 대시보드를 대신할 것이 네 디자인에 없다. HSF 가 `orbit` 을 클래식으로 바꾸어 그리는 것은 `theme.js` 가 되돌린다.

**KAC 와 다른 점.** KAC 는 React 이고 LAC 는 빌드 단계가 없는 모듈이라 HSF 의 ES 모듈을 직접 가져온다. LAC 는 이미 쓰던 저장 키를 유지하고, 디자인 선택 창을 직접 만든다(HSF 의 창에는 Orbit 이 없다). 원격 서버에서 쓸 수 없는 메뉴는 HSF 의 "비활성"으로 만들지 않고 흐리게만 한다. 누르면 이유를 설명하는 화면이 있기 때문이다.

**대가.** 처음 열 때 받는 CSS 와 JS 가 늘었다(아래). `lac/static/hn/`(HADS 1.0.0)은 이식 패키지의 원본이라 저장소에 남지만 화면은 그중 브랜드 파일만 받는다.

| 대시보드를 처음 열 때(글꼴 2.06 MB·그림·API 제외) | v1.2.4 | Ember·클래식 | Orbit | 아레나 | 한 화면 |
|---|---|---|---|---|---|
| 파일 요청 수 | 21 | 21 | 22 | 23 | 23 |
| CSS + JS, 압축 전 | 359 KB | 454 KB | 478 KB | 467 KB | 462 KB |
| CSS + JS, gzip(레벨 5) | 107 KB | 132 KB | 138 KB | 137 KB | 135 KB |

늘어난 약 25 KB 의 대부분은 HSF 의 JS(19 KB)다. 한 번 받으면 브라우저에 남는다.

실행 시간은 브라우저가 아니라 Node 의 DOM(jsdom)에서 쟀다. 스크립트가 하는 일만 비교하며 **배치와 그리기 시간은 들어 있지 않다**(25회 중앙값, 같은 기계에서 번갈아 실행).

| ms | v1.2.4 | 이번 |
|---|---|---|
| 시작부터 대시보드까지, Ember / 클래식 / Orbit | 72 / 70 / 74 | 80 / 85 / 70 |
| Ember → 클래식 / 클래식 → Ember | 23 / 22 | **15 / 13** |
| Ember → Orbit / Orbit → Ember | 33 / 21 | 39 / 26 |
| Ember ↔ 아레나, 클래식 ↔ 한 화면(구성이 같은 짝) | — | 6~7 |

## 6. 검사

```bash
python3 scripts/check_designs.py                          # 대비 계산표: 5 디자인 × 2 밝기
.venv/bin/python -m pytest -q tests/test_designs.py
npm install --prefix ~/lac-dom jsdom                      # 한 번. LAC 를 쓰는 데는 필요 없다
LAC_JSDOM=~/lac-dom/node_modules .venv/bin/python -m pytest -q tests/test_design_dom.py    # 저장된 선택별로 실제 app.js 를 시작한다
.venv/bin/python scripts/ui_audit.py OUT --variants=mode-arena-1440,mode-orbit-dark-390   # mode-<light|dark|ember|arena|dense|orbit>[-dark]-<1440|820|390>
MODES=ember,light,arena,dense,orbit LANGS=ko,en WIDTHS=1440,390 LAC_PASS=… .venv/bin/python scripts/screenshots.py OUT dashboard users
```

**NOT RUN (2026-12-25).** 이 변경은 브라우저로 본 적이 없다. 마지막 두 줄(`ui_audit.py`, `screenshots.py`)과 `e2e_*.py` 는 새 이름과 선택자만 맞추고 실행하지 않았다. 사람이 브라우저에서 볼 것:

* 다섯 디자인 × 두 밝기: 대시보드, 통합 대시보드, 권한(탐색기와 편집기), 서비스 콘솔, 토폴로지, 로그인·최초 설정. 겹침, 잘린 글자, 가로 넘침.
* 폭 1440, 1240, 1024, 860, 390 px: 상단 바의 버튼이 한 줄에 들어가는지, 휴대폰 폭에서 메뉴 서랍과 상단 바 둘째 줄.
* Ember·아레나의 구역 목록(마우스, 화살표 키, Esc), 클래식·한 화면·Orbit 의 접은 메뉴.
* 편집 중·웹 터미널을 연 채로 디자인 바꾸기, 되돌리기 막대가 스크롤할 때 위에 붙어 있는지.
* 저장된 디자인으로 새로 고칠 때의 깜빡임(특히 Orbit).
* Firefox 와 Chromium. 아레나의 깎인 모서리는 `corner-shape` 를 지원하는 브라우저에서만 보인다(다른 브라우저는 네모).
