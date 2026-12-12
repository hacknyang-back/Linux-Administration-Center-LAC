// Everything the LAC editor uses from CodeMirror 6, re-exported from one local ES module (no CDN, CSP script-src 'self').
export { EditorView, keymap, lineNumbers, highlightActiveLine, highlightActiveLineGutter, drawSelection,
  highlightSpecialChars, rectangularSelection, crosshairCursor, dropCursor, placeholder } from '@codemirror/view';
export { EditorState, Compartment } from '@codemirror/state';
export { defaultKeymap, history, historyKeymap, indentWithTab, undo, redo, undoDepth, redoDepth } from '@codemirror/commands';
export { search, searchKeymap, openSearchPanel, highlightSelectionMatches } from '@codemirror/search';
export { StreamLanguage, indentUnit, bracketMatching, foldGutter, foldKeymap, indentOnInput, syntaxHighlighting,
  HighlightStyle } from '@codemirror/language';
export { tags } from '@lezer/highlight';
export { MergeView, unifiedMergeView } from '@codemirror/merge';
export { nginx } from '@codemirror/legacy-modes/mode/nginx';
export { shell } from '@codemirror/legacy-modes/mode/shell';
export { yaml } from '@codemirror/legacy-modes/mode/yaml';
export { properties } from '@codemirror/legacy-modes/mode/properties';
export { json } from '@codemirror/legacy-modes/mode/javascript';
export { xml, html } from '@codemirror/legacy-modes/mode/xml';
export { toml } from '@codemirror/legacy-modes/mode/toml';
