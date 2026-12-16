# 화면 디자인 — Ember · Orbit · 클래식

LAC 에는 **배치가 서로 다른 디자인 3개**가 있다. 색 테마가 아니라 메뉴, 머리글, 대시보드 구성, 카드·표·버튼의 모양이 다르다.
어느 디자인에서나 데이터, 명령, 권한 검사, 감사 기록은 같은 코드가 처리한다.

| | Ember | Orbit | 클래식 |
|---|---|---|---|
| 무엇을 위한 화면인가 | 한눈에 상태 확인 | 여러 화면을 오가며 작업 | v1.1 과 같은 화면(비교·복귀용) |
| 메뉴 | 떠 있는 어두운 아이콘 레일. 구역 7개, 올리면 화면 목록이 펼쳐짐 | 색이 있는 셸, 이름이 보이는 메뉴, 구역별 접기 | 이름이 보이는 사이드바 |
| 구역 안 이동 | 상단의 알약 메뉴 | 사이드바 | 사이드바 |
| 작업 영역 | 바탕 위에 카드가 바로 놓임 | 셸 위에 얹은 한 장의 시트 | 테두리 있는 틀 |
| 서버 대시보드 | 큰 숫자 3개 + 종합 판정 카드 + 어두운 실시간 화면 | 제목 있는 3열: 부하·저장 공간 \| 서버·자원 \| 점검·서비스 | 게이지 4개 + 그래프 |
| 사용률 표현 | 한도 눈금이 있는 막대 | 원형 게이지 | 원형 게이지 |

밝기(라이트/다크)는 디자인과 별개이며 세 디자인 모두 두 밝기를 지원한다. 처음 여는 브라우저는 Ember 로 시작하고 밝기는 운영체제 설정을 따른다.

방향은 공개 데모 화면(codexrui.com 의 Dashboard v29·v28)을 **눈으로만** 참고해 정했다. 소스·이미지·아이콘·글꼴은 가져오지 않았다.

## 1. 바꾸는 방법

* **상단 바의 팔레트 버튼**: 디자인 3개와 밝기를 고르는 창이 열린다. 골라도 창이 닫히지 않으므로 바로 비교할 수 있다. 로그인 화면에도 있다.
* 명령 팔레트(`Ctrl K`) "다음 디자인으로 바꾸기", 설정 → 환경 설정 "디자인".
* 해/달 버튼은 지금 디자인 안에서 밝기만 바꾼다.

디자인을 바꾸면 틀만 다시 만든다. 열려 있던 화면은 그대로 옮겨지므로 입력 중인 양식과 저장하지 않은 편집 내용이 남고, 서버에 다시 요청하지 않는다
(서버 대시보드는 이미 받은 데이터로 새로 그린다).

## 2. 규칙

1. **상태 색의 뜻은 디자인이 바꾸지 않는다.** `--hn-ok* --hn-warn* --hn-err* --hn-info* --hn-perm*` 는 재정의 금지. 면 전체를 채우는 주의·위험 색은 실제 주의·위험 상태에만 쓴다.
   상태는 색과 함께 항상 낱말로도 적는다.
2. **판정은 한 곳에서 한다.** `pages/dashboard.js` 의 `judge()` 가 75 % / 90 % 와 CPU 30초 평균을 적용하고, 뷰는 받은 값을 그리기만 한다. 뷰에서 API 를 부르거나 한도를 새로 정하지 않는다.
3. **실제 값만 보여 준다.** 장식용 숫자나 그래프를 넣지 않는다. 새 표본이 10초 넘게 없으면 "실시간"이 "… 이후 갱신 안 됨"으로 바뀐다.
4. "LAC 이 관리자 작업을 할 수 있는가"(헬퍼)는 서버의 이상이 아니므로 종합 판정에 넣지 않고 별도 줄로 적는다.
5. **클래식은 건드리지 않는다.** `designs.css` 의 규칙은 `[data-design]` 안이거나 클래식에 없는 요소에만 쓴다.
6. 글자는 배경과 4.5:1 이상, 그래프 선과 막대는 3:1 이상. 마스코트 Prompt 와 워드마크는 바꾸지 않는다.

1·2·5·6 은 `tests/test_designs.py` 와 `python3 scripts/check_designs.py`(대비 계산표 출력)가 검사한다.

## 3. 코드

| 파일 | 역할 |
|---|---|
| `lac/static/js/theme.js` | 선택을 저장하고 적용하는 유일한 곳. `lac.design` = `ember\|orbit\|classic`, `lac.theme` = `light\|dark`. `<html data-design data-theme>` (클래식은 `data-design` 없음). 이벤트 `lac:design`, `lac:theme` |
| `lac/static/js/shell.js` | 디자인별 틀(`classic()`, `ember()`, `orbit()`)과 디자인 선택 창 |
| `lac/static/js/pages/dashboard.js` | 대시보드 데이터·타이머·판정, 클래식 뷰 |
| `lac/static/js/pages/dashboard-views.js` | Ember·Orbit 대시보드 뷰 |
| `lac/static/css/designs.css` | 두 디자인의 토큰(밝기별)과 스타일 |

다른 화면은 공통 컴포넌트(`ui.js`)를 쓰므로 새 화면을 만들 때 디자인별로 할 일은 없다. 컴포넌트 규칙은 `:where([data-design])` 로 써서 `app.css` 의 더 구체적인 규칙(터미널 카드, 콘솔 창, 상태 색)이 계속 이긴다.

## 4. 검사

```bash
python3 scripts/check_designs.py                          # 대비 계산표
.venv/bin/python -m pytest -q tests/test_designs.py
.venv/bin/python scripts/ui_audit.py OUT --variants=mode-ember-1440,mode-orbit-dark-390   # mode-<light|dark|ember|ember-dark|orbit|orbit-dark>-<1440|820|390>
MODES=ember,orbit,light LANGS=ko,en WIDTHS=1440,390 LAC_PASS=… .venv/bin/python scripts/screenshots.py OUT dashboard users
```
