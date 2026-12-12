// The infrastructure services of /api/infra, and which of them have a console (lac/static/js/svc/<id>.js) yet.
import { t, addStrings } from '../i18n.js';

addStrings({
  'svc.time': ['Time sync', '시간 동기화'], 'svc.console': ['Console', '전문 콘솔'],
  'svc.g.access': ['Access', '접속'], 'svc.g.net': ['Network services', '네트워크 서비스'], 'svc.g.files': ['File sharing', '파일 공유'], 'svc.g.web': ['Web · WAS · DB', '웹 · WAS · DB'],
});

export const GROUPS = [['svc.g.access', ['ssh']], ['svc.g.net', ['dns', 'dhcp', 'time']], ['svc.g.files', ['nfs', 'samba']], ['svc.g.web', ['nginx', 'apache', 'tomcat', 'mariadb']]];
export const SERVICES = GROUPS.flatMap(([, ids]) => ids);
export const CONSOLES = ['dns', 'dhcp', 'nfs', 'samba', 'nginx', 'apache', 'tomcat', 'mariadb'];
const NAMES = { ssh: 'SSH/SFTP', dns: 'DNS', dhcp: 'DHCP', nfs: 'NFS', samba: 'Samba', nginx: 'Nginx', apache: 'Apache', tomcat: 'Tomcat', mariadb: 'MariaDB' };
export const serviceName = id => id === 'time' ? t('svc.time') : NAMES[id] || id;
