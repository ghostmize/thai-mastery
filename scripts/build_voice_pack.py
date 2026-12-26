"""Builds the recorded conversation voices: audio/<voice>/<hash>.mp3 + audio/manifest.js.

Usage:  node scripts/list_voice_clips.js clips.json
        python scripts/build_voice_pack.py clips.json [--voices th-m,th-m2] [--limit N] [--out DIR]
Needs:  pip install edge-tts, and ffmpeg on the PATH. Free. Only lesson text is sent.
Only missing clips are made, so run it again after changing any conversation text.
th-f is off by default: the service was refusing that voice (2026-12-26), and the app's normal online voice is
already a woman, so the barista uses that. Add it with --voices th-m,th-m2,th-f when it works again.
"""
import argparse, asyncio, json, os, subprocess, sys, tempfile
import edge_tts

VOICES = {
    'th-m':  dict(voice='th-TH-NiwatNeural', pitch='-32Hz', rate='-4%'),      # vendor, driver, Ton: deeper
    'th-m2': dict(voice='th-TH-NiwatNeural', pitch='+16Hz', rate='+0%'),      # you
    'th-f':  dict(voice='th-TH-PremwadeeNeural', pitch='+0Hz', rate='+0%'),   # barista / cashier
}
# Trim the silence the service adds at both ends, keep 0.12 s; small mono files for the phone
TRIM = 'silenceremove=start_periods=1:start_threshold=-50dB:start_silence=0.05'
FILTER = f'{TRIM},areverse,silenceremove=start_periods=1:start_threshold=-50dB:start_silence=0.12,areverse'


async def make(clip, out, sem, failed):
    path = os.path.join(out, clip['key'], clip['hash'] + '.mp3')
    if os.path.exists(path) and os.path.getsize(path) > 800:
        return
    async with sem:
        for attempt in range(4):
            fd, raw = tempfile.mkstemp(suffix='.mp3'); os.close(fd)
            part = path + '.part'
            try:
                await asyncio.wait_for(edge_tts.Communicate(clip['text'], **VOICES[clip['key']]).save(raw), 30)
                p = await asyncio.create_subprocess_exec('ffmpeg', '-y', '-v', 'error', '-i', raw, '-af', FILTER, '-ac', '1', '-ar', '24000',
                                                         '-c:a', 'libmp3lame', '-b:a', '32k', '-map_metadata', '-1', '-f', 'mp3', part, stderr=subprocess.PIPE)
                _, err = await p.communicate()
                if p.returncode or os.path.getsize(part) < 800:
                    raise RuntimeError((err or b'').decode()[:200] or 'empty clip')
                os.replace(part, path)
                return
            except Exception as e:  # network hiccup: wait and try again
                last = e
                await asyncio.sleep(1.5 * (attempt + 1))
            finally:
                for f in (raw, part):
                    if os.path.exists(f): os.remove(f)
        failed.append((clip['key'], clip['text'], repr(last)[:160]))


async def main():
    ap = argparse.ArgumentParser(); ap.add_argument('clips'); ap.add_argument('--limit', type=int); ap.add_argument('--out'); ap.add_argument('--voices', default='th-m,th-m2')
    a = ap.parse_args()
    out = a.out or os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'audio')
    clips = json.load(open(a.clips, encoding='utf-8'))
    use = a.voices.split(',')
    clips = [c for c in clips if c['key'] in use]
    if a.limit: clips = clips[::max(1, len(clips) // a.limit)][:a.limit]
    for k in use: os.makedirs(os.path.join(out, k), exist_ok=True)
    sem, failed = asyncio.Semaphore(10), []
    await asyncio.gather(*(make(c, out, sem, failed) for c in clips))
    man, size = {}, 0
    for c in clips:
        p = os.path.join(out, c['key'], c['hash'] + '.mp3')
        if os.path.exists(p): man.setdefault(c['key'], {})[c['hash']] = 1; size += os.path.getsize(p)
    with open(os.path.join(out, 'manifest.js'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('// Made by scripts/build_voice_pack.py: which conversation lines have a recorded voice\nwindow.AUDIO_MANIFEST = '
                + json.dumps(man, separators=(',', ':')) + ';\n')
    print(sum(map(len, man.values())), 'clips,', round(size / 1e6, 1), 'MB,', len(failed), 'failed')
    for x in failed[:10]: print('  ', *x)
    sys.exit(1 if failed else 0)

asyncio.run(main())
