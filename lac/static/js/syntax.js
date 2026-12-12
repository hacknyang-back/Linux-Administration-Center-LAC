// Highlighting modes for the Linux configuration files CodeMirror's bundled modes do not read well (Apache, sshd, systemd
// units, INI, the brace syntax of named and dhcpd, DNS zones, and plain "name value" files). Each is a small stream
// tokenizer; no imports, so the same file runs in the browser and under node in the tests.

const ATOMS = /^(yes|no|on|off|true|false|none|any|auto|all|defaults|rw|ro|sync|async)(?![\w.-])/i;
const NUMBER = /^(\d{1,3}(\.\d{1,3}){3}(\/\d{1,2})?|0x[0-9a-fA-F]+|\d+(\.\d+)?(ms|us|min|[smhdwKMGT%])?)(?![\w./-])/;
const STRING = /^("([^"\\]|\\.)*"?|'([^'\\]|\\.)*'?)/;
const VARIABLE = /^(\$\{[^}]*\}?|%\{[^}]*\}?|\$[A-Za-z_]\w*)/;
const WORD = /^[^\s"'$%#;,=(){}<>[\]]+/;

// what every mode reads inside a line's value
function value(stream) {
  if (stream.match(STRING)) return 'string';
  if (stream.match(VARIABLE)) return 'variableName';
  if (stream.match(ATOMS)) return 'atom';
  if (stream.match(NUMBER)) return 'number';
  if (stream.match(/^[{}()[\]<>]/)) return 'bracket';
  if (stream.match(/^[=,;|]/)) return 'punctuation';
  if (stream.match(WORD)) return null;
  stream.next();
  return null;
}

// true for the first non-blank token of a line
function first(stream, state) {
  if (stream.sol()) state.first = true;
  if (stream.eatSpace()) return null;
  const was = state.first;
  state.first = false;
  return was;
}

const simple = (token, extra = {}) => ({ startState: () => ({ first: true, ...extra }), token });

const apache = simple((stream, state) => {
  const head = first(stream, state);
  if (head === null) return null;
  if (head && stream.match(/^#.*/)) return 'comment';
  if (head && stream.match(/^<\/?[A-Za-z]+/)) { state.tag = true; return 'heading'; }
  if (state.tag && stream.match(/^>/)) { state.tag = false; return 'heading'; }
  if (head && stream.match(/^[A-Za-z]\w*/)) return 'keyword';
  return value(stream);
}, { tag: false });

const sshd = simple((stream, state) => {
  const head = first(stream, state);
  if (head === null) return null;
  if (head && stream.match(/^#.*/)) return 'comment';
  if (head && stream.match(/^Match(?![\w])/i)) return 'heading';
  if (head && stream.match(/^[A-Za-z]\w*/)) return 'keyword';
  if (stream.match(/^(prohibit-password|without-password|forced-commands-only|internal-sftp|publickey|password|keyboard-interactive)(?![\w-])/)) return 'atom';
  return value(stream);
});

const keyed = key => simple((stream, state) => {
  const head = first(stream, state);
  if (head === null) return null;
  if (head) {
    if (stream.match(/^[#;].*/)) return 'comment';
    if (stream.match(/^\[[^\]]*\]?/)) return 'heading';
    if (stream.match(/^!\w+/)) return 'meta';
    if (stream.match(key)) return 'propertyName';
  }
  if (stream.match(/^%[A-Za-z%]/)) return 'variableName';
  return value(stream);
});
const systemd = keyed(/^[A-Za-z][\w@.-]*(?=\s*=)/);
const ini = keyed(/^([^=#;[\]]+?(?=\s*=)|[\w-]+(?=\s*$))/);         // "read only = no", and bare MariaDB options

const braces = {
  startState: () => ({ block: false, start: true }),
  token(stream, state) {
    if (state.block) { if (stream.match(/^.*?\*\//)) state.block = false; else stream.skipToEnd(); return 'comment'; }
    if (stream.eatSpace()) return null;
    if (stream.match(/^(#|\/\/).*/)) return 'comment';
    if (stream.match('/*')) { state.block = !stream.match(/^.*?\*\//); if (state.block) stream.skipToEnd(); return 'comment'; }
    if (stream.match(/^[{};]/)) { state.start = true; return stream.current() === ';' ? 'punctuation' : 'bracket'; }
    if (state.start && stream.match(/^[A-Za-z][\w.-]*/)) { state.start = false; return 'keyword'; }
    state.start = false;
    return value(stream);
  },
};

const zone = simple((stream, state) => {
  const head = first(stream, state);
  if (head === null) return null;
  if (stream.match(/^;.*/)) return 'comment';
  if (head && stream.match(/^\$[A-Z]+/)) return 'keyword';
  if (stream.match(/^(IN|CH|SOA|NS|A|AAAA|CNAME|MX|TXT|PTR|SRV|CAA|DS|DNSKEY|RRSIG|NSEC)(?=\s|$)/)) return 'atom';
  if (stream.match(/^@/)) return 'variableName';
  if (head && stream.column() === 0 && stream.match(/^[\w*.-]+/)) return 'propertyName';
  return value(stream);
});

const conf = simple((stream, state) => {
  const head = first(stream, state);
  if (head === null) return null;
  if (stream.match(/^#.*/)) return 'comment';
  if (head && stream.match(/^[^\s"'#(){}]+/)) return 'keyword';
  return value(stream);
});

export const MODES = { apache, sshd, systemd, ini, braces, zone, conf };
export const LABELS = { apache: 'Apache', sshd: 'sshd', systemd: 'systemd unit', ini: 'INI', braces: 'named / dhcpd', zone: 'DNS zone',
  conf: 'conf', nginx: 'nginx', yaml: 'YAML', json: 'JSON', shell: 'Shell', xml: 'XML', html: 'HTML', toml: 'TOML', plain: 'text' };

const NAMED_FILES = /^(exports|.*\.exports|fstab|crypttab|hosts|hosts\.(allow|deny)|crontab|resolv\.conf|sudoers|mdadm\.conf|nsswitch\.conf)$/;

/** The mode of a file: the path says more than the server's coarse hint (which calls Apache, sshd and units "ini"). */
export function pick(path, mode) {
  const p = String(path || '').toLowerCase(), name = p.slice(p.lastIndexOf('/') + 1);
  if (mode === 'apache' || (p.startsWith('/etc/apache2/') && /\.conf$/.test(name))) return 'apache';
  if (mode === 'sshd' || name === 'sshd_config' || name === 'ssh_config' || /^\/etc\/ssh\/sshd?_config\.d\//.test(p)) return 'sshd';
  if (/\.(service|socket|timer|mount|automount|path|target|slice|swap)$/.test(name)) return 'systemd';
  if (mode === 'zone' || (p.startsWith('/etc/bind/') && (/^db\./.test(name) || /\.zone$/.test(name)))) return 'zone';
  if (mode === 'bind' || /^named\.conf/.test(name) || name === 'dhcpd.conf') return 'braces';
  if (mode === 'nginx') return 'nginx';
  if (mode === 'ini' || name === 'smb.conf' || /\.(cnf|ini|network|netdev|link|desktop)$/.test(name)
    || (/\.conf$/.test(name) && /^\/etc\/(systemd|mysql|netplan)\//.test(p))) return 'ini';
  if (['yaml', 'json', 'shell', 'xml', 'html', 'toml'].includes(mode)) return mode;
  if (mode === 'conf' || NAMED_FILES.test(name)) return 'conf';
  return 'plain';
}
