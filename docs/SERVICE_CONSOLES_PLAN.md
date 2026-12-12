# 전문 관리 콘솔 구현 계획 (Phase B–G)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**진행 상태(2026-12-12):** C0~C3, D0~D2 완료(구현), D3 이후 미착수. 실제 상태·한계: [SERVICE_CONSOLES.md](SERVICE_CONSOLES.md).

**Goal:** 이미 있는 서비스 조회·변경 엔진을 서비스별 전문 관리 콘솔(`#/svc/<id>/<tab>`)로 재구성하고, 설정·적용·운영·실측 데이터를 구분해 보여 준다.

**Architecture:** `#/infra` 요약 화면은 그대로 두고, 공통 작업 공간(`lac/static/js/svc/workspace.js`) 위에 서비스 모듈(`lac/static/js/svc/<id>.js`)을 얹는다. 백엔드는 기존 `/api/infra/*` 를 `lac/web/infra_api.py` 로 옮겨 넓히고, root 가 필요한 추가 조회는 **한 번에 묶은 core 변경(Task D0)** 으로만 더한다. 모든 변경은 기존 Action(`runAction`)으로, 모든 파일 편집은 v1.1 편집기(`openEditorModal`)로만 한다.

**Tech Stack:** FastAPI, 표준 라이브러리 전용 `lac/core`, Vanilla JS ES 모듈(빌드 없음), HADS 토큰(`lac/static/hn/`), pytest, Playwright(`.venv`).

**Spec:** [REQUIREMENTS_SERVICE_CONSOLES.md](REQUIREMENTS_SERVICE_CONSOLES.md) · 조사 결과: [SERVICE_CONSOLES_AUDIT.md](SERVICE_CONSOLES_AUDIT.md) (이 계획의 F-n, §n 은 그 문서를 가리킨다)

## Global Constraints

- 브랜치 `feature/lac-service-consoles`(기준 `bc6e250`)에서 작업, 작업 단위마다 로컬 커밋. **GitHub Push·Tag·Release 금지**, 공개 v1.0.1·태그 변경 금지.
- 커밋 꼬리말: `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>` (실행하는 모델 이름으로).
- "이미 구현한 Action·Query·API를 새로 중복 작성하지 않는다." 같은 기능이 두 곳에 필요하면 함수로 빼서 양쪽에서 부른다.
- "서비스 전용 GUI가 편집기의 보안 보호를 우회하는 별도 파일 수정 경로를 만들지 않는다." → 파일은 `openEditorModal(path, { target })` 로만 연다.
- "단순한 GUI 개선을 위해 root 권한이나 관리 API 권한을 확대하지 않는다." 새 root 조회는 Task D0 의 3건(Samba 세션·열린 파일, MariaDB 연결·복제, Tomcat `server.xml`)뿐이며 모두 `readonly=True` 액션이다.
- `lac/core` 를 바꾸면 사용자가 `sudo bash scripts/setup-privileged.sh` 를 다시 실행해야 한다. core 변경은 Task D0 한 번으로 묶고, 다른 작업에서는 core 를 건드리지 않는다.
- 관리 서버 dev-linux-01 에 서비스를 설치하거나 설정을 바꾸지 않는다. ens32·기본 경로·DNS·관리망 DHCP 를 바꾸지 않는다. DHCP 실험은 veth + 네임스페이스 격리만.
- "없는 운영 데이터를 가짜로 만들어 정상처럼 보여주지 않는다." 미설치·중지·권한 부족·해석 불가·연결 불가는 각각 다른 문구로 표시한다. 빈 목록과 "읽지 못함" 을 같은 모양으로 그리지 않는다.
- "설정 기반 관계와 실측 연결을 시각적으로 구분한다." → 모든 데이터 묶음에 출처 종류 칩(Task C3 `prov()`)을 단다.
- 가짜 데이터(fixture)로 확인한 것은 파일 이름·보고서에 `fixture` 로 표시하고 실측과 섞어 보고하지 않는다. 실행하지 않은 검사를 PASS 로 적지 않는다.
- 화면: 1366×768, 1440×900, 1920×1080, 390 px, 100 %·110 % 배율, 라이트·다크, 한국어·영어. 글자를 줄여서 해결하지 않는다(본문 12 px 미만 금지 — `ui_audit.py` 기준).
- 색은 HADS 토큰만(`docs/DESIGN_SYSTEM.md`). `app.css` 에 색 리터럴을 새로 쓰지 않는다. `packages/hacknyang-design-system/` 은 손으로 고치지 않는다(생성물).
- i18n: 새 문자열은 `addStrings({ key: [en, ko] })`, `python3 scripts/check_i18n.py` 누락 0.
- 문서는 줄이지 않는다. 구현·검증한 것보다 많이 주장하지 않는다.

## Review Focus

1. **직접 쓴(LAC 가 쓰지 않은) 설정의 해석 불가 구성** — DHCP `pool`/`shared-network`/`group`, BIND `view`/`$INCLUDE`/`$GENERATE`/보조 영역, nginx `include` 만 있는 파일. 사람은 "일부만 보이면 일부라고 알려 줄 것" 을 기대한다. → D0 `test_dhcp_parse_nested_pool_keeps_options`, `test_dns_parse_zones_with_views`, D1·D2 브라우저 fixture 의 "해석하지 못한 구성" 띠.
2. **설치됐지만 중지·마스크·설정 오류인 서비스** — 콘솔은 설정 데이터는 보여 주고 운영 데이터 칸은 "서비스 중지로 확인 불가" 여야 한다(빈 표 아님). → C3 `workspace` 상태 시험, F3 fixture `stopped`/`checkfail`.
3. **조회 권한 부족** — 원격 계정에 sudo 가 없거나 로컬 helper 가 오래됨. `permission_required` 를 빈 목록으로 그리면 "세션 0개" 로 잘못 읽힌다. → D0·D4·D9 API 시험 `test_*_permission_required_is_not_empty`.
4. **콘솔을 연 채로 대상 서버 전환·연결 끊김** — 이전 서버 데이터가 남으면 안 된다. → C3 요청 순번 가드, F3 `switch target while console open` 시험.
5. **시간·단위 해석과 큰 데이터** — dhcpd 임대 시각은 기본 UTC, chrony/timesyncd 오프셋 단위가 다름, SOA serial 형식, 수천 개 임대·레코드. → D0 `test_lease_validity_utc_and_local_format`, D8 단위 시험, D2 `test_dhcp_5000_leases_page`(dataTable 페이지).

## 진행 관문 (Gate 0) — 코드 작업 전에 확인

요구사항 §1 은 "기존 v1.1 작업이 끝나고 기능·보안·UI 검증이 완료된 후" 이 작업을 하라고 한다. 2026-12-12 현재 v1.1 기준선의 **Trust Center 검증 상태가 코드와 맞지 않는다**(`PROJECT_STATUS.md` O-1). 따라서 다음 중 하나를 사용자에게 받은 뒤 Phase C 를 시작한다.

- (권장) `bc6e250` 기준으로 영향받는 보안 검사를 다시 실행해 증거를 맞춘 뒤 시작한다(`scripts/security/run_sast.sh`, `release_hashes.py`, `assurance.json` 갱신 — 실행한 검사만 PASS).
- 또는 사용자가 O-1 을 미해결로 둔 채 진행을 명시적으로 승인한다.

## 사용자 결정이 필요한 항목

| # | 결정 | 권장 |
|---|---|---|
| D-1 | 버전 번호 | 현재 기준선(디자인 + 통합 대시보드 + 탭 대상 수정) = v1.1.0 후보, 전문 콘솔 = **v1.2.0 후보**. 실제 번호는 릴리스 승인 때 확정 |
| D-2 | Juice 호출(유료 크레딧) | 이전 지시("새로운 Juice 호출과 유료 크레딧 사용은 금지")가 아직 유효하다고 본다. 승인 전에는 HADS 로 진행하고 "Juice 미사용" 으로 기록 |
| D-3 | 시간대 설정 위치 | 요구사항은 "설정 → 날짜와 시간" 이지만, LAC **설정 화면은 LAC 앱 자체 설정(비밀번호·테마)이고 대상 서버와 무관**하다. 서버 시간대를 거기에 두면 앱 설정과 대상 서버 설정이 섞인다. 권장: 시간 동기화 콘솔의 "날짜와 시간" 탭 |
| D-4 | 테스트 노드 | DNS·DHCP·NFS·Samba·Tomcat·chrony 실측에는 일회용 노드(DB-01..03) 재등록이 필요하다. 없으면 해당 항목은 미검증으로 남는다 |
| D-5 | helper 재설치 시점 | Task D0 직후 1회. 그전까지 새 root 조회는 화면에 "권한 필요(헬퍼 갱신)" 로 보인다 |

---

## Phase B — 정보 구조 (결정 사항, 코드는 Phase C)

### 메뉴

- 좌측 메뉴 항목 수는 늘리지 않는다. 바뀌는 것은 이름 하나: `sysconf` → **"커널 파라미터 (고급)" / "Kernel parameters (advanced)"**(같은 `#/sysconf` 주소, 북마크 호환).
- `#/infra` **인프라 서비스**: 요약 화면 유지. 카드를 범주로 묶는다 — 접속(SSH) · 네트워크 서비스(DNS, DHCP, 시간 동기화) · 파일 공유(NFS, Samba) · 웹·WAS·DB(Nginx, Apache, Tomcat, MariaDB). 각 카드의 상세 버튼은 해당 콘솔 링크가 된다.
- `#/svc/<id>/<tab>` **서비스 콘솔**: 좌측 메뉴에서는 "인프라 서비스" 가 선택된 상태. 콘솔 안에 같은 범주의 서비스 전환 목록을 둔다(좌측 메뉴를 늘리지 않는 내부 탐색).
- 바로가기 호환: `#/infra?svc=<id>` 는 지금처럼 카드를 강조한다. `#/sysconf?tab=time` 은 `#/svc/time/clock` 으로 바꿔 보낸다.

### 수업 흐름

인프라 서비스 요약(설치·유닛·PID·포트) → 콘솔 개요(이 서비스가 지금 무엇을 하는가) → 객체 탭(영역·풀·공유·사이트…) → 상세 패널(출처 파일·실측 비교) → 편집기 / 터미널 / 로그 / 감사.

### 커널과 시간 재배치

| 기능 | 새 위치 | 데이터 계층 |
|---|---|---|
| `net.ipv4.ip_forward`, `net.ipv6.conf.all.forwarding` | 네트워크 → 라우팅 탭 상단 카드 | `/api/sysconf/sysctl?keys=…` + `sysctl.set` (같은 것) |
| TCP 관련(`tcp_syncookies`, `rp_filter`, `somaxconn`, `ip_local_port_range`, `icmp_echo_ignore_all`) | 네트워크 → 새 "고급" 탭 | 같음 |
| `vm.swappiness`, `vm.dirty_ratio` | 스토리지 → 스왑 탭 | 같음 |
| 시간대·현재 시각 | 시간 동기화 콘솔 → 날짜와 시간 (D-3) | `/api/sysconf/time` + `timezone.set` |
| NTP·chrony | 시간 동기화 콘솔 | `/api/infra/time` + `time.*` |
| 전체 sysctl 탐색·설정 | `#/sysconf` (이름 변경, sysctl 탭만) | 기존 그대로 |

### 콘솔별 탭 (서비스 특성에 맞춤 — 억지로 같은 탭을 만들지 않는다)

| 콘솔 | 탭 |
|---|---|
| `dns` | 개요 · 영역 · 레코드 · 질의·비교 · 검사 · 로그 |
| `dhcp` | 개요 · 주소 풀 · 임대 · 예약 · 로그 |
| `nfs` | 개요 · 공유(설정 ↔ 적용) · 연결과 마운트 · 로그 |
| `samba` | 개요 · 공유 · 사용자 · 세션·열린 파일 · 로그 |
| `nginx`, `apache` | 개요 · 사이트 · HTTP 실측 · 로그 |
| `tomcat` | 개요 · Connector · 애플리케이션 · 로그 |
| `ssh` | 개요 · 유효 설정 · Match·SFTP · 키 · 로그인·세션 |
| `time` | 개요 · 소스 · 날짜와 시간 · 로그 |
| `mariadb` | 개요 · 데이터베이스 · 계정·권한 · 연결 · 복제 · 로그 |

"설정"(편집기)은 탭이 아니라 상단 요약의 설정 파일 줄과 각 객체 상세 패널의 "이 항목의 파일 열기" 로 둔다.

### 출처 종류 (모든 데이터 묶음에 표시)

| 종류 | 뜻 | 예 |
|---|---|---|
| `config` 설정 파일 | 파일에 적힌 값 | `dhcpd.conf`, `/etc/exports`, sshd_config 원문 |
| `loaded` 적용된 설정 | 데몬·도구가 해석한 결과 | `sshd -T`, `named-checkconf -p`, `named-checkzone -D`, `testparm -s`, `exportfs -v`, `apache2ctl -S`, `nginx -T` |
| `runtime` 운영 데이터 | 지금 또는 기록된 운영 상태 | 임대 DB, smbstatus, PROCESSLIST, `ss` 연결, `who` |
| `probe` 실측 | LAC 가 대상 서버에서 직접 요청한 결과 | `dig`, `curl`, `chronyc tracking` |
| `history` 기록 | 과거 이벤트 | journal, `last`/`lastb` |

---

## Phase C — 공통 작업 공간

### Task C0: 간헐 실패 시험 원인 조사 (O-4)

**Files:** 조사만. 원인을 찾으면 `tests/test_editor.py` 또는 해당 코드 수정. 결과는 `PROJECT_STATUS.md` O-4 갱신.

- [ ] **Step 1:** 실패를 다시 만든다. `for i in $(seq 30); do .venv/bin/python -m pytest -q -p no:cacheprovider tests/test_editor.py -k remote_read_and_ansible_save || break; done`, 같은 것을 전체 `tests` 실행과 동시에 돌린 경우도 시도(부하 상황).
- [ ] **Step 2:** 실패하면 `r["checks"]` 의 실패 항목(`description`, `output`)을 출력하도록 assert 메시지만 보강해 원인을 본다. 시험 조건을 약하게 바꾸지 않는다.
- [ ] **Step 3:** 원인을 고치거나, 재현하지 못하면 시도 횟수와 조건을 O-4 에 적는다.
- [ ] **Step 4:** 커밋 `test: investigate intermittent remote editor save check (O-4)`.

### Task C1: 인프라 API 를 별도 모듈로 옮김 (동작 변경 없음)

**Files:**
- Create: `lac/web/infra_api.py`
- Modify: `lac/web/app.py` (처리기 `/api/infra*` 13개 삭제, `register` 호출 추가)
- Test: `tests/test_infra_api.py`

**Interfaces:**
- Produces: `def register(app, *, require, ex_for, runner_for, lang_of, traced, trace, read, listdir) -> None` — 지금 `create_app` 안의 지역 함수(`_read`, `_listdir`, `trace`, `traced`)를 인자로 받는다. 경로·응답 형식은 한 글자도 바꾸지 않는다.
- `GET /api/infra?only=<id>`: `services` 를 그 id 하나로 거른다(알 수 없는 id → 404). 계산은 그대로 하고 응답만 거른다.

- [ ] **Step 1: 실패하는 시험** — `test_infra_routes_registered`: `{r.path for r in app.routes}` 에 기존 13개 경로가 모두 있다. `test_infra_only_filters`: `/api/infra?only=ssh` → `[s["id"] for s in d["services"]] == ["ssh"]`, `?only=nope` → 404. `test_infra_remote_ok_prefix`: 원격 대상 헤더로 `/api/infra/time` 이 409 가 아니다(`tests/test_remote.py` 의 sshd fixture 재사용).
- [ ] **Step 2:** 실행해 `only` 시험이 실패하는지 확인.
- [ ] **Step 3:** 처리기를 그대로 옮기고 `only` 추가.
- [ ] **Step 4:** `pytest -q tests` 전체 통과, `git diff --stat` 에서 `app.py` 가 줄어든 만큼 `infra_api.py` 가 늘었는지 확인.
- [ ] **Step 5:** 커밋 `refactor(web): move infrastructure read routes to infra_api (no behaviour change)`.

### Task C2: 라우터 — 하위 경로와 콘솔 페이지 등록

**Files:**
- Modify: `lac/static/js/app.js` (`route()`, `PAGE`, `REMOTE_PAGES`), `lac/static/js/i18n.js`
- Modify: `lac/static/js/pages/audit.js` (`ctx.params.q` 받기 — 콘솔의 "감사 기록" 링크용)
- Test: `scripts/e2e_consoles.py` (Task F3 에서 만들 파일의 첫 시험부터 시작)

**Interfaces:**
- Produces: 페이지 `render(root, ctx)` 의 `ctx.sub: string[]` (예: `#/svc/dns/records?zone=lab.test` → `ctx.sub = ['dns','records']`, `ctx.params.zone = 'lab.test'`). 다른 페이지는 `ctx.sub` 를 무시한다.
- `PAGE.svc = { section: 'nav.s.system', icon: 'database', nav: 'infra' }` — 메뉴 강조는 `pg.nav || id`.
- 경로 표시: `시스템 / 인프라 서비스 / <서비스 이름>`, `document.title = '<서비스 이름> · LAC'`.
- `REMOTE_PAGES` 에 `'svc'` 추가(모든 콘솔 조회가 `/api/infra*` 와 기존 원격 지원 경로만 쓰므로).
- `#/sysconf?tab=time` → `history.replaceState` 로 `#/svc/time/clock`.

- [ ] **Step 1:** 시험 — 브라우저에서 `#/svc/ssh/effective` 를 열면 메뉴의 인프라 서비스가 강조되고 경로 표시에 SSH 가 보인다. 새로고침 후에도 같은 탭. `#/audit?q=dns.` 가 검색창에 채워진다.
- [ ] **Step 2–4:** 구현, `python3 scripts/check_i18n.py`, 시험 통과.
- [ ] **Step 5:** 커밋 `feat(ui): sub-paths for pages, service console route`.

### Task C3: 공통 작업 공간과 출처 칩

**Files:**
- Create: `lac/static/js/pages/svc.js`, `lac/static/js/svc/workspace.js`, `lac/static/js/svc/summary.js`, `lac/static/js/svc/prov.js`
- Modify: `lac/static/js/pages/infra.js` (카드의 패키지 → 유닛 → 포트 사슬을 `summary.js` 의 함수로 옮겨 양쪽에서 사용), `lac/static/css/app.css`

**Interfaces:**
- `summary.js`: `export function svcChain(s)` — 지금 `infra.js` `svcCard` 안의 사슬 렌더링을 그대로 옮긴 것. `export function svcState(s) -> [cls, i18nKey]` (지금의 `UNIT_ST` 판정).
- `prov.js`: `export function prov(kind)` → `span.badge.prov.prov-<kind>` + 툴팁 설명. kind ∈ `config | loaded | runtime | probe | history`.
- 서비스 모듈 계약 `lac/static/js/svc/<id>.js`:
  ```js
  export const meta = { id: 'dns', title: ['DNS (BIND9)', 'DNS (BIND9)'], units: ['named'], logUnits: ['named.service'] };
  export async function load(api) { /* 콘솔 데이터 */ }
  export const tabs = [{ id: 'zones', label: ['Zones', '영역'], icon: 'network', render(el, data, ws) {} }, …];
  ```
- `workspace.js`: `export function workspace(root, { mod, ctx }) -> { refresh(), destroy() }`. 그리는 것:
  1. 상단 요약 — `/api/infra?only=<id>` 의 패키지 버전·유닛 상태·PID·포트(`svcChain`), 설정 파일(열기/편집 = `openEditorModal`), 설정 검사(`infra.check`), 시작/중지/재시작/reload(`service.*`), 미설치면 설치(`package.install`). 대상 서버 이름은 상단 대상 칩이 이미 보여 준다.
  2. 탭 — 선택 탭을 `history.replaceState` 로 주소에 반영.
  3. 하단 — 데이터 출처(`sourceLine`), 로그(아래 `ws.logs`), "이 서비스의 감사 기록" 링크(`#/audit?q=<액션 접두어>`).
- `ws`(탭에 넘기는 도구): `ws.refresh()`, `ws.openFile(path, edit=false)`, `ws.action(opts)` (= `runAction({...opts, target: 고정된 대상})` 후 `refresh`), `ws.detail(title, body)` (= `drawer`), `ws.logs(el, { units, match, since })` (`/api/logs` 재사용), `ws.state` (`'not_installed'|'stopped'|'failed'|'running'`).
- 상태 규칙: `not_installed` 면 탭 대신 "미설치" 카드 + 설치 버튼. `stopped`/`failed` 면 탭은 보이되 `runtime`·`probe` 묶음은 "서비스가 실행 중이 아니어서 확인할 수 없음" 문구. 응답에 `error.status == 'permission_required'` 이면 "권한 필요" + 이유(헬퍼 갱신 / 원격 sudo 없음). 요청 순번 가드(`fleet.js` 의 `seq` 와 같은 방식)로 대상 전환 뒤 늦게 온 응답을 버린다.

- [ ] **Step 1:** 브라우저 시험(F3 파일) — `#/svc/xyz` 는 서비스 목록 카드, 미설치 fixture 는 설치 버튼과 "미설치", 중지 fixture 는 "실행 중이 아니어서 확인할 수 없음", `permission_required` fixture 는 빈 표가 아니라 "권한 필요".
- [ ] **Step 2–4:** 구현. `infra.js` 는 `svcChain` 을 import 해서 쓰고 화면이 이전과 같아야 한다(`scripts/ui_audit.py` 의 infra 스크린샷 비교).
- [ ] **Step 5:** 커밋 `feat(ui): common service workspace and data provenance chips`.

---

## Phase D — 서비스 콘솔

순서: D0(core 일괄) → DNS → DHCP → NFS → Samba → Nginx·Apache → Tomcat → SSH → 시간 → MariaDB → 커널 파라미터 재배치. 각 콘솔 작업의 마지막 단계에서 `infra.js` 의 해당 인라인 패널 함수를 **지운다**(옮긴 것이지 복사한 것이 아님). 지우기 전에 그 패널이 부르던 `runAction` id 가 콘솔에 모두 있는지 확인한다(아래 `test_consoles_keep_actions`).

### Task D0: core 일괄 변경 (helper 재설치 1회)

**Files:**
- Modify: `lac/core/actions/dhcp.py`, `lac/core/actions/dns.py`, `lac/core/actions/samba.py`, `lac/core/actions/web.py`(`MARIADB_SQL`), `lac/core/actions/tomcat.py`
- Modify: `lac/web/infra_api.py` (새 필드 연결; `samba.read` 단계 수 검사 `len(r.steps) == 2` 를 새 단계 수로)
- Test: `tests/test_service_parsers.py`, fixture 텍스트 `tests/fixtures/services/*.txt`

**Interfaces (기존 키는 유지 — 하위 호환):**
- `dhcp.parse_conf(text) -> {"globals": {opt: value}, "subnets": [{subnet, range, ranges, pools, routers, dns, lease_time, max_lease_time}], "hosts": [...], "unparsed": [str]}` — 중괄호 깊이를 세어 블록을 자른다. `shared-network`·`group` 안의 서브넷·host 도 찾고, 해석하지 못한 블록 머리(`failover peer` 등)는 `unparsed` 에 넣는다. `range` = 첫 범위(기존 화면용), `ranges` = 전부.
- `dhcp.parse_leases(text) -> [{..., "ends_ts": int|None, "starts_ts": int|None}]`, `dhcp.lease_time_basis(conf_text) -> "UTC"|"local"` (`db-time-format local;` 여부), `dhcp.lease_validity(lease, now_ts) -> "valid"|"expired"|"unknown"` (`ends never` → valid, 파싱 실패 → unknown). **"valid" 는 "dhcpd 기록상 유효" 이지 클라이언트 온라인이 아니다.**
- `dns.parse_zones(conf) -> [{zone, type, file, view: str|None, kind: "forward"|"reverse"}]` (`in-addr.arpa`/`ip6.arpa` → reverse). `dns.parse_soa(value) -> {mname, rname, serial, refresh, retry, expire, minimum}`.
- `samba.read` 단계 추가: `smbstatus -b`(세션), `smbstatus -L`(열린 파일), 둘 다 `ok_codes=(0, 1)`. `parse_smbstatus_sessions(text) -> [{pid, user, group, machine, protocol, encryption, signing}]`, `parse_smbstatus_locks(text) -> [{pid, user_id, mode, rw, path, name, time}]`. `--json` 은 대상 서버의 Samba 버전에서 지원되는지 구현 전에 확인한다(Ubuntu 22.04 기본 4.15 에서는 쓰지 않는 것을 기본으로). 텍스트 파싱이면 열 제목으로 위치를 찾는다.
- `web.MARIADB_SQL` 끝에 추가(기존 인덱스 유지): `SELECT ID, USER, HOST, DB, COMMAND, TIME, STATE FROM information_schema.PROCESSLIST` (**`INFO` 열 = 질의 본문은 읽지 않는다**). 복제 상태는 별도 단계로 `SHOW REPLICA STATUS` 를 열 제목과 함께(`-N` 없이) 실행해 `parse_replica(text) -> None|{io_running, sql_running, master_host, seconds_behind, last_error}`; 결과가 비면 `None` = "구성 안 됨". 문법은 구현 전에 MariaDB 10.6 문서로 확인한다.
- 새 액션 `tomcat.read` (`risk="read"`, `readonly=True`, `privileged=True`, `helper=True`, `params=[]`, 단계 `cat /etc/tomcat9/server.xml`). `tomcat.parse_connectors(xml) -> [{port, protocol, address, ssl, redirect_port}]` — `xml.etree.ElementTree`(표준 라이브러리), 파싱 실패 → `ValueError` → 화면 "해석하지 못함". 이 액션에는 `remote` 가 필요 없다(읽기는 runner 가 `sudo -n` 으로 실행).

- [ ] **Step 1: 실패하는 시험** (fixture 는 실제 도구 출력 형식을 따른다. 출처를 fixture 파일 첫 줄 주석에 적는다):
  - `test_dhcp_parse_nested_pool_keeps_options`: `subnet { pool { range …; } option routers 10.0.0.1; }` → routers 가 남고 `ranges` 에 pool 범위.
  - `test_dhcp_parse_shared_network_and_globals`: 전역 `default-lease-time 600; max-lease-time 7200; option domain-name-servers …` 가 `globals` 에, shared-network 안 서브넷 2개.
  - `test_dhcp_unparsed_reported`: `failover peer "x" { … }` → `unparsed` 에 들어감.
  - `test_lease_validity_utc_and_local_format`: UTC 기본 `ends 4 2026/12/12 01:00:00;` 와 `db-time-format local` 의 `ends epoch 1765501200; # …` 둘 다 epoch 로, 경계 1초 전/후 valid/expired, `ends never` valid.
  - `test_dns_parse_zones_with_views`: view 2개에 같은 영역 → 2개, 각각 view 이름. reverse 판별.
  - `test_dns_parse_soa`: 괄호 여러 줄이 아닌 `-D` 정규화 한 줄 SOA → serial 정수.
  - `test_samba_sessions_and_locks_parse`, `test_mariadb_replica_none_when_empty`, `test_tomcat_connectors_parse`, `test_tomcat_read_is_readonly_helper_action`(`R.REGISTRY["tomcat.read"].readonly and .helper`).
  - `test_dhcp_parse_conf_backward_compatible`: 기존 `tests` 의 DHCP 기대값이 그대로.
- [ ] **Step 2:** 실행 → 실패 확인.
- [ ] **Step 3:** 구현. 기존 Action 의 동작(계획·검증)은 바꾸지 않는다.
- [ ] **Step 4:** `pytest -q tests` 전체 통과.
- [ ] **Step 5:** 커밋 `feat(core): service read extensions for consoles (one helper reinstall)`. **사용자에게 helper 재설치를 요청하고**, 재설치 후 `.venv/bin/python scripts/verify_privileged.py --only infra` 결과를 기록한다.

### Task D1: DNS 콘솔

**Files:** Create `lac/static/js/svc/dns.js`; Modify `lac/web/infra_api.py`, `lac/static/js/pages/infra.js`(인라인 DNS 패널 삭제); Test `tests/test_infra_api.py`, F3 브라우저 시험.

**Interfaces:**
- `GET /api/infra/dns` 응답에 영역마다 `view`, `kind`, `soa`(파일 기준) 추가(D0 파서).
- 새 `GET /api/infra/dns/compare?zone=&name=&type=&server=127.0.0.1` → `{"file": [values from named-checkzone -D], "answer": {"status", "values", "server"}, "match": "same"|"differs"|"no_answer"|"not_in_file", "_source"}`. 입력 검증은 기존 `/dns/query` 와 같은 함수 재사용. 영역의 `SOA` 를 물으면 "파일 serial ↔ 응답 serial" 비교가 된다.
- 탭: 개요(영역 수 정/역방향, 검사 결과 `named-checkconf -z`) · 영역(트리: 정방향 / 역방향 / 보조 / 내장, 각 영역의 파일·형식·serial·`prov('loaded')`) · 레코드(dataTable: 이름·유형·값·TTL·LAC/직접 작성, 행 → 상세 패널: 출처 파일 열기, "실제 응답과 비교" 버튼) · 질의·비교(기존 질의 상자 + 비교 결과, `prov('probe')`) · 검사 · 로그(`named.service`).
- 금지: 보조 영역에 레코드를 지어내지 않는다("보조 영역: 레코드는 주 서버에서 전송받음 — 파일 형식에 따라 표시하지 않음"). view 가 있으면 "view 구성: 읽기만 지원" 띠. systemd-resolved(127.0.0.53)와 BIND 를 구분해 질의 서버 기본값은 127.0.0.1, 응답 서버를 결과에 표시.

- [ ] **Step 1:** 시험 — `test_dns_compare_same_and_differs`(가짜 executor: checkzone 덤프와 dig 응답이 같음/다름/NXDOMAIN), `test_dns_compare_rejects_bad_input`(400), 브라우저: 레코드 행 → 상세 → 비교 → "같음" 표시(fixture).
- [ ] **Step 2–4:** 구현·통과. `test_consoles_keep_actions` 에 DNS 액션(`dns.zone_add`, `dns.zone_remove`, `dns.record_add`, `dns.record_remove`) 추가.
- [ ] **Step 5:** 커밋 `feat(dns): DNS console — zones, records, file vs answer`.

### Task D2: DHCP 콘솔

**Files:** Create `lac/static/js/svc/dhcp.js`; Modify `lac/web/infra_api.py`, `infra.js`.

**Interfaces:**
- `GET /api/infra/dhcp` 추가 필드: `globals`, `unparsed`, `time_basis`, `now`(대상 서버 `date +%s`), 임대마다 `validity`, 서브넷마다 `stats: {size, reserved_in_range, valid_leases, free} | null` 과 `stats_reason`. **`stats` 는 서브넷의 모든 범위를 해석했고 `unparsed` 가 비었고 failover 가 없을 때만 계산**, 아니면 `null` + 이유.
- 새 `GET /api/infra/dhcp/events?since=-1h` → `{"events": [{"ts", "type", "ip", "mac", "via", "raw"}], "_source"}` — 기존 `QO.journal(ex, "isc-dhcp-server.service", …)` 결과에서 `DHCP(DISCOVER|OFFER|REQUEST|ACK|NAK|RELEASE|DECLINE|INFORM)` 줄만 해석. 저널을 읽을 권한이 없으면 `error.status = "permission_required"`.
- 탭: 개요(서비스, `INTERFACESv4`, 검사, 전역 옵션, 서브넷별 사용 현황 또는 "계산 불가: 이유") · 주소 풀(서브넷 → 범위 → 옵션, 행 → `dhcpd.conf` 열기) · 임대(dataTable: IP·MAC·호스트명·시작·만료(대상 서버 시각대로 변환 + "UTC 기록" 표시)·"기록상 유효/만료" — **"온라인" 이라는 말을 쓰지 않는다**) · 예약 · 로그(이벤트 표 + 원문).
- Kea·dnsmasq 가 설치돼 있으면(`dpkg-query`) "이 콘솔은 isc-dhcp-server 만 지원" 띠.

- [ ] **Step 1:** 시험 — `test_dhcp_stats_only_when_fully_parsed`, `test_dhcp_events_parse`(실제 dhcpd 로그 형식 fixture), `test_dhcp_5000_leases_page`(브라우저 fixture: 첫 페이지 300행 + "더 보기"), `test_dhcp_events_permission_required_is_not_empty`.
- [ ] **Step 2–5:** 구현·통과·인라인 패널 삭제·커밋 `feat(dhcp): DHCP console — pools, leases (validity), reservations, events`.

### Task D3: NFS 콘솔

**Interfaces:**
- `GET /api/infra/nfs` 추가 `compare: [{path, client, state: "both"|"config_only"|"active_only", config_options, active_options}]` (기존 `configured` 와 `active` 로 웹 계층에서 계산), 옵션 분해 `rw/ro`, `root_squash/no_root_squash/all_squash`, `sync/async`.
- 탭: 개요 · 공유(설정 ↔ 적용 비교, `prov('config')`/`prov('loaded')`) · 연결과 마운트(2049/tcp 연결 = "지금 TCP 세션이 있는 주소" `prov('runtime')`, 이 서버의 NFS 마운트 = 클라이언트 쪽 데이터, **"다른 서버의 마운트 상태는 이 서버에서 확인할 수 없음"** 고정 문구) · 로그(`nfs-server.service`, `rpc-mountd.service`).
- [ ] 시험 `test_nfs_compare_states` (세 상태 모두), 브라우저 fixture. 커밋 `feat(nfs): NFS console — config vs active exports, connections`.

### Task D4: Samba 콘솔

**Interfaces:**
- `GET /api/infra/samba` 추가 `sessions`, `locks` (D0). 공유마다 `path` 의 Linux 권한은 **기존 `/api/files/detail?path=`** 를 상세 패널에서 불러 보여 주고 "파일과 권한에서 열기" 링크 `#/permissions?path=<dir>`.
- 탭: 개요 · 공유(유효 매개변수: path, read only, valid users, write list, guest ok, browseable — `prov('loaded')`) · 사용자(pdbedit) · 세션·열린 파일(`prov('runtime')`; **설정된 허용 사용자와 지금 연결된 사용자를 다른 표로**) · 로그(`smbd.service`, `/var/log/samba/log.smbd` 는 `/api/logs/file`).
- [ ] 시험 `test_samba_sessions_permission_required_is_not_empty`, 브라우저 fixture(세션 2개, 열린 파일 1개). 커밋 `feat(samba): Samba console — shares, sessions, open files, path permissions`.

### Task D5: Nginx · Apache 콘솔

**Interfaces:**
- 공통 함수(웹 계층) `tls_info(ex, cert_path) -> {"not_after", "days_left", "subject"} | {"error"}` — `openssl x509 -noout -enddate -subject -in PATH`(공개 인증서, 일반 권한). Nginx 는 덤프의 `ssl_certificate`, Apache 는 사이트 파일의 `SSLEngine`·`SSLCertificateFile` 에서 경로를 얻는다.
- 사이트마다 `logs: {access, error}`(설정에서 읽은 경로, 없으면 배포판 기본값을 "기본값" 표시와 함께).
- 탭: 개요 · 사이트(dataTable, 상세: listen, server_name/ServerName·Alias, root, 프록시 대상 `prov('loaded')`, TLS 상태, 파일 열기) · HTTP 실측(기존 `/api/infra/http`; 프록시 대상마다 "대상 서버에서 요청" 버튼, 결과는 `prov('probe')` 로 **설정과 다른 칸**) · 로그.
- 금지: ProxyPass/proxy_pass 가 있다는 이유로 "연결됨" 을 표시하지 않는다. 실측 전에는 "확인 안 함".
- [ ] 시험 `test_tls_info_parse`, `test_proxy_not_shown_as_connected`(브라우저: 실측 전 문구). 커밋 `feat(web): Nginx and Apache consoles — sites, TLS, probes`.

### Task D6: Tomcat 콘솔

**Interfaces:** `GET /api/infra/tomcat` 추가 `connectors`(D0 `tomcat.read`), `version`(카탈로그의 패키지 버전). 앱마다 "HTTP 실측" = `/api/infra/http?url=http://127.0.0.1:<http connector>/<app>/`. 탭: 개요 · Connector · 애플리케이션(배포·해제 = 기존 액션, WAR/압축 해제 상태) · 로그(`tomcat9.service`). Tomcat Manager API·`tomcat-users.xml` 은 쓰지 않는다(자격 증명). 지원 범위 "tomcat9(Ubuntu 22.04)" 표시.
- [ ] 시험 `test_tomcat_connectors_endpoint`, `permission_required` 처리. 커밋 `feat(tomcat): Tomcat console — connectors, applications, probes`.

### Task D7: SSH/SFTP 콘솔

**Interfaces:**
- 새 `GET /api/infra/ssh/sessions` → `{"logins": [{user, tty, from, since}], "tcp": [{peer, local}], "_source"}` — `who` 와 `ss -Htn state established '( sport = :PORT )'`(PORT 는 `sshd -T` 의 port, 일반 권한).
- 탭: 개요(리스닝: `sshd -T` 의 listenaddress·port ↔ `ss` 실제 LISTEN) · 유효 설정(표: 키 · 파일의 값(`config`) · 유효 값(`loaded`) · 다르면 표시, 사용자 지정 `-C user=` 로 Match 적용 결과) · Match·SFTP(기존 chroot 검사 재사용) · 키(사용자 선택 → 기존 `/api/users/{name}/keys`, `sshkey.add/remove`) · 로그인·세션(기존 `/api/logs/logins` + sessions).
- 안전: 설정 변경은 기존 `ssh.setting_set` 의 가드·`sshd -t` 를 그대로. 콘솔에서 `sshd_config` 를 직접 쓰는 단추를 만들지 않는다(편집기만).
- [ ] 시험 `test_ssh_sessions_parse`, 브라우저(유효 설정 차이 표시 fixture). 커밋 `feat(ssh): SSH/SFTP console — effective vs file, keys, sessions`.

### Task D8: 시간 동기화 콘솔 (+ 날짜와 시간)

**Interfaces:** 기존 `/api/infra/time` + `/api/sysconf/time` 그대로. 탭: 개요(데몬, NTP 동기화 여부, 마지막 동기화) · 소스(timesyncd: 서버·오프셋·지연·폴링 / chrony: sources·tracking — **두 데몬의 값을 같은 열에 억지로 맞추지 않는다**, 단위 그대로 표시) · 날짜와 시간(시간대·현재 시각, `timezone.set` — D-3) · 로그(`systemd-timesyncd.service` 또는 `chrony.service`). `sysconf.js` 의 시간 탭 코드는 이 탭으로 옮기고 지운다.
- [ ] 시험 `test_time_units_kept`(chrony 초 단위 vs timesyncd ms/us 문자열을 그대로), 브라우저. 커밋 `feat(time): time sync console with date and time zone`.

### Task D9: MariaDB 콘솔

**Interfaces:** `GET /api/infra/mariadb` 추가 `connections`(PROCESSLIST, 질의 본문 없음), `replica`(`None` = 구성 안 됨). 탭: 개요(버전, bind·port ↔ `ss` LISTEN, Uptime, Threads_connected) · 데이터베이스(생성·삭제 = 기존 액션) · 계정·권한(기존) · 연결(사용자·호스트·DB·명령·시간) · 복제(Galera wsrep 값 / 일반 복제 / **"구성 안 됨"** — 정상이라고 하지 않음) · 로그(`mariadb.service`). 권한 부족이면 "권한 필요" 이고 0 이 아니다.
- [ ] 시험 `test_mariadb_replica_not_configured_is_not_ok`, `test_mariadb_processlist_has_no_query_text`(응답 JSON 에 `INFO` 없음). 커밋 `feat(mariadb): MariaDB console — connections, replication state`.

### Task D10: 커널 파라미터 재배치

**Files:** Create `lac/static/js/sysctl-card.js`; Modify `lac/static/js/pages/network.js`, `storage.js`, `sysconf.js`, `lac/web/app.py`(`/api/sysconf/sysctl?keys=`), `i18n.js`.

**Interfaces:**
- `GET /api/sysconf/sysctl?keys=a,b` → 그 키들만(정확히 일치, 각 키는 기존 `KEY_RE` 로 검증, 최대 20개). 웹 계층에서 기존 `SC.state(ex, q)` 결과를 걸러 만든다(core 변경 없음).
- `sysctl-card.js`: `export function sysctlCard({ title, keys, help })` → 표(키·실제 값·부팅 값·차이) + 기존 `sysctl.set`/`sysctl.unpersist` 버튼. 네트워크 라우팅 탭(ip_forward 2개), 네트워크 새 "고급" 탭(TCP 키 5개), 스토리지 스왑 탭(swappiness, dirty_ratio)에 넣는다.
- `#/sysconf`: 이름 변경, sysctl 탭만, 각 키 옆에 "관련 화면" 링크.
- [ ] 시험 `test_sysctl_keys_exact`, 브라우저(세 위치에서 같은 값). 커밋 `feat(ui): place kernel parameters where they are used`.

### 공통 시험 `test_consoles_keep_actions`

`tests/test_consoles.py`: 작업 시작 전 `infra.js` 와 `sysconf.js` 가 부르던 `runAction({ action: '…' })` id 목록을 상수로 고정하고, 작업 후 `lac/static/js/svc/*.js`·`pages/*.js` 전체에서 모두 찾아지는지 확인한다(기능이 사라지지 않았다는 증거). 목록을 줄여서 통과시키지 않는다.

---

## Phase E — 디자인 통합

### Task E1: HADS 로 콘솔 시각 정리

- Juice 는 D-2 승인 전에는 호출하지 않는다. 승인되면 요구사항 §19 의 5개 화면만, 이미 구현된 데이터 구조를 브리프에 넣어 요청하고 결과는 `docs/design-system/juice/` 에 원본 보존, 통합은 HADS 토큰으로.
- 출처 칩·콘솔 머리 같은 재사용 패턴은 `lac/static/hn/hn-components.css` 에 넣고 `python3 scripts/build_design_package.py` 로 패키지를 다시 만든다(`tests/test_design_package.py`).
- 확인: `scripts/ux_shots.py`(110 % 포함), 내부 넘침 검사(`~/lac-v1.1-evidence/tools/inner_overflow.py` 방식을 `e2e_consoles.py` 에 포함).
- 커밋 `feat(design): service consoles on HADS`.

---

## Phase F — 실제 검증

### Task F1: 관리 서버 읽기 비교 (변경 없음)

`scripts/compare_consoles.py`(새로, 읽기 전용): SSH(`sshd -T` 의 주요 키, `who`), Apache(`apache2ctl -S`), Nginx(`nginx -T` 의 server_name·listen), MariaDB(`SHOW DATABASES`, PROCESSLIST 행 수 — 시점 차이 허용), 시간(`timedatectl timesync-status`)을 콘솔 API 결과와 의미 단위로 비교해 표로 출력. 문자열이 아니라 값 단위로 비교하고, 시점이 다른 값(연결 수 등)은 "시점 차이" 로 분류한다. root 조회는 helper 재설치 후에만 실행.

### Task F2: 테스트 노드 실측 (D-4 승인 시)

기존 `scripts/verify_dns.py`, `verify_dhcp.py`(veth + netns 격리 유지), `verify_nfs.py`, `verify_samba.py`, `verify_tomcat.py`, `verify_time.py` 끝에 콘솔 API 확인 단계를 추가한다(예: DNS 레코드 추가 후 `/api/infra/dns/compare` 가 `same`, DHCP 임대 후 `validity == "valid"` 이고 이벤트에 DHCPACK, Samba smbclient 접속 중 `sessions` 에 그 사용자). 노드가 없으면 실행하지 않고 미검증으로 기록한다.

### Task F3: 브라우저 시험 `scripts/e2e_consoles.py`

`scripts/e2e_fleet.py` 와 같은 방식(임시 인스턴스, 임시 sshd, 시스템 변경 없음). 콘솔마다: 경로 진입·새로고침 유지, 탭 전환, 표 행 선택 → 상세 패널, 편집기 열기(읽기), 상태 4종 fixture(미설치·중지·권한 필요·연결 불가), 콘솔을 연 채 대상 전환 시 이전 데이터 없음. 화면 6종 × ko/en × light/dark, 110 % 배율, JS 오류 0, 넘침 0, 12 px 미만 글자 0. fixture 스크린샷은 `fixture-*.png`.

### Task F4: 회귀·보안·Trust Center

- `pytest -q tests`, `python3 scripts/check_i18n.py`, `scripts/ui_audit.py`(PAGES 에 콘솔 경로 추가), `scripts/e2e_fleet.py`.
- helper 재설치 후 `verify_privileged.py --only infra` 와 새 읽기 액션 확인.
- `scripts/security/run_sast.sh` → 새 지적 분석. 커밋 뒤 `release_hashes.py`, `docs/security-evidence/assurance.json`·`SHA256SUMS` 를 **실행한 검사만** 반영해 갱신. 그 전까지 O-1 은 미해결로 둔다.

---

## Phase G — 문서와 로컬 커밋

### Task G1

- 새 `docs/SERVICE_CONSOLES.md`(사용자·강사용: 화면 구조, 출처 종류, 서비스별 탭, 수업 예시, 제한 사항), `docs/INSTRUCTOR_GUIDE.md` 수업 흐름 갱신.
- `CHANGELOG.md`(D-1 의 버전 이름으로 "미게시"), `PROJECT_STATUS.md`(서비스별 행: 로컬 실측 / 테스트 노드 실측 / fixture / 미검증 구분), `ARCHITECTURE.md`(svc 계약, infra_api, D0), `README.md`, `CLAUDE.md`(콘솔 규칙 2줄).
- 최종 보고는 요구사항 §27 형식, 한국어. Push·Tag·Release 는 하지 않는다.

---

## 자체 점검 (계획 작성 시)

- 요구사항 §3–§26 의 각 항목 → 위 작업 대응: §3 Phase B·C3·D 패널 이동 / §4 Phase B 탭 표 / §5 D10·D8 / §6 D2 / §7 D1 / §8 D3 / §9 D4 / §10 D5 / §11 D6 / §12 D9 / §13 D7 / §14 D8 / §15 C3 / §16 C3 `ws.openFile` / §17 출처 칩 + 각 콘솔의 관계 표시(설정 사슬은 `config`/`loaded`, 실측은 `probe`) / §18–20 E1·F3 / §21 Global Constraints·D0 / §22 F1·F2 / §23 Global Constraints·F2 / §24 F3·F4 / §25 순서 / §26 F·G.
- 남은 공백: §17 의 "실제 연결" 시각화(예: Apache → 백엔드 실측 선)는 실측 결과가 있을 때만 그린다. 별도 그래프 라이브러리는 쓰지 않는다(기존 `infra-chain` 형태 재사용).
