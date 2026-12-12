// Where a group of data comes from. Every data group of a console carries one, so that what a configuration says is never
// read as what the running service does.
import { t, addStrings } from '../i18n.js';
import { h } from '../ui.js';

addStrings({
  'prov.config': ['Config file', '설정 파일'], 'prov.config_t': ['Written in a configuration file. The service may not have loaded it.', '설정 파일에 적힌 내용입니다. 서비스가 아직 읽지 않았을 수 있습니다.'],
  'prov.loaded': ['Effective config', '적용 설정'], 'prov.loaded_t': ['The whole configuration as the program\'s own checker reads it from disk. Not a proof that the running process loaded it.', '프로그램 자체 검사기가 디스크에서 읽은 전체 설정입니다. 실행 중인 프로세스가 읽었다는 증거는 아닙니다.'],
  'prov.runtime': ['Runtime', '실행 상태'], 'prov.runtime_t': ['Read from the running system when this page was loaded.', '이 화면을 불러올 때 실행 중인 시스템에서 읽었습니다.'],
  'prov.probe': ['Live request', '실제 요청'], 'prov.probe_t': ['A real request was sent and this is the answer.', '실제 요청을 보내 받은 응답입니다.'],
  'prov.history': ['Log record', '로그 기록'], 'prov.history_t': ['Recorded in the past. It does not describe the present.', '과거에 기록된 내용입니다. 지금 상태를 뜻하지 않습니다.'],
});

export const prov = kind => h('span.badge.prov', { class: `prov-${kind}`, title: t(`prov.${kind}_t`) }, t(`prov.${kind}`));
