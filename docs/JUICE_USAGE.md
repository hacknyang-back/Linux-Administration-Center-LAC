# Juice-1 사용 기록 (v1.1)

| 항목 | 상태 |
|---|---|
| 공식 MCP | `claude mcp add --transport http -s user juice https://api.tryjuice.ai/mcp` (Streamable HTTP, OAuth) — **2026-12-12 인증 완료**, `juice-1` 모델 확인 |
| 공식 Skill | `~/.claude/skills/juice/SKILL.md` (비공식 스크립트·토큰 복사 없음) |
| 크레딧 | 시작 전 `get_account`: 잔액 **$2.00**, 시안 1개 예상 **$0.60**, 가능 3개. 사용자가 "3개 모두 사용"을 선택 |
| 생성 호출 | **시안 3개, `create_generation` 호출 2회** (아래). 재시도·실패·취소 없음 |
| 사용 후 | 잔액 **−$0.18** (총 약 $2.18 사용 — 시안당 실제 비용이 예상 $0.60 보다 약간 커서 $2.00 을 넘김), `designs_left` 0. 추가 호출 없음. 충전은 사용자가 결정 |
| 결과 | **완료** — 방향 B 를 기준으로 LAC 와 공통 디자인 시스템(HADS)에 적용 |

## 생성한 시안

| 이름 | 호출 | 내용 | 선택 |
|---|---|---|---|
| `dash-A` | 호출 1: `count: 2` (1/2) | 대시보드 — 보라 포인트색, 면을 채운 차트, 둥근 링 게이지 | 채택하지 않음 (원본 보존) |
| `dash-B` | 호출 1 (2/2) | 대시보드 — 잉크 중립 바탕, 초록은 상태에만, 검은 주 버튼, 서비스 표, exit 칩, 마스코트 컷아웃 이미지 1장 | **채택 (사용자 선택)** |
| `files` | 호출 2: `reference_ids: [dash-B]` | 파일과 권한 + 편집기 (탐색기 위치 레일, 경로 breadcrumb, 상세 탭, 편집기 도구줄) | 참조로 사용 |

토폴로지·인프라 서비스 상세는 **시안을 만들지 않았다** — 크레딧이 3개분이라 대시보드(방향 비교 2개) + 파일 탐색기에 썼고, 나머지는 B 의 토큰·컴포넌트 규칙으로 직접 옮겼다 (`docs/DESIGN_SYSTEM.md` §4–5).

보낸 자료는 **텍스트 브리프뿐**이다 (이미지 첨부 0). 브리프에는 화면 구조와 합성 값(lab-01, student, `/tmp/lac-demo/site` 의 데모 파일, 예시 nginx 설정)만 넣었다. SSH 키·관리자 DB·실제 호스트명/IP·감사 로그·실제 설정·취약점 정보는 보내지 않았다. Juice 가 돌려준 "가짜 마스코트"(`dash-B` 의 컷아웃)는 **앱에 쓰지 않았다** — 공식 Prompt 마스코트(`docs/brand/prompt.png`)를 그대로 유지했다.

## 보존 위치 (추가 호출 없이 재사용)

`docs/design-system/juice/{dash-A,dash-B,files}/` — `design.html`(내려받은 그대로, 바이트 동일), `meta.json`(생성 ID·브리프·시각), `shot.webp`(1440×900 렌더), `SHA256SUMS`. 임시 다운로드 링크(접근 토큰 포함, 7일 후 만료)는 저장하지 않았다. `dash-B` 가 쓴 외부 이미지(마스코트 컷아웃)는 사용하지 않아 보존하지 않았다.

## 앱에 실제로 적용된 HTML/CSS (보존)

* 적용 CSS: `lac/static/hn/hn-tokens.css`, `hn/brands/lac.css`, `css/app.css`. JS: `js/app.js`(하단 바 exit 칩), `js/pages/dashboard.js`(상태 점검 실측 칩, 서비스 글자 버튼, 차트 선). 전부 git 에 있다 (`git diff backup/v1.1-pre-juice -- lac/static`).
* 화면 HTML 은 JS 가 만드는 SPA 라 "적용된 HTML" 은 `docs/design-system/reference/{dashboard,files}.html` (HADS 컴포넌트만으로 만든 정적 화면)이 그 기록이다.

## 비교 방법과 결과

`~/lac-v1.1-evidence/tools/perf_ux.py` (Playwright, 개발 인스턴스 127.0.0.1:8041), 적용 전(`git stash` 로 되돌린 상태)과 후를 **번갈아** 측정. 증거: `~/lac-v1.1-evidence/juice/{before,after,ab}/`.
표와 해석은 [V1.1_UX_REVIEW.md](V1.1_UX_REVIEW.md) 의 "Juice 디자인 적용" 절.

## 지시서 §6 준수

| 항목 | 상태 |
|---|---|
| Juice HTML 은 시각 참조 (덮어쓰기 금지) | 준수 — 토큰·규칙만 이식, 기능·구조·실데이터 유지 |
| 가짜 숫자 금지 | 준수 — 상태 점검 칩은 실측값만, exit 칩은 실제 종료 코드만 |
| 마스코트 | 공식 Prompt 유지, Juice 이미지 미사용 |
| 글로우·불필요한 애니메이션 없음 | 준수 — `pulse`/`page-in` 키프레임 삭제 |
| 무거운 프레임워크·대용량 이미지·외부 의존 없음 | 준수 — LAC 가 추가로 로드하는 파일은 CSS 2개(약 7.2 KB), 이미지·폰트·JS 라이브러리 추가 없음 (`hn-components.css` 22 KB 는 다른 제품·참조 화면용이며 LAC 는 로드하지 않음) |
| GitHub push / Release | **하지 않음** |

## 후속 (최종 다듬기, 2026-12-12)
최종 다듬기와 이식 패키지 작업에서 **Juice 호출·크레딧 사용은 없었다** (금지 지시 준수). 방향 B 의 값과 구조만 `lac/static/hn/` 에 이미 옮겨 두었고, 새 화면은 `docs/DESIGN_SYSTEM.md` 규칙과 `docs/design-system/` 참조 화면으로 만든다. 잔액은 −$0.18 그대로(마지막 확인 이후 변동 없음).

