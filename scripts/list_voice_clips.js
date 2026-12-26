// Lists every line the conversations can speak, with the voice it needs, for the recorded voice pack.
// Usage: node scripts/list_voice_clips.js out.json      (then: python scripts/build_voice_pack.py out.json)
// Voices: th-m = male partner (vendor, driver, friend Ton), th-f = female partner (barista), th-m2 = you (male learner).
const fs = require('fs');
const { loadThaiData, matchLiteral } = require('./extract_thai_data.js');
const src = loadThaiData([]).src;
const CONSTS = ['STREET_DB', 'STREET_CURRICULUM', 'THAI_CONVO_TURNS_MAP', 'THAI_CONVO_TIERS_MAP', 'THAI_CONVO_SCRIPTS_MAP',
  'THAI_L2_USE_EASIER', 'THAI_L2_SIMPLE_PARTNER', 'THAI_COMPATIBLE_REPLIES', 'CURVEBALL_CHOICE_GROUPS', 'COMPOUND_DOMAINS', 'COMPOUND_CONFLICTS',
  'CURVEBALL_DINE_OR_GO_IDS', 'CURVEBALL_FOLLOWUP_ADDON_IDS'];
const FUNCS = ['shuffleArr', 'getTieredDialoguePair', 'canShareCurveballChoice', 'canCombineCompoundTurns', 'getConvoTurnDataForItem',
  'isItemDomainCompatibleWithNode', 'getKnownPoolForConversation', 'createCompoundOldNewTurn', 'isCompatibleTurnReply', 'isReasonableConvoOption',
  'getThaiTwoPersonCast', 'buildScriptedConvoExchange', 'createLiveConversationStep', 'getPastLearnedStreetItems', 'getBonusThemeItemsForNode',
  'buildConvoExchangePlan', 'getConvoScenePlan', 'rankCloseStreetItems', 'genderizeThaiText', 'genderizeRomanText', 'genderizeLine', 'applySpeakerGender',
  'thaiSpeakerGender', 'convoVoice', 'ttsClipHash', 'splitTtsText'];
function fnSrc(name) {
  const m = new RegExp(`function\\s+${name}\\s*\\(`).exec(src);
  if (!m) return '';
  let i = m.index + m[0].length, depth = 1;
  while (depth > 0) { if (src[i] === '(') depth++; else if (src[i] === ')') depth--; i++; }
  return src.slice(m.index, matchLiteral(src, src.indexOf('{', i)));
}
function constSrc(name) {
  const m = new RegExp(`(?:const|let|var)\\s+${name}\\s*=\\s*`).exec(src);
  if (!m) return '';
  const start = m.index + m[0].length;
  if (src.startsWith('new Set(', start)) return `const ${name} = new Set(${src.slice(start + 8, matchLiteral(src, start + 8))});`;
  return `const ${name} = ${src.slice(start, matchLiteral(src, start))};`;
}
const appState = { courseLevel: 2, itemStats: {}, levelOverdrive: false, convoDifficulty: null, speakAs: 'male' };
// eslint-disable-next-line no-new-func
const env = new Function('appState', 'window', 'getAllWords', 'getEffectiveCourseLevel', 'UNITS_CURRICULUM',
  ['const TTS_CHUNK_MAX = 150;', ...CONSTS.map(constSrc), ...FUNCS.map(fnSrc),
    'applySpeakerGender(); return { createLiveConversationStep, STREET_CURRICULUM, convoVoice, ttsClipHash, splitTtsText };'].join('\n\n'))(
  appState, {}, () => [], () => (appState.levelOverdrive ? 3 : appState.courseLevel), []);

const clips = new Map();
const add = (voice, tts) => {
  const clean = String(tts || '').replace(/\.\.\./g, '').trim(); // same cleaning as playThaiAudio()
  if (!clean) return;
  env.splitTtsText(clean).forEach(text => {
    const hash = env.ttsClipHash(text);
    const key = 'th-' + voice;
    clips.set(key + '/' + hash, { key, hash, text });
  });
};
const RUNS = +(process.argv[3] || 25); // the wrong answers are shuffled: repeat to collect them all
env.STREET_CURRICULUM.forEach(unit => unit.nodes.forEach(node => ['easier', 'standard', 'harder', 'overdrive'].forEach(diff => {
  // the conversation difficulty can differ from the course level, so cover every pairing
  for (let r = 0; r < RUNS * 4; r++) {
    appState.courseLevel = Math.min(3, (r % 4) + 1);
    appState.levelOverdrive = r % 4 === 3;
    const step = env.createLiveConversationStep(node, diff, r);
    step.dialogueLines.forEach(l => add(env.convoVoice(step, l.speaker), l.tts));
    step.questions.forEach(q => { add(env.convoVoice(step, 'B'), q.targetTts); q.options.forEach(o => add(env.convoVoice(step, 'B'), o.tts || o.script)); });
  }
})));
const list = [...clips.values()].sort((a, b) => (a.key + a.hash).localeCompare(b.key + b.hash));
const per = {};
list.forEach(c => { per[c.key] = (per[c.key] || 0) + 1; });
console.log(list.length + ' clips', per, 'characters:', list.reduce((n, c) => n + c.text.length, 0));
if (process.argv[2]) fs.writeFileSync(process.argv[2], JSON.stringify(list));
