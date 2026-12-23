// Lists every Thai word in a conversation line that has no tap-to-translate entry (uses the app's own segmenter).
// Usage: node scripts/audit_gloss_coverage.js [--examples]
const { loadThaiData } = require('./extract_thai_data.js');
const d = loadThaiData(['WORDS_DB', 'STREET_DB', 'THAI_CONVO_TURNS_MAP', 'THAI_CONVO_TIERS_MAP', 'THAI_CONVO_SCRIPTS_MAP', 'THAI_CONVO_GLOSSARY']);
const seg = new Intl.Segmenter('th', { granularity: 'word' });
const dict = new Set(Object.keys(d.THAI_CONVO_GLOSSARY));
const clean = s => String(s || '').replace(/\s+/g, '').replace(/[?!.,]/g, '').trim();
d.STREET_DB.forEach(it => {
  String(it.thai || '').split('/').forEach(p => { const c = clean(p); if (c) dict.add(c); });
  (it.words || []).forEach(w => { const c = clean(w.th); if (c) dict.add(c); });
});
(d.WORDS_DB || []).forEach(w => w.thai && dict.add(w.thai));
function segment(run) {
  const n = run.length, dp = new Array(n + 1).fill(null);
  dp[0] = { cost: 0, toks: [] };
  for (let i = 0; i < n; i++) {
    if (!dp[i]) continue;
    for (let len = Math.min(18, n - i); len >= 2; len--) {
      const sub = run.slice(i, i + len);
      if (dict.has(sub)) { const c = dp[i].cost + 1; if (!dp[i + len] || c < dp[i + len].cost) dp[i + len] = { cost: c, toks: [...dp[i].toks, { w: sub, dict: true }] }; }
    }
    const ch = run[i], c = dp[i].cost + (dict.has(ch) ? 2 : 10);
    if (!dp[i + 1] || c < dp[i + 1].cost) dp[i + 1] = { cost: c, toks: [...dp[i].toks, { w: ch, dict: dict.has(ch) }] };
  }
  const out = []; let buf = '';
  const flush = () => { if (!buf) return; for (const s of seg.segment(buf)) if (s.segment) out.push({ w: s.segment, dict: false }); buf = ''; };
  for (const t of dp[n].toks) { if (t.dict) { flush(); out.push(t); } else buf += t.w; }
  flush();
  return out;
}
const lines = [];
const walk = o => {
  if (!o || typeof o !== 'object') return;
  if (typeof o.script === 'string' && /[\u0E00-\u0E7F]/.test(o.script)) lines.push(o);
  Object.values(o).forEach(walk);
};
walk(d.THAI_CONVO_TURNS_MAP); walk(d.THAI_CONVO_TIERS_MAP); walk(d.THAI_CONVO_SCRIPTS_MAP);
const miss = {};
lines.forEach(l => l.script.split(/([\u0E00-\u0E7F]+)/).forEach(part => {
  if (!/[\u0E00-\u0E7F]/.test(part)) return;
  segment(part).forEach(t => { if (!t.dict && t.w !== 'ๆ') { (miss[t.w] = miss[t.w] || { n: 0, ex: l }).n++; } });
}));
const sorted = Object.entries(miss).sort((a, b) => b[1].n - a[1].n);
if (process.argv.includes('--examples')) sorted.forEach(([w, m]) => console.log(`${w}\t${m.n}\t${m.ex.script}\t${m.ex.spoken || ''}\t${m.ex.meaning || ''}`));
console.log(`${lines.length} lines, ${sorted.length} words with no tap entry`);
if (sorted.length) process.exitCode = 1;
