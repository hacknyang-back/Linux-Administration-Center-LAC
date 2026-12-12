# Juice-1 사용 기록 (v1.1)

| 항목 | 상태 |
|---|---|
| 공식 MCP | `claude mcp add --transport http -s user juice https://api.tryjuice.ai/mcp` 로 등록 (Streamable HTTP, OAuth). 상태: **Needs authentication** |
| 공식 Skill | `~/.claude/skills/juice/SKILL.md` 설치·검토 (비공식 스크립트·토큰 복사 없음) |
| OAuth | **미완료** — 사용자가 MCP 를 다시 등록한 뒤(2026-12-12) 재확인해도 `Needs authentication`. 사용자가 `/mcp` → juice → Authenticate(브라우저) 후 필요하면 세션 재시작 |
| 크레딧·요금 | 인증 전이라 `get_account` 로 확인하지 못함 |
| 생성 호출 | **0회** — 연결 확인 전에는 호출하지 않음 |
| 결과 | **BLOCKED** — v1.1 의 화면 개선은 Juice 없이 기존 디자인 토큰으로 진행(아래) |

## Juice 없이 한 디자인 작업 (사실대로)

* 기존 토큰(`app.css` design system v3: 흰색 기본, 다크 = 차콜 + 초록)을 유지하고 v1.1 컴포넌트(편집기, 작업 영역, 실시간 토폴로지, 브랜드)를 그 토큰으로만 추가.
* 장식용 광택 그라데이션 제거, 애니메이션 추가 없음, 110% 확대·프로젝터용 대비 확인(스크린샷 검토).

## 인증 후 계획 (지시서 §6)

순서: ① `get_account` 로 크레딧·요금 확인을 **먼저** 사용자에게 보고 → ② 기존 v1.1 화면 기준 프리미엄 시안 → ③ 토큰으로 단계 이식 → ④ 회귀·Before/After.
보낼 자료: 공개용으로 가공한 `docs/screenshots/v1.1/*.webp`(lab-01·student·데모 파일)와 잘라 낸 공식 마스코트 `docs/brand/prompt.png` 뿐.

* 전송 자료는 공개·합성 자료만: 화면 구조 설명, 합성 데이터(lab-01, student, demo 파일), 공개 브랜드 이미지. SSH 키·관리자 DB·내부 IP/호스트명·감사 로그·실제 설정·취약점 재현은 보내지 않음.
* 시안: 대시보드, 파일 탐색기 + 설정 편집기, 실시간 토폴로지, 인프라 서비스 상세 — 크레딧이 허락하면 2개 방향 비교.
* Juice HTML 은 시각 참조로만 사용. 앱을 덮어쓰지 않고 기존 토큰으로 단계적으로 옮기며 Before/After 를 남김.
* Skill 의 "그대로 사용" 규칙은 사용자 지시서(§6.3: 참조로만 사용, 가짜 데이터 금지)가 우선.
