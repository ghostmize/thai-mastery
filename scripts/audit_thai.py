"""
Thai Dataset & Orthography Linter / Validator
=============================================
Checks the Thai content inside `thai_reading_path_adaptive_mastery_engine.html`.
STREET_DB is read straight from the HTML, so every street item is covered.

Run anytime:
    python scripts/audit_thai.py
"""

import sys
import json
import re
import unicodedata
from pathlib import Path

# Ensure UTF-8 output on Windows consoles
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

ROOT_DIR = Path(__file__).resolve().parent.parent
HTML_FILE = ROOT_DIR / "thai_reading_path_adaptive_mastery_engine.html"

THAI = re.compile(r'[\u0e00-\u0e7f]')

# Items whose subject is the male form itself (they may show ครับ / ผม / khráp).
MALE_FORM_ITEMS = {'ST_khrap', 'ST_phom_chan', 'ST_polite'}

# Spellings that must not appear anywhere in a STREET_DB item.
BANNED_ANYWHERE = [
    (r'\bdrong', "ตรง is 'dtrong', not 'drong'"),
    (r'ngôo?k', "งอก is 'ngɔ̂ɔk'"),
    (r'\bkráp\b', "ครับ is 'kháp'"),
    (r'\bkhráp\b', "ครับ is 'kháp' (only ST_khrap may mention 'khráp')"),
    (r'\bkwǎa', "ขวา is 'khwǎa'"),
    (r'líaw', "เลี้ยว is 'líao'"),
    (r'sè-wên', "เซเว่น is 'see-wên'"),
    (r'thán-mòt', "ทั้งหมด is 'tháng-mòt'"),
    (r'láaeo', "แล้ว is 'lɛ́ɛo'"),
    (r'gâaeo', "แก้ว is 'gɛ̂ɛo'"),
    (r'sà-gaa?en', "สแกน is 'sà-gɛɛn'"),
    (r'àwk', "ออก is 'ɔ̀ɔk'"),
    (r'rěu|rǔue', "หรือ is 'rɯ̌ɯ'"),
    (r'nùeng|\bnueng\b', "หนึ่ง is 'nɯ̀ng'"),
    (r'\bhía\b', "เฮีย is 'hia'"),
    (r'chil-chil', "ชิลๆ is 'chiu-chiu'"),
    (r'\bnór\b|nɔ́ɔ\b', "เนาะ is 'nɔ́'"),
]

# The L pronunciation may be mentioned in a note or tip, never used as the romanisation.
BANNED_IN_ROMAN = [
    (r'à-lai', "อะไร is romanised 'à-rai'"),
    (r'thâo-lài', "เท่าไหร่ is romanised 'thâo-rài'"),
    (r'mɯ̂a-lài', "เมื่อไหร่ is romanised 'mɯ̂a-rài'"),
    (r'à-l[òɔ]', "อร่อย is romanised 'à-rɔ̀i'"),
]

LEARNER_SPEAKER = re.compile(r'^(You$|Customer\b|Passenger\b|Travell?er\b)')
MALE_MARK = re.compile(r'ครับ|ผม|\bkháp\b|\bkhráp\b|\bphǒm\b')


def strip_diacritics(s: str) -> str:
    return ''.join(c for c in unicodedata.normalize('NFD', s) if unicodedata.category(c) != 'Mn')


def load_html() -> str:
    return HTML_FILE.read_text(encoding='utf-8')


def load_street_db(html: str, errors: list) -> list:
    start_tag, end_tag = 'const STREET_DB = ', 'const STREET_CURRICULUM'
    a = html.find(start_tag)
    b = html.find(end_tag)
    if a < 0 or b < 0:
        errors.append("Could not locate STREET_DB in the HTML file.")
        return []
    raw = html[a + len(start_tag):b].strip()
    if raw.endswith(';'):
        raw = raw[:-1]
    try:
        return json.loads(raw)
    except json.JSONDecodeError as e:
        errors.append(f"STREET_DB is not valid JSON: {e}")
        return []


def option_thai(opt: str):
    """Thai part of a 'roman (Thai)' option, or None for an English-only option."""
    m = re.search(r'\(([^)]*)\)\s*$', opt or '')
    if m and THAI.search(m.group(1)):
        return m.group(1)
    return None


def norm_thai(s: str) -> str:
    return re.sub(r'[\s?!]', '', s or '')


def all_strings(item: dict):
    for k, v in item.items():
        if isinstance(v, str):
            yield k, v
        elif isinstance(v, list):
            for x in v:
                if isinstance(x, str):
                    yield k, x
                elif isinstance(x, dict):
                    for kk, vv in x.items():
                        if isinstance(vv, str):
                            yield f'{k}.{kk}', vv
        elif isinstance(v, dict):
            for kk, vv in v.items():
                if isinstance(vv, str):
                    yield f'{k}.{kk}', vv


def roman_fields(item: dict):
    yield 'spoken', item.get('spoken') or ''
    yield 'roman', item.get('roman') or ''
    for w in item.get('words', []):
        yield 'words.ro', w.get('ro') or ''
    yield 'situationDialogue.spoken', (item.get('situationDialogue') or {}).get('spoken') or ''


def test_critical_confusion_pairs(html: str, errors: list):
    """The classic confusion pair (แยก vs อยาก vs ยาก) must never be mixed up."""
    if 'yâak nám' in html:
        errors.append("Critical Error: 'แยกน้ำ' is romanized as 'yâak nám'. It MUST be 'yâek nám'.")
    if re.search(r'อยาก[^\n\'\"]*yâak', html) or re.search(r'อยาก[^\n\'\"]*yâek', html):
        errors.append("Critical Error: 'อยาก' (want) must be romanized as low-tone 'yàak', never falling 'yâak' or 'yâek'.")


def test_ko_kai_g_romanization(html: str, errors: list):
    """Unaspirated initial 'ก' (ko kai) is romanized with 'g', not 'k'."""
    forbidden = [
        (r'\bkin\b', 'กิน must be romanized as "gin", not "kin"'),
        (r'\bkài\b', 'ไก่ must be romanized as "gài", not "kài"'),
        (r'\bkaa\b', 'กา must be romanized as "gaa", not "kaa"'),
        (r'\bkee\b', 'เก must be romanized as "gee", not "kee"'),
        (r'\bkǔay', 'ก๋วยเตี๋ยว must be romanized with "g" ("gǔai-dtǐao"), not "kǔay"'),
        (r'\bpai kan\b', 'ไปกัน must be romanized as "bpai gan", not "pai kan"'),
    ]
    for pat, msg in forbidden:
        for m in re.finditer(pat, html, re.IGNORECASE):
            line_no = html[:m.start()].count('\n') + 1
            errors.append(f"[html:{line_no}] {msg} (found '{m.group(0)}')")


def test_conversation_turns(html: str, errors: list):
    """แยก / อยาก must not be swapped inside THAI_CONVO_TURNS_MAP."""
    convo_match = re.search(r'const THAI_CONVO_TURNS_MAP = (\{.*?\n    \});', html, re.DOTALL)
    if not convo_match:
        errors.append("Could not locate THAI_CONVO_TURNS_MAP in HTML file.")
        return 0
    turns = re.findall(r"script:\s*'([^']+)',\s*spoken:\s*'([^']+)'", convo_match.group(1))
    for script, spoken in turns:
        if 'แยก' in script and 'yâak' in spoken:
            errors.append(f"Conversation error: Script has 'แยก' but spoken has 'yâak': '{script}' -> '{spoken}'")
        if 'อยาก' in script and 'yâek' in spoken:
            errors.append(f"Conversation error: Script has 'อยาก' but spoken has 'yâek': '{script}' -> '{spoken}'")
    return len(turns)


def test_ids_and_shape(db: list, errors: list):
    seen = set()
    for item in db:
        iid = item.get('id', '?')
        if iid in seen:
            errors.append(f"[{iid}] Duplicate item id.")
        seen.add(iid)
        for key in ('thai', 'roman', 'meaning', 'tts', 'words', 'situationPrompt', 'situationCorrect', 'situationDistractors'):
            if not item.get(key):
                errors.append(f"[{iid}] Missing field '{key}'.")


def test_banned_spellings(db: list, errors: list):
    for item in db:
        iid = item.get('id', '?')
        for field, text in all_strings(item):
            for pat, msg in BANNED_ANYWHERE:
                if iid == 'ST_khrap' and 'khráp' in pat:
                    continue
                m = re.search(pat, text)
                if m:
                    errors.append(f"[{iid}] {field}: {msg} (found '{m.group(0)}')")
        checked = list(roman_fields(item)) + [('situationCorrect', item.get('situationCorrect') or '')] + \
            [('situationDistractors', d) for d in item.get('situationDistractors', [])]
        for field, text in checked:
            for pat, msg in BANNED_IN_ROMAN:
                m = re.search(pat, text)
                if m:
                    errors.append(f"[{iid}] {field}: {msg} (found '{m.group(0)}')")
        # rǒe belongs to เหรอ only, never to หรือ
        for w in item.get('words', []):
            if w.get('th') == 'หรือ' and 'rǒe' in (w.get('ro') or ''):
                errors.append(f"[{iid}] words: หรือ is 'rɯ̌ɯ'; 'rǒe' is only for เหรอ.")
        diag = item.get('situationDialogue') or {}
        for th, ro, field in ((item.get('thai') or '', item.get('roman') or '', 'roman'),
                              (item.get('thai') or '', item.get('spoken') or '', 'spoken'),
                              (diag.get('thai') or '', diag.get('spoken') or '', 'situationDialogue.spoken')):
            if 'หรือ' in th and 'rǒe' in ro and not re.search(r'เหรอ|หรอ', th):
                errors.append(f"[{iid}] {field}: หรือ is 'rɯ̌ɯ'; 'rǒe' is only for เหรอ.")


def test_roman_has_no_thai(db: list, errors: list):
    for item in db:
        for field, text in roman_fields(item):
            if THAI.search(text):
                errors.append(f"[{item.get('id')}] {field}: Thai letters inside a romanisation: '{text}'")


def test_vowel_orthography(db: list, errors: list):
    for item in db:
        iid = item.get('id', '')
        for w in item.get('words', []):
            th = w.get('th', '')
            base_ro = strip_diacritics(w.get('ro', '')).lower()
            if 'แ' in th and not any(x in base_ro for x in ['ae', 'ɛ', 'e']):
                errors.append(f"[{iid}] Vowel error: '{th}' has vowel 'แ' but roman '{w.get('ro')}' lacks ae/ɛ.")
            if 'า' in th and not any(v in th for v in 'เแโไใ') and 'a' not in base_ro:
                errors.append(f"[{iid}] Vowel error: '{th}' has vowel 'า' but roman '{w.get('ro')}' lacks a/aa.")


def test_options(db: list, errors: list):
    """Exactly one correct answer, three distinct distractors, one option format per card."""
    for item in db:
        iid = item.get('id')
        corr = (item.get('situationCorrect') or '').strip()
        ds = [d.strip() for d in item.get('situationDistractors', [])]
        if len(ds) != 3:
            errors.append(f"[{iid}] Needs exactly 3 distractors, has {len(ds)}.")
        opts = [corr] + ds
        if len(set(o.lower() for o in opts)) != len(opts):
            errors.append(f"[{iid}] Duplicate options: {opts}")
        thais = [norm_thai(option_thai(o)) for o in opts if option_thai(o)]
        if len(set(thais)) != len(thais):
            errors.append(f"[{iid}] Two options carry the same Thai: {opts}")
        if thais and len(thais) != len(opts):
            errors.append(f"[{iid}] Mixed option formats (some with Thai, some English-only): {opts}")
        for o in opts:
            if not option_thai(o) and THAI.search(o):
                errors.append(f"[{iid}] Meaning option must be English-only: '{o}'")


def test_response_audio(db: list, errors: list):
    """After answering, the learner hears the correct answer itself."""
    for item in db:
        iid = item.get('id')
        th = option_thai(item.get('situationCorrect') or '')
        rt = item.get('responseTts')
        if th and norm_thai(rt) != norm_thai(th):
            errors.append(f"[{iid}] responseTts '{rt}' is not the correct answer '{th}'.")
        if rt is not None and not THAI.search(rt or ''):
            errors.append(f"[{iid}] responseTts has no Thai: '{rt}'")


def test_learner_gender(db: list, errors: list):
    """Learner-side lines are stored in one gender (female); the app converts at display time."""
    for item in db:
        iid = item.get('id')
        if iid in MALE_FORM_ITEMS:
            continue
        fields = [(k, item.get(k) or '') for k in ('situationCorrect', 'responseTts', 'thai', 'spoken', 'roman', 'tts')]
        diag = item.get('situationDialogue') or {}
        if LEARNER_SPEAKER.match(diag.get('speaker') or ''):
            fields += [(f'situationDialogue.{k}', diag.get(k) or '') for k in ('thai', 'spoken', 'tts')]
        for field, text in fields:
            m = MALE_MARK.search(text)
            if m:
                errors.append(f"[{iid}] {field}: learner-side male form '{m.group(0)}' in '{text}'")
            if 'ค่ะ/ครับ' in text or 'khâ/kháp' in text:
                errors.append(f"[{iid}] {field}: mixed-gender learner line '{text}'")


def test_own_line_leak(db: list, errors: list):
    """If the dialogue line IS the answer, it must be marked as the learner's own line."""
    for item in db:
        diag = item.get('situationDialogue') or {}
        th = option_thai(item.get('situationCorrect') or '')
        if th and diag.get('thai') and norm_thai(diag['thai']) == norm_thai(th):
            if not LEARNER_SPEAKER.match(diag.get('speaker') or ''):
                errors.append(f"[{item.get('id')}] Dialogue states the answer but speaker is '{diag.get('speaker')}', not the learner.")


def test_words_match_phrase(db: list, errors: list):
    """For a plain phrase, the word breakdown must spell the phrase."""
    skipped = 0
    for item in db:
        thai = item.get('thai') or ''
        if '/' in thai or '…' in thai:
            skipped += 1  # list of alternatives or a pattern with a gap
            continue
        cat = ''.join(w.get('th', '') for w in item.get('words', []))
        if cat != re.sub(r'\s', '', thai):
            errors.append(f"[{item.get('id')}] words[] spell '{cat}' but the phrase is '{thai}'.")
    return skipped


def test_prompts(db: list, errors: list):
    seen = {}
    for item in db:
        iid = item.get('id')
        prompt = (item.get('situationPrompt') or '').strip()
        if prompt in seen:
            errors.append(f"Duplicate scenario prompt between [{seen[prompt]}] and [{iid}].")
        seen[prompt] = iid
        if THAI.search(prompt):
            has_guide = bool(re.search(r'\([^()]*[a-zA-Z][^()]*\)', prompt)) or "'" in prompt
            if not has_guide:
                errors.append(f"[{iid}] Prompt has Thai without romanisation or gloss: '{prompt}'")


def main():
    print("=" * 60)
    print("Running Thai Dataset & Orthography Linter...")
    print("=" * 60)

    errors = []
    html = load_html()
    db = load_street_db(html, errors)

    test_critical_confusion_pairs(html, errors)
    test_ko_kai_g_romanization(html, errors)
    n_turns = test_conversation_turns(html, errors)
    test_ids_and_shape(db, errors)
    test_banned_spellings(db, errors)
    test_roman_has_no_thai(db, errors)
    test_vowel_orthography(db, errors)
    test_options(db, errors)
    test_response_audio(db, errors)
    test_learner_gender(db, errors)
    test_own_line_leak(db, errors)
    n_lists = test_words_match_phrase(db, errors)
    test_prompts(db, errors)

    print(f"Street items read from the HTML: {len(db)}")
    print(f"Conversation turns scanned: {n_turns}")
    print(f"List / pattern items skipped by the word-breakdown check: {n_lists}")

    if errors:
        print(f"\nFAILED: {len(errors)} error(s):")
        for err in errors:
            print(f"  - {err}")
        sys.exit(1)
    print("\nPASSED: 0 errors.")
    sys.exit(0)


if __name__ == '__main__':
    main()
