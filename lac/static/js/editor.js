// Configuration / text editor (v1.1). One component, used by Files & permissions (inline tab), Infrastructure services and the
// Live topology (full-screen modal). Reads with GET /api/editor/open on the server the file was opened on, saves only through
// the file.save_text action (preview → guards → helper/Ansible → verification → audit). Saving never reloads a service: the
// configuration check and "apply" are separate buttons that run their own actions.
import { every } from './visible.js';
import { api } from './api.js';
import { t, addStrings } from './i18n.js';
import { h, clear, icon, fmt, toast, cmdLine, shq, modal, confirmBox, copyText } from './ui.js';
import { runAction } from './actions.js';
import { pick, MODES, LABELS } from './syntax.js';

addStrings({
  'ed.unread': ['Current file unknown. Showing the last read and keeping your draft.', '현재 파일 미확인 · 마지막으로 읽은 내용과 작성 중인 편집을 유지합니다.'],
  'ed.updated': ['External change read from disk', '외부 변경을 디스크에서 다시 읽었습니다'],
  'ed.edit': ['Edit', '편집'], 'ed.stop_edit': ['Read-only', '읽기 전용'], 'ed.save': ['Save', '저장'], 'ed.reload': ['Reload from disk', '디스크에서 다시 불러오기'],
  'ed.undo': ['Undo (Ctrl+Z)', '실행 취소 (Ctrl+Z)'], 'ed.redo': ['Redo (Ctrl+Shift+Z)', '다시 실행 (Ctrl+Shift+Z)'], 'ed.search': ['Find / replace (Ctrl+F)', '찾기 / 바꾸기 (Ctrl+F)'],
  'ed.wrap': ['Wrap long lines', '긴 줄 줄바꿈'], 'ed.indent': ['Indentation', '들여쓰기'], 'ed.tab': ['Tab', '탭'], 'ed.spaces': ['{n} spaces', '공백 {n}칸'],
  'ed.check': ['Check text', '내용 검사'], 'ed.diff': ['Compare changes', '변경 비교'], 'ed.full': ['Full screen', '전체 화면'], 'ed.exit_full': ['Exit full screen (Esc)', '전체 화면 끝내기 (Esc)'],
  'ed.dirty': ['Unsaved changes', '저장 안 됨'], 'ed.clean': ['Saved', '저장됨'], 'ed.readonly': ['Read-only', '읽기 전용'], 'ed.ln': ['Ln {l}, Col {c}', '줄 {l}, 열 {c}'],
  'ed.lines': ['{n} lines', '{n}줄'], 'ed.copy_path': ['Copy path', '경로 복사'], 'ed.loading': ['Opening the file on {s}…', '{s} 에서 파일을 여는 중…'],
  'ed.acc.direct': ['Editable · as {u}', '편집 가능 · {u} 권한'], 'ed.acc.helper': ['Editable · root helper (allow-listed)', '편집 가능 · root 헬퍼 (허용 목록)'],
  'ed.acc.remote': ['Editable · remote, as {u}', '편집 가능 · 원격, {u} 권한'], 'ed.acc.remote_sudo': ['Editable · remote sudo (Ansible --become)', '편집 가능 · 원격 sudo (Ansible --become)'],
  'ed.acc.read_only': ['Read-only', '읽기 전용'], 'ed.acc.none': ['Cannot be opened', '열 수 없음'],
  'ed.reason.system_not_allowed': ['System file outside the editor allow-list. LAC edits only the service configuration files it can check (nginx, apache, sshd, samba, bind, dhcp, nfs, chrony, mariadb, tomcat, systemd units, sysctl, /var/www/html).',
    '편집 허용 목록 밖의 시스템 파일입니다. LAC 는 검사할 수 있는 서비스 설정 파일(nginx, apache, sshd, samba, bind, dhcp, nfs, chrony, mariadb, tomcat, systemd 유닛, sysctl, /var/www/html)만 편집합니다.'],
  'ed.reason.network_rollback': ['Network configuration: change it on the Network page, which arms an automatic rollback so a mistake cannot cut you off.', '네트워크 설정입니다: 실수로 접속이 끊기지 않도록 자동 롤백을 거는 네트워크 화면에서 바꾸세요.'],
  'ed.reason.firewall_rollback': ['Firewall rules: change them on the Firewall page (automatic rollback).', '방화벽 규칙입니다: 방화벽 화면에서 바꾸세요 (자동 롤백).'],
  'ed.reason.boot_risk': ['A wrong line here can stop the machine from booting. Use the Storage page (it checks entries with findmnt --verify).', '이 파일의 잘못된 줄은 부팅을 막을 수 있습니다. 저장소 화면을 쓰세요 (findmnt --verify 로 검사).'],
  'ed.reason.use_accounts': ['Account database: use the Users / Groups pages.', '계정 데이터베이스입니다: 사용자 / 그룹 화면을 쓰세요.'],
  'ed.reason.auth_stack': ['Authentication stack (PAM): a mistake can lock every login. Read-only in LAC.', '인증 스택(PAM)입니다: 실수하면 모든 로그인이 막힐 수 있어 LAC 에서는 읽기 전용입니다.'],
  'ed.reason.name_resolution': ['Name resolution of this machine: read-only in LAC.', '이 컴퓨터의 이름 해석 설정입니다: LAC 에서는 읽기 전용입니다.'],
  'ed.reason.not_owner': ['Owned by another account. LAC writes other accounts\' files only for allow-listed system configuration.', '다른 계정 소유입니다. LAC 는 허용 목록의 시스템 설정이 아닌 다른 계정의 파일은 쓰지 않습니다.'],
  'ed.reason.not_writable': ['The file or its folder is not writable for this account.', '이 계정이 파일 또는 그 폴더에 쓸 수 없습니다.'],
  'ed.reason.hardlinks': ['The file has several hard links: replacing it would split them.', '하드 링크가 여러 개라 교체하면 링크가 끊어집니다.'],
  'ed.reason.mixed_eol': ['Mixed CRLF/LF line endings: saving would change them.', 'CRLF/LF 줄바꿈이 섞여 있어 저장하면 바뀝니다.'],
  'ed.reason.remote_xattr': ['Extended attributes/ACLs: a remote save (Ansible copy) would not keep them.', '확장 속성/ACL 이 있어 원격 저장(Ansible copy)으로는 보존되지 않습니다.'],
  'ed.reason.no_sudo': ['The SSH account has no passwordless sudo on this server (connection test).', '이 서버의 SSH 계정에 비밀번호 없는 sudo 가 없습니다 (연결 테스트 결과).'],
  'ed.err.protected': ['Protected file: credentials, private keys, password databases, LAC\'s own data and /proc /sys /dev are never shown.', '보호된 파일: 자격증명, 개인키, 비밀번호 DB, LAC 자체 데이터, /proc /sys /dev 는 표시하지 않습니다.'],
  'ed.err.symlink': ['This path is (or goes through) a symbolic link. The editor opens only real paths, so a link cannot redirect a save.', '이 경로는 심볼릭 링크(또는 링크를 거치는 경로)입니다. 링크가 저장 대상을 바꾸지 못하도록 편집기는 실제 경로만 엽니다.'],
  'ed.err.not_found': ['The file does not exist on this server.', '이 서버에 파일이 없습니다.'],
  'ed.err.permission_denied': ['Permission denied for {u}. The editor reads with the account\'s own permission (never as root).', '{u} 에게 읽기 권한이 없습니다. 편집기는 계정 자체 권한으로만 읽습니다 (root 로 읽지 않음).'],
  'ed.err.not_regular': ['Not a regular file (folder, device, FIFO or socket).', '일반 파일이 아닙니다 (폴더, 장치, FIFO, 소켓).'],
  'ed.err.too_large': ['Larger than {n}: open it in the terminal (less, vi).', '{n} 보다 큽니다: 터미널에서 여세요 (less, vi).'],
  'ed.err.binary': ['Binary file (contains NUL bytes).', '바이너리 파일입니다 (NUL 바이트 포함).'],
  'ed.err.encoding': ['Not UTF-8 text. LAC never converts an encoding silently.', 'UTF-8 텍스트가 아닙니다. LAC 는 인코딩을 몰래 바꾸지 않습니다.'],
  'ed.err.private_key': ['Contains a private key: not shown.', '개인키가 들어 있어 표시하지 않습니다.'],
  'ed.err.changed': ['The file changed while it was being read. Try again.', '읽는 동안 파일이 바뀌었습니다. 다시 시도하세요.'],
  'ed.err.os_error': ['The system refused to open this path ({d}).', '시스템이 이 경로 열기를 거부했습니다 ({d}).'],
  'ed.err.remote_reader': ['The remote server could not run the reader (python3 -I).', '원격 서버에서 읽기 도구(python3 -I)를 실행할 수 없습니다.'],
  'ed.open_real': ['Open the real file', '실제 파일 열기'],
  'ed.helper_outdated': ['The installed root helper does not match this LAC version: saving this system file will be refused until the administrator runs sudo bash scripts/setup-privileged.sh.',
    '설치된 root 헬퍼가 이 LAC 버전과 다릅니다: 관리자가 sudo bash scripts/setup-privileged.sh 를 실행하기 전까지 이 시스템 파일 저장은 거부됩니다.'],
  'ed.helper_missing': ['The root helper is not installed: saving system files is not possible here.', 'root 헬퍼가 설치되지 않아 시스템 파일을 저장할 수 없습니다.'],
  'ed.save_title': ['Save {name}', '{name} 저장'], 'ed.save_intro': ['Review the change. Saving writes only this file on {s}; no service is reloaded.', '변경을 확인하세요. 저장은 {s} 의 이 파일만 씁니다. 서비스는 다시 읽지 않습니다.'],
  'ed.diff_sum': ['+{a} −{d} lines', '+{a} −{d} 줄'], 'ed.diff_more': ['… {n} more lines', '… {n}줄 더 있음'], 'ed.no_changes': ['No changes.', '변경 없음.'],
  'ed.conflict': ['The file changed on disk after you opened it (e.g. a student edited it in the terminal). Nothing was saved.', '연 뒤에 디스크의 파일이 바뀌었습니다 (예: 학생이 터미널에서 수정). 저장하지 않았습니다.'],
  'ed.conflict_compare': ['Compare disk ↔ my edit', '디스크 ↔ 내 편집 비교'], 'ed.conflict_take_disk': ['Load disk version (drop my edit)', '디스크 버전 불러오기 (내 편집 버림)'],
  'ed.conflict_rebase': ['Keep my text, base it on the disk version', '내 텍스트 유지, 디스크 버전 기준으로 다시 저장'],
  'ed.next': ['Saved — the service still runs with its old configuration', '저장됨 — 서비스는 아직 이전 설정으로 실행 중'],
  'ed.next_p': ['Check the whole active configuration first, then apply it yourself. LAC does not reload or restart anything on save.', '먼저 실제 활성 구성 전체를 검사한 뒤 직접 적용하세요. LAC 는 저장할 때 아무것도 reload/restart 하지 않습니다.'],
  'ed.apply_wait': ['Apply becomes available after the configuration check passes.', '설정 검사를 통과하면 적용할 수 있습니다.'],
  'ed.apply_ok': ['Check passed: the service can load this configuration.', '검사 통과: 서비스가 이 설정을 읽을 수 있습니다.'],
  'ed.apply_blocked': ['Check result: {s}. Not applied — fix the file, save and check again (the service keeps the old configuration).', '검사 결과: {s}. 적용하지 않음 — 파일을 고쳐 저장한 뒤 다시 검사하세요 (서비스는 이전 설정을 유지).'],
  'ed.run_check': ['Check active configuration ({c})', '활성 구성 검사 ({c})'], 'ed.apply_reload': ['Apply: reload {u}', '적용: {u} reload'], 'ed.apply_restart': ['Apply: restart {u} (it cannot reload)', '적용: {u} restart (reload 불가)'],
  'ed.daemon_reload': ['Apply: systemctl daemon-reload', '적용: systemctl daemon-reload'],
  'ed.check_scope_active': ['Scope: the ACTIVE configuration on {s} after saving (the program reads every included file), not just this file.', '검사 범위: 저장 후 {s} 의 실제 활성 구성 전체 (포함된 모든 파일), 이 파일만이 아닙니다.'],
  'ed.check_scope_candidate': ['Scope: the text in the editor (a private temporary copy), before saving.', '검사 범위: 편집기의 텍스트 (임시 사본), 저장 전.'],
  'ed.check_none': ['No pre-save checker for this file type. Save, then run the program\'s own check on the active configuration.', '이 파일 형식은 저장 전 검사기가 없습니다. 저장한 뒤 프로그램 자체 검사로 활성 구성을 확인하세요.'],
  'ed.cli_verify': ['Verify from the CLI', 'CLI 로 확인'], 'ed.discard_q': ['Discard the unsaved changes in {name}?', '{name} 의 저장하지 않은 변경을 버릴까요?'], 'ed.discard': ['Discard', '버리기'],
  'ed.esc_tab': ['Tab indents. Press Esc then Tab to move the focus out of the editor.', 'Tab 은 들여쓰기입니다. 편집기 밖으로 포커스를 옮기려면 Esc 다음 Tab.'],
  'ed.open_in_files': ['Show in Files & permissions', '파일과 권한에서 보기'], 'ed.mixed': ['mixed', '혼합'],
  'ed.file_on': ['File on', '대상 서버'],
});

let CMP = null;
export const loadCM = () => CMP || (CMP = import('/ui/vendor/codemirror/cm6.js'));

const ACC = { direct: 'ok', helper: 'perm-req', remote: 'info', remote_sudo: 'perm-req', read_only: '', none: 'err' };
const ACC_ICON = { direct: 'edit', helper: 'shield', remote: 'globe', remote_sudo: 'shield', read_only: 'eye', none: 'lock' };
const EDITABLE = new Set(['direct', 'helper', 'remote', 'remote_sudo']);

// syntax.js picks the mode from the path and the server's hint; the bundled modes cover what CodeMirror already reads well
function language(cm, file) {
  const id = pick(file.path, file.mode);
  const m = MODES[id] || { nginx: cm.nginx, shell: cm.shell, yaml: cm.yaml, json: cm.json, xml: cm.xml, html: cm.html, toml: cm.toml }[id];
  return m ? [cm.StreamLanguage.define(m)] : [];
}

function baseTheme(cm) {
  return [cm.EditorView.theme({
    '&': { height: '100%', backgroundColor: 'var(--ed-bg)', color: 'var(--ed-text)', fontSize: 'var(--ed-size)' },
    '&.cm-focused': { outline: 'none' },
    '.cm-scroller': { fontFamily: 'var(--font-mono)', lineHeight: '1.62' },
    '.cm-content': { caretColor: 'var(--accent)', padding: '8px 0' },
    '.cm-gutters': { backgroundColor: 'var(--ed-gutter-bg)', color: 'var(--ed-gutter)', borderRight: '1px solid var(--border-soft)' },
    '.cm-activeLine': { backgroundColor: 'var(--ed-active)' }, '.cm-activeLineGutter': { backgroundColor: 'var(--ed-active)', color: 'var(--text)' },
    '.cm-cursor, .cm-dropCursor': { borderLeftColor: 'var(--accent)', borderLeftWidth: '2px' },
    '&.cm-focused .cm-selectionBackground, .cm-selectionBackground, ::selection': { backgroundColor: 'var(--ed-sel) !important' },
    '.cm-searchMatch': { backgroundColor: 'var(--ed-match)', outline: '1px solid var(--warn)' }, '.cm-searchMatch-selected': { backgroundColor: 'var(--ed-sel)' },
    '.cm-selectionMatch': { backgroundColor: 'var(--ed-match)' },
    '.cm-panels': { backgroundColor: 'var(--bg-sunken)', color: 'var(--text)', borderTop: '1px solid var(--border)' },
    '.cm-panels input, .cm-panels button': { fontSize: '13px' },
    '.cm-changedLine': { backgroundColor: 'var(--ed-add-bg) !important' }, '.cm-deletedChunk': { backgroundColor: 'var(--ed-del-bg) !important' },
    '.cm-insertedLine, .cm-changedText': { backgroundColor: 'var(--ed-add-bg) !important' }, '.cm-deletedLine, .cm-deletedText': { backgroundColor: 'var(--ed-del-bg) !important' },
  }), cm.syntaxHighlighting(cm.HighlightStyle.define([
    { tag: cm.tags.comment, color: 'var(--syn-comment)', fontStyle: 'italic' },
    { tag: [cm.tags.keyword, cm.tags.modifier], color: 'var(--syn-keyword)', fontWeight: '600' },
    { tag: [cm.tags.atom, cm.tags.bool], color: 'var(--syn-meta)' },
    { tag: [cm.tags.string, cm.tags.special(cm.tags.string), cm.tags.regexp], color: 'var(--syn-string)' },
    { tag: [cm.tags.number, cm.tags.integer, cm.tags.float], color: 'var(--syn-number)' },
    { tag: [cm.tags.variableName, cm.tags.propertyName, cm.tags.attributeName], color: 'var(--syn-prop)' },
    { tag: [cm.tags.definition(cm.tags.variableName), cm.tags.typeName, cm.tags.tagName, cm.tags.heading, cm.tags.className], color: 'var(--syn-def)', fontWeight: '600' },
    { tag: [cm.tags.operator, cm.tags.punctuation, cm.tags.bracket, cm.tags.separator], color: 'var(--syn-punct)' },
    { tag: [cm.tags.meta, cm.tags.processingInstruction], color: 'var(--syn-meta)' },
  ]))];
}

// ---------------------------------------------------------------- line diff (prefix/suffix trim + Myers, bounded)
export function lineDiff(a, b) {
  const A = a.split('\n'), B = b.split('\n');
  let s = 0; while (s < A.length && s < B.length && A[s] === B[s]) s++;
  let e = 0; while (e < A.length - s && e < B.length - s && A[A.length - 1 - e] === B[B.length - 1 - e]) e++;
  const a1 = A.slice(s, A.length - e), b1 = B.slice(s, B.length - e);
  const mid = myers(a1, b1) || [...a1.map(x => ['-', x]), ...b1.map(x => ['+', x])];
  return [...A.slice(0, s).map(x => [' ', x]), ...mid, ...A.slice(A.length - e).map(x => [' ', x])];
}
function myers(a, b, limit = 4000) {
  const n = a.length, m = b.length, max = n + m, off = max + 1, v = new Int32Array(2 * max + 3), trace = [];
  for (let d = 0; d <= Math.min(max, limit); d++) {
    trace.push(v.slice());
    for (let k = -d; k <= d; k += 2) {
      let x = (k === -d || (k !== d && v[off + k - 1] < v[off + k + 1])) ? v[off + k + 1] : v[off + k - 1] + 1;
      let y = x - k;
      while (x < n && y < m && a[x] === b[y]) { x++; y++; }
      v[off + k] = x;
      if (x >= n && y >= m) return backtrack(trace, a, b, off, d);
    }
  }
  return null;
}
function backtrack(trace, a, b, off, dEnd) {
  const out = []; let x = a.length, y = b.length;
  for (let d = dEnd; d >= 0; d--) {
    const v = trace[d], k = x - y;
    const prevK = (k === -d || (k !== d && v[off + k - 1] < v[off + k + 1])) ? k + 1 : k - 1;
    const px = v[off + prevK], py = px - prevK;
    while (x > px && y > py) { out.push([' ', a[x - 1]]); x--; y--; }
    if (d > 0) { if (x === px) out.push(['+', b[y - 1]]); else out.push(['-', a[x - 1]]); }
    x = px; y = py;
  }
  return out.reverse();
}
export function diffBlock(ops, maxLines = 400) {
  const add = ops.filter(o => o[0] === '+').length, del = ops.filter(o => o[0] === '-').length;
  const keep = new Set();
  let na = 0, nb = 0; const pos = ops.map(o => { const p = [na + 1, nb + 1]; if (o[0] !== '+') na++; if (o[0] !== '-') nb++; return p; });
  ops.forEach((o, i) => { if (o[0] !== ' ') for (let j = Math.max(0, i - 3); j <= Math.min(ops.length - 1, i + 3); j++) keep.add(j); });
  const rows = []; let last = -2, shown = 0, hidden = 0;
  ops.forEach((o, i) => {
    if (!keep.has(i)) return;
    if (i !== last + 1) rows.push(h('div.dl.hunk', `@@ -${pos[i][0]} +${pos[i][1]} @@`));
    last = i;
    if (shown >= maxLines) { hidden++; return; }
    shown++;
    rows.push(h('div.dl', { class: o[0] === '+' ? 'add' : o[0] === '-' ? 'del' : 'ctx' }, h('span.dl-n', o[0] === '+' ? '' : String(pos[i][0])), h('span.dl-n', o[0] === '-' ? '' : String(pos[i][1])),
      h('span.dl-s', o[0]), h('span.dl-t', o[1] || ' ')));
  });
  if (hidden) rows.push(h('div.dl.hunk', t('ed.diff_more', { n: hidden })));
  return { add, del, el: h('div.difflist', { role: 'region', 'aria-label': t('ed.diff') }, rows.length ? rows : h('div.dl.ctx', t('ed.no_changes'))) };
}

// ---------------------------------------------------------------- the component
export function createEditor({ onOpenPath, onState = () => {}, showFilesLink = false } = {}) {
  const st = { file: null, cm: null, view: null, diffView: null, editing: false, dirty: false, origDoc: null, full: false, showDiff: false, notice: null, check: null, next: null,
    wrap: localStorage.getItem('lac.ed.wrap') === '1', indent: localStorage.getItem('lac.ed.indent') || '4', comp: {} };
  const el = h('div.ed', { 'data-testid': 'editor' });
  const head = h('div.ed-head'), tool = h('div.ed-tool', { role: 'toolbar' }), notes = h('div.ed-notes', { 'aria-live': 'polite' });
  const body = h('div.ed-body'), status = h('div.ed-status');
  el.append(head, tool, notes, body, status);
  const onKey = e => { if (st.full && e.key === 'Escape' && !e.target.closest('.cm-panel')) { e.preventDefault(); setFull(false); } };
  const onUnload = e => { if (st.dirty) { e.preventDefault(); e.returnValue = ''; } };
  window.addEventListener('beforeunload', onUnload);
  document.addEventListener('keydown', onKey);

  const canEdit = () => st.file && !st.file.error && EDITABLE.has(st.file.access.mode);
  const content = () => (st.view ? st.view.state.doc.toString() : '');

  let generation = 0, checking = false, saving = false, diskVersion = null, gone = false;
  const stopWatching = every(3000, async () => {
    const f = st.file;
    if (!f?.version || !st.view || checking || saving || !el.getClientRects().length) return;
    const current = () => !gone && !document.hidden && f === st.file && !saving && el.getClientRects().length;
    checking = true;
    try {
      const tick = await api.post('/api/editor/watch', { path: f.path }, f.target);
      if (!current()) return;
      if (!tick.version || tick.node !== f.node) throw Error();
      if (tick.version === f.version) {
        if (diskVersion) { diskVersion = null; st.notice = null; drawNotes(); }
        return;
      }
      if (st.dirty && tick.version === diskVersion) return;
      const disk = await api.get('/api/editor/open', { path: f.path }, f.target);
      if (!current()) return;
      if (disk.content === undefined || disk.node !== f.node) throw Error();
      if (st.dirty) { conflict(disk); return; }
      const editing = st.editing;
      st.file = disk; diskVersion = null;
      st.check = st.next = null; st.showDiff = false;
      st.notice = h('span.small', t('ed.updated'));
      st.editing = editing && canEdit();
      draw();
    } catch {
      if (!current() || diskVersion === 'unread') return;
      diskVersion = 'unread';
      st.notice = h('div.guard.warn', t('ed.unread'));
      drawNotes();
    } finally { checking = false; }
  });

  async function open(path, target) {
    if (!(await confirmLeave())) return false;
    const seq = ++generation; st.file = diskVersion = null;
    st.editing = false; st.showDiff = false; st.notice = null; st.check = null; st.next = null;
    clear(head, h('div.ed-loc', h('span.spinner'), ' ', t('ed.loading', { s: path })));
    clear(tool); clear(notes); clear(body); clear(status);
    try {
      const [cm, f] = await Promise.all([loadCM(), api.get('/api/editor/open', { path }, target)]);
      if (gone || seq !== generation) return false;
      st.cm = cm; st.file = f;
    } catch (e) {
      if (gone || seq !== generation) return false;
      st.file = null;
      clear(head, h('div.ed-loc', h('code.ed-path', path)));
      clear(body, h('div.empty', icon('alert'), String(e.detail || e.message || e)));
      return false;
    }
    draw();
    return true;
  }

  async function reload(keepEditing = false) {
    const f = st.file; if (!f) return;
    const before = content();
    let fresh;
    try { fresh = await api.get('/api/editor/open', { path: f.path }, f.target); }
    catch { fresh = null; }
    if (gone || f !== st.file || content() !== before) return;
    if (!fresh || (st.view && fresh.content === undefined) || (f.node && fresh.node !== f.node)) {
      diskVersion = 'unread'; st.notice = h('div.guard.warn', t('ed.unread')); drawNotes(); return;
    }
    st.file = fresh; st.dirty = st.showDiff = false; diskVersion = st.notice = null;
    const was = st.editing; st.editing = keepEditing && was && canEdit();
    draw();
  }

  function draw() {
    const f = st.file, cm = st.cm;
    drawHead();
    clear(body);
    if (st.view) { st.view.destroy(); st.view = null; }
    if (st.diffView) { st.diffView.destroy(); st.diffView = null; }
    if (f.error || f.content === undefined) { drawError(); drawTool(); drawStatus(); onState(api_); return; }
    st.comp = { ro: new cm.Compartment(), wrap: new cm.Compartment(), indent: new cm.Compartment() };
    st.origDoc = cm.EditorState.create({ doc: f.content }).doc;
    const state = cm.EditorState.create({ doc: f.content, extensions: [
      cm.lineNumbers(), cm.highlightActiveLineGutter(), cm.highlightSpecialChars(), cm.history(), cm.drawSelection(), cm.dropCursor(),
      cm.indentOnInput(), cm.bracketMatching(), cm.highlightActiveLine(), cm.highlightSelectionMatches(), cm.search({ top: true }),
      cm.keymap.of([{ key: 'Mod-s', preventDefault: true, run: () => { save(); return true; } }, ...cm.searchKeymap, ...cm.historyKeymap, ...cm.defaultKeymap, cm.indentWithTab]),
      ...baseTheme(cm), ...language(cm, f),
      st.comp.ro.of(roExt()), st.comp.wrap.of(st.wrap ? cm.EditorView.lineWrapping : []), st.comp.indent.of(indentExt()),
      cm.EditorView.contentAttributes.of({ 'aria-label': `${f.path} — ${f.server}` }),
      cm.EditorView.updateListener.of(u => { if (u.docChanged) { const d = !u.state.doc.eq(st.origDoc); if (d !== st.dirty) { st.dirty = d; drawTool(); onState(api_); } } if (u.docChanged || u.selectionSet) drawStatus(); }),
    ] });
    st.view = new cm.EditorView({ state, parent: body });
    drawTool(); drawNotes(); drawStatus(); onState(api_);
  }
  const roExt = () => [st.cm.EditorState.readOnly.of(!st.editing), st.cm.EditorView.editable.of(st.editing)];
  const indentExt = () => st.indent === 'tab' ? [st.cm.indentUnit.of('\t'), st.cm.EditorState.tabSize.of(8)] : [st.cm.indentUnit.of(' '.repeat(Number(st.indent))), st.cm.EditorState.tabSize.of(Number(st.indent))];

  function drawHead() {
    const f = st.file;
    const acc = f.access || { mode: 'none' };
    const remote = f.remote;
    const s = f.stat;
    const reasonText = acc.reason ? (t('ed.reason.' + acc.reason) !== 'ed.reason.' + acc.reason ? t('ed.reason.' + acc.reason) : acc.reason) : '';
    clear(head,
      h('div.ed-loc',
        h('span.ed-server', { class: remote ? 'remote' : 'local', title: t('ed.file_on') }, icon(remote ? 'globe' : 'server', 'sm'), h('b', f.server),
          h('span', remote ? `${t('tg.remote_short')} · ${f.address}` : t('tg.local_short')), f.node && f.node !== f.server ? h('span.muted', `(${f.node})`) : null),
        h('code.ed-path', { title: f.path }, f.path),
        h('button.btn.ghost.icon.sm', { title: t('ed.copy_path'), 'aria-label': t('ed.copy_path'), onclick: () => copyText(f.path) }, icon('copy', 'sm')),
        h('span.badge', { class: ACC[acc.mode], title: reasonText }, icon(ACC_ICON[acc.mode] || 'info', 'sm'), t('ed.acc.' + acc.mode, { u: acc.account || '' }))),
      s ? h('div.ed-meta',
        h('span.chip.static', { title: 'owner:group' }, icon('user', 'sm'), `${s.owner}:${s.group}`),
        h('span.chip.static.mono', { title: 'mode' }, `${s.mode_symbolic} ${s.mode_octal}`),
        h('span.chip.static', fmt.bytes(s.size)), h('span.chip.static', { title: 'mtime' }, icon('clock', 'sm'), fmt.time(s.mtime)),
        f.encoding ? h('span.chip.static', f.encoding) : null, f.eol ? h('span.chip.static', f.eol === 'mixed' ? t('ed.mixed') : f.eol.toUpperCase()) : null,
        (f.xattrs || []).length ? h('span.chip.static', { title: f.xattrs.join(', ') }, 'xattr/ACL') : null,
        f.sha256 ? h('span.chip.static.mono', { title: 'sha256 ' + f.sha256 }, 'sha256 ' + f.sha256.slice(0, 10)) : null,
        f.service ? h('span.chip.static', icon('server', 'sm'), f.service.title) : null) : null);
  }

  function btn(ic, label, onclick, { primary = false, pressed, disabled = false, text = false, testid } = {}) {
    return h('button.btn.sm', { class: [primary ? 'primary' : '', text ? '' : 'icon'].join(' '), title: label, 'aria-label': label, disabled,
      'aria-pressed': pressed === undefined ? undefined : String(pressed), 'data-testid': testid, onclick }, icon(ic, 'sm'), text ? h('span', label) : null);
  }

  function drawTool() {
    const f = st.file; if (!f) return;
    const ok = !!st.view;
    if (!ok) { clear(tool, h('div.grp', h('span.badge', icon('lock', 'sm'), t('ed.acc.' + ((f.access && f.access.mode) || 'none')))), h('div.spacer'),
      btn('refresh', t('ed.reload'), () => reload(false))); return; }
    const editable = canEdit();
    const cm = st.cm;
    const sel = h('select.ed-indent', { title: t('ed.indent'), 'aria-label': t('ed.indent'), disabled: !ok, onchange: e => { st.indent = e.target.value; localStorage.setItem('lac.ed.indent', st.indent); st.view.dispatch({ effects: st.comp.indent.reconfigure(indentExt()) }); } },
      [['tab', t('ed.tab')], ['2', t('ed.spaces', { n: 2 })], ['4', t('ed.spaces', { n: 4 })], ['8', t('ed.spaces', { n: 8 })]].map(([v, l]) => h('option', { value: v, selected: st.indent === v }, l)));
    clear(tool,
      h('div.grp',
        editable ? h('button.btn.sm', { class: st.editing ? '' : 'primary', 'data-testid': 'ed-toggle', disabled: !ok, onclick: () => setEditing(!st.editing) }, icon(st.editing ? 'eye' : 'edit', 'sm'), st.editing ? t('ed.stop_edit') : t('ed.edit'))
          : h('span.badge', { title: f.access ? t('ed.reason.' + f.access.reason) : '' }, icon('eye', 'sm'), t('ed.readonly'))),
      h('div.grp', btn('undo', t('ed.undo'), () => cm.undo(st.view), { disabled: !ok || !st.editing }), btn('redo', t('ed.redo'), () => cm.redo(st.view), { disabled: !ok || !st.editing }),
        btn('search', t('ed.search'), () => cm.openSearchPanel(st.view), { disabled: !ok })),
      h('div.grp', btn('wrap', t('ed.wrap'), () => { st.wrap = !st.wrap; localStorage.setItem('lac.ed.wrap', st.wrap ? '1' : '0'); st.view.dispatch({ effects: st.comp.wrap.reconfigure(st.wrap ? cm.EditorView.lineWrapping : []) }); drawTool(); }, { pressed: st.wrap, disabled: !ok }), sel),
      h('div.grp', btn('refresh', t('ed.reload'), async () => { if (await confirmLeave(false)) await reload(false); }),
        f.pre_check && ok ? btn('shieldcheck', t('ed.check'), runPreCheck, { text: true }) : null,
        ok ? btn('diff', t('ed.diff'), () => setDiff(!st.showDiff), { pressed: st.showDiff, text: true, testid: 'ed-diff' }) : null),
      h('div.spacer'),
      ok ? h('span.ed-dirty', { class: st.dirty ? 'on' : '' }, h('span.dot'), st.dirty ? t('ed.dirty') : (st.editing ? t('ed.clean') : t('ed.readonly'))) : null,
      editable ? h('button.btn.sm.primary', { 'data-testid': 'ed-save', disabled: !st.dirty, onclick: save, title: 'Ctrl+S' }, icon('save', 'sm'), t('ed.save')) : null,
      btn(st.full ? 'minimize' : 'maximize', st.full ? t('ed.exit_full') : t('ed.full'), () => setFull(!st.full), { pressed: st.full }));
  }

  function drawStatus() {
    const f = st.file;
    if (!st.view) { clear(status, f && f.mode ? h('span', LABELS[pick(f.path, f.mode)]) : null); return; }
    const pos = st.view.state.selection.main.head, line = st.view.state.doc.lineAt(pos);
    clear(status, h('span', t('ed.ln', { l: line.number, c: pos - line.from + 1 })), h('span', t('ed.lines', { n: st.view.state.doc.lines })),
      h('span', LABELS[pick(f.path, f.mode)]), h('span', f.eol === 'crlf' ? 'CRLF' : 'LF'), h('span', f.encoding || ''),
      st.editing ? h('span.muted.hide-sm', t('ed.esc_tab')) : null);
  }

  function drawError() {
    const f = st.file, err = f.error || 'not_regular';
    const msg = t('ed.err.' + err, { u: f.access ? f.access.account : '', n: fmt.bytes(f.max_bytes), d: f.detail || '' });
    clear(body, h('div.empty.ed-empty', icon(err === 'protected' || err === 'private_key' ? 'lock' : err === 'symlink' ? 'link' : 'alert'),
      h('div', msg === 'ed.err.' + err ? err : msg),
      f.link ? h('div.small.mono', `${f.link.at} → ${f.link.target}`) : null,
      f.detail ? h('pre.code.plain.small', f.detail) : null,
      f.link ? h('button.btn.sm.primary', { onclick: () => (onOpenPath ? onOpenPath(f.link.real) : open(f.link.real, f.target)) }, icon('file', 'sm'), t('ed.open_real'), ' ', h('span.mono.tiny', f.link.real)) : null));
  }

  function drawNotes() {
    const f = st.file;
    const items = [];
    if (f.access && f.access.mode === 'helper' && f.access.helper) {
      const hs = f.access.helper;
      if (!hs.installed || !hs.usable) items.push(h('div.guard.deny', icon('lock'), h('div', t('ed.helper_missing'))));
      else if (!hs.current) items.push(h('div.guard.confirm', icon('alert'), h('div', t('ed.helper_outdated'))));
    }
    if (f.access && f.access.mode === 'read_only' && f.access.reason) items.push(h('div.guard.warn.small', icon('info'), h('div', t('ed.reason.' + f.access.reason))));
    if (st.notice) items.push(st.notice);
    if (st.check) items.push(st.check);
    if (st.next) items.push(st.next);
    clear(notes, items);
  }

  function setEditing(on) {
    if (!canEdit() || !st.view) return;
    st.editing = on;
    st.view.dispatch({ effects: st.comp.ro.reconfigure(roExt()) });
    if (on) st.view.focus();
    drawTool(); drawStatus();
  }

  function setFull(on) {
    st.full = on;
    el.classList.toggle('ed-full', on);
    document.body.classList.toggle('ed-full-open', on);
    drawTool();
    if (st.view) st.view.requestMeasure();
  }

  function setDiff(on, other) {
    st.showDiff = on;
    const cm = st.cm;
    body.querySelector('.ed-diffhost')?.remove();
    if (st.diffView) { st.diffView.destroy(); st.diffView = null; }
    st.view.dom.style.display = on ? 'none' : '';
    if (on) {
      const host = h('div.ed-diffhost');
      body.append(host);
      st.diffView = new cm.EditorView({ parent: host, doc: content(), extensions: [cm.lineNumbers(), ...baseTheme(cm), ...language(cm, st.file),
        cm.EditorState.readOnly.of(true), cm.EditorView.editable.of(false), st.wrap ? cm.EditorView.lineWrapping : [],
        cm.unifiedMergeView({ original: other !== undefined ? other : st.file.content, mergeControls: false, gutter: true })] });
    } else {
      body.querySelector('.ed-diffhost')?.remove();
    }
    drawTool();
  }

  async function runPreCheck() {
    const f = st.file;
    st.check = h('div.guard.warn.small', h('span.spinner'), h('div', t('loading')));
    drawNotes();
    try {
      const r = await api.post('/api/editor/check', { path: f.path, content: content() }, f.target);
      st.check = r.kind ? h('div.guard', { class: r.ok ? 'ok' : r.ok === false ? 'deny' : 'warn' }, icon(r.ok ? 'check' : r.ok === false ? 'x' : 'info'),
        h('div', { style: { flex: 1, minWidth: 0 } }, h('b', `${r.kind}: ${r.ok ? t('passed') : r.ok === false ? t('failed') : '—'}`),
          h('div.tiny.muted', t('ed.check_scope_candidate')), r.command ? cmdLine(r.command, 'edu') : null, r.output ? h('pre.code.plain.small', r.output) : null))
        : h('div.guard.warn.small', icon('info'), h('div', t('ed.check_none')));
    } catch (e) { st.check = h('div.guard.deny', icon('x'), h('div', String(e.detail || e))); }
    drawNotes();
  }

  async function save() {
    if (saving) return;
    saving = true;
    try { await saveCurrent(); } finally { saving = false; }
  }
  async function saveCurrent() {
    const f = st.file;
    if (!canEdit() || !st.dirty || !st.view) return;
    const text = content();
    const d = diffBlock(lineDiff(f.content, text));
    const extra = h('div.ed-savebox',
      h('div.row.small', { style: { gap: '8px', flexWrap: 'wrap' } }, h('span.ed-server', { class: f.remote ? 'remote' : 'local' }, icon(f.remote ? 'globe' : 'server', 'sm'), h('b', f.server)),
        h('code.ed-path', f.path), h('span.badge.ok', `+${d.add}`), h('span.badge.err', `−${d.del}`)),
      d.el);
    const r = await runAction({ action: 'file.save_text', title: t('ed.save_title', { name: f.stat.name }), iconName: 'save', submitLabel: t('ed.save'),
      intro: t('ed.save_intro', { s: f.server }), extra, target: f.target, fixed: { path: f.path, content: text, expect: f.version, host: f.node } });
    if (!r || gone || f !== st.file || text !== content()) return;
    if (r.status === 'success' || r.status === 'no_change') {
      const svc = f.service;
      st.next = r.status === 'success' ? nextSteps(f, svc) : null;
      await reload(true);
      if (st.next) drawNotes();
    } else if (r.status === 'conflict' || /CONFLICT/.test(r.message || '')) {
      let disk;
      try { disk = await api.get('/api/editor/open', { path: f.path }, f.target); } catch { disk = null; }
      if (!gone && f === st.file) conflict(disk?.node === f.node ? disk : null);
    }
  }

  function nextSteps(f, svc) {
    const target = f.target;
    const cli = [`cat -- ${shq(f.path)}`, `ls -l -- ${shq(f.path)}`];
    const actions = [], apply = [];
    // a service with a configuration check: applying (reload/restart) is offered only after that check passed on the
    // server — a broken file is saved but never loaded by the running service from here
    const gated = !!(svc && svc.check_action);
    const gate = gated ? h('div.small.muted.ed-gate', t('ed.apply_wait')) : null;
    if (gated) {
      cli.push(`sudo ${svc.check}`);
      actions.push(h('button.btn.sm.primary', { onclick: async () => {
        const r = await runAction({ action: 'infra.check', title: t('ed.run_check', { c: svc.check }), iconName: 'shieldcheck', target,
          intro: t('ed.check_scope_active', { s: f.server }), fixed: { service: svc.check_action } });
        if (!r) return;
        const ok = r.status === 'success';
        apply.forEach(b => { b.disabled = !ok; });
        gate.className = `small ed-gate ${ok ? 'ok' : 'err'}`;
        gate.textContent = ok ? t('ed.apply_ok') : t('ed.apply_blocked', { s: t('status.' + r.status) });
      } }, icon('shieldcheck', 'sm'), t('ed.run_check', { c: svc.check })));
    }
    if (svc && svc.daemon_reload) apply.push(h('button.btn.sm', { disabled: gated, onclick: () => runAction({ action: 'service.daemon_reload', title: t('ed.daemon_reload'), iconName: 'refresh', target }) }, icon('refresh', 'sm'), t('ed.daemon_reload')));
    (svc ? svc.units : []).forEach(u => {
      if (svc.daemon_reload) return;
      cli.push(`systemctl status ${u}`);
      // a unit that cannot reload (CanReload=no) would fail: it takes the new configuration only with a restart
      const restart = svc.can_reload && svc.can_reload[u] === false;
      const verb = restart ? 'restart' : 'reload';
      apply.push(h('button.btn.sm', { disabled: gated, onclick: () => runAction({ action: `service.${verb}`, title: t(`ed.apply_${verb}`, { u }), iconName: 'refresh', target, fixed: { unit: u } }) },
        icon('refresh', 'sm'), t(`ed.apply_${verb}`, { u })));
    });
    actions.push(...apply);
    return h('div.guard.ok.ed-next', icon('check'), h('div', { style: { flex: 1, minWidth: 0 } }, h('b', svc ? t('ed.next') : t('ed.clean')), svc ? h('div.small', t('ed.next_p')) : null,
      actions.length ? h('div.row', { style: { gap: '6px', marginTop: '8px', flexWrap: 'wrap' } }, actions) : null, apply.length ? gate : null,
      h('details.small', { style: { marginTop: '6px' } }, h('summary', t('ed.cli_verify')), cli.map(c => cmdLine(c, 'edu')))));
  }

  function conflict(disk) {
    diskVersion = disk?.version || 'unread';
    if (st.showDiff && disk?.content !== undefined) setDiff(true, disk.content);
    st.notice = h('div.guard.confirm', icon('alert'), h('div', { style: { flex: 1 } }, h('b', t('status.conflict')), h('div.small', t('ed.conflict')),
      disk && disk.content !== undefined ? h('div.row', { style: { gap: '6px', marginTop: '8px', flexWrap: 'wrap' } },
        h('button.btn.sm', { onclick: () => setDiff(true, disk.content) }, icon('diff', 'sm'), t('ed.conflict_compare')),
        h('button.btn.sm', { onclick: async () => { await reload(false); } }, icon('refresh', 'sm'), t('ed.conflict_take_disk')),
        h('button.btn.sm.primary', { onclick: () => { const keep = content(); st.file = { ...disk }; st.notice = diskVersion = null; st.dirty = st.showDiff = false; draw(); setEditing(true);
          st.view.dispatch({ changes: { from: 0, to: st.view.state.doc.length, insert: keep } }); } }, icon('edit', 'sm'), t('ed.conflict_rebase'))) : null));
    drawNotes();
  }

  async function confirmLeave(discard = true) {
    if (!st.dirty) return true;
    const ok = await confirmBox(t('ed.discard'), t('ed.discard_q', { name: st.file ? st.file.stat.name : '' }), t('ed.discard'), true);
    if (ok && discard) st.dirty = false;
    return ok;
  }

  function destroy() {
    gone = true; stopWatching();
    window.removeEventListener('beforeunload', onUnload);
    document.removeEventListener('keydown', onKey);
    document.body.classList.remove('ed-full-open');
    if (st.view) st.view.destroy();
    if (st.diffView) st.diffView.destroy();
  }

  const api_ = { el, open, reload, confirmLeave, destroy, isDirty: () => st.dirty, file: () => st.file, content, setEditing, setDiff, setFull,
    diffNow: () => (st.file && st.file.content !== undefined ? diffBlock(lineDiff(st.file.content, content())) : null) };
  void showFilesLink;
  return api_;
}

// Full-screen editor for entry points outside Files & permissions (infrastructure services, live topology).
export function openEditorModal(path, { target, edit = false } = {}) {
  const ed = createEditor();
  const m = modal({ title: path, iconName: 'file', size: 'full', body: ed.el, onClose: () => ed.destroy(), closable: false,
    foot: [h('div.left', h('a', { href: `#/permissions?path=${encodeURIComponent(path.replace(/\/[^/]*$/, '') || '/')}&file=${encodeURIComponent(path)}&open=1`,
      // unsaved edits: ask first, like Close; follow the link only after the admin agreed to discard
      onclick: async e => { if (!ed.isDirty()) { m.close(); return; } e.preventDefault(); const href = e.currentTarget.getAttribute('href');
        if (await ed.confirmLeave()) { m.close(); location.hash = href.slice(1); } } }, icon('folder', 'sm'), ' ', t('ed.open_in_files'))),
      h('button.btn', { onclick: async () => { if (await ed.confirmLeave()) m.close(); } }, t('close'))] });
  ed.open(path, target).then(ok => { if (ok && edit) ed.setEditing(true); });
  return ed;
}
