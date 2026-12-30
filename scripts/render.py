#!/usr/bin/env python3
"""Render the annotated review video from song.json.

    python scripts/render.py song.json --work work --out review.mp4 [--pdf solo.pdf] [--midi solo.mid] [--still 12.5 ...]

The layout constants below ARE the format. Change song.json, not these.
"""
import argparse, json, math, os, subprocess
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from common import TICKS, Song
from engrave import Engraver, LEFT, SS, TALL_H

HERE = os.path.dirname(os.path.abspath(__file__))
W, VIDEO_H = 1920, 1080
STRIP_H, HEAD_H, SCORE_H, STAFF_Y = 56, 92, 360, 130        # caption strip, strip + legend, score area, top staff line
FILL = {'good': (0, 122, 56), 'off': (200, 24, 24), 'time': (205, 108, 0)}
TINT = {'good': (205, 240, 214), 'off': (255, 212, 208), 'time': (255, 226, 178)}
LEGEND = {'good': 'Good phrase', 'off': 'Off chord tones', 'time': 'Unsteady time'}
PLAYHEAD = (20, 90, 255)
PLAYHEAD_LAG = .012                                         # seconds; the line meets the note as the pick hits
SLOW = .6
CARD_SECONDS = 2
SR = 48000


def font(weight, size):
    return ImageFont.truetype(os.path.join(HERE, '..', 'assets', 'fonts', f'NotoSansSC-Latin-{weight}.otf'), size)


F_CAPTION, F_LEGEND, F_TITLE, F_CARD = font('Bold', 34), font('Regular', 26), font('Bold', 30), font('Bold', 110)


def ff(*args):
    subprocess.run(['ffmpeg', '-v', 'error', '-y', *map(str, args)], check=True)


def filters():
    return subprocess.run(['ffmpeg', '-hide_banner', '-filters'], capture_output=True, text=True).stdout


class Page:
    def __init__(self, song, eng, name, b0, b1):
        self.s, self.b0, self.b1 = song, b0, b1
        base = eng.strip(name, b0, b1)
        self.src = np.array(Image.open(base + '.png').convert('RGB'))[:, :W]
        if (self.src[-3:].min(2) < 90).any():               # ran off the page: engrave again on a taller one
            base = eng.strip(name, b0, b1, TALL_H)
            self.src = np.array(Image.open(base + '.png').convert('RGB'))[:, :W]
        dark = self.src.min(2) < 90
        rows = np.where(dark[:, 60:1800].mean(1) > .9)[0]
        self.src_top, self.src_bot = rows[0], rows[-1]      # first staff line, last TAB line
        ink = np.where(dark.any(1))[0]
        self.above, self.below = self.src_top - ink[0], ink[-1] - self.src_top
        self.x_note, self.x_bar = {}, {}
        for line in open(base + '.txt'):
            tag, moment, x, a, b = line.split()
            t = round(float(moment) * 4 * TICKS) + b0 * song.B
            if tag == 'B':
                if float(x) > 5: self.x_bar.setdefault(t, float(a) * SS + LEFT)
            else: self.x_note[t] = (float(a) + float(b)) / 2 * SS + LEFT
        end = (b1 + 1) * song.B
        self.t1 = clock(song, end)
        self.anchors = sorted([(clock(song, k), v) for k, v in self.x_note.items()] + [(self.t1 - .001, W - LEFT - 6)])

    def paint(self, staff_y, height):
        shift = staff_y - self.src_top
        can = np.full((height, W, 3), 255, np.uint8)
        y0, src = max(0, shift), self.src[max(0, -shift):]
        n = min(height - y0, src.shape[0])
        can[y0:y0 + n] = src[:n]
        self.top, self.bot = staff_y, self.src_bot + shift
        f, B = can.astype(float) / 255, self.s.B
        start, end = self.b0 * B, (self.b1 + 1) * B
        for p in self.s.phrases:
            a, b = max(p['a'], start), min(p['b'], end)
            xs = [v for q, v in self.x_note.items() if a <= q < b]
            if a >= b or not xs: continue
            nxt = [v for q, v in self.x_note.items() if q >= b]
            x0 = self.x_bar.get(a, min(xs) - 26) + 3 if p['a'] < start else min(xs) - 24
            x1 = self.x_bar[b] - 4 if b % B == 0 and b in self.x_bar else (min(nxt) - 24 if nxt else W - LEFT - 4)
            if p['b'] > end: x1 = W - LEFT - 4
            f[max(0, self.top - 52):self.bot + 22, int(x0):int(x1)] *= np.array(TINT[p['kind']]) / 255
        self.img = (f * 255).astype(np.uint8)

    def x(self, t):
        return float(np.interp(t, [a for a, _ in self.anchors], [x for _, x in self.anchors]))


def clock(song, tick):
    return song.time(tick) + PLAYHEAD_LAG


def layout(pages):
    """Normal scores use the fixed geometry; extreme ledger lines only ever add height, never clip."""
    staff_y = max(STAFF_Y, max(p.above for p in pages) + 2)
    height = max(SCORE_H if pages[0].s.tab else 0, staff_y + max(p.below for p in pages) + (4 if pages[0].s.tab else 34))
    height += (HEAD_H + height) % 2
    for p in pages: p.paint(staff_y, height)
    return height


_heads = {}


def head(title, legend, caption):
    if (title, legend, caption) not in _heads:
        im = Image.new('RGB', (W, HEAD_H), (255, 255, 255)); d = ImageDraw.Draw(im)
        if caption:
            kind, text = caption
            d.rectangle((0, 0, W, STRIP_H - 1), fill=FILL[kind])
            d.text(((W - d.textlength(text, font=F_CAPTION)) / 2, 3), text, font=F_CAPTION, fill=(255, 255, 255))
        if title: d.text((54, 53), title, font=F_TITLE, fill=(24, 26, 30))
        if legend:
            x = W - 54
            for k in ('time', 'off', 'good'):
                x -= d.textlength(LEGEND[k], font=F_LEGEND)
                d.text((x, 56), LEGEND[k], font=F_LEGEND, fill=(60, 60, 60)); x -= 32
                d.rounded_rectangle((x, 64, x + 22, 86), 5, fill=FILL[k]); x -= 28
        _heads[(title, legend, caption)] = np.array(im)
    return _heads[(title, legend, caption)]


def panel(page, t, legend, caption):
    f = np.vstack([head(page.s.title, legend, caption), page.img])
    x, y0, y1 = int(page.x(t)), HEAD_H + page.top - 56, HEAD_H + page.bot + 26
    f[y0:y1, x - 2:x + 3] = (f[y0:y1, x - 2:x + 3] * .15 + np.array(PLAYHEAD) * .85).astype(np.uint8)
    return f


def caption_at(song, t):
    """A caption appears just before its phrase and stays at least 2 s, unless the next one is due."""
    P, best = song.phrases, None
    for i, p in enumerate(P):
        st = clock(song, p['a']) - .25
        nxt = clock(song, P[i + 1]['a']) - .25 if i + 1 < len(P) else 1e9
        if st <= t < min(max(clock(song, p['b']) + .6, st + 2), nxt): best = (p['kind'], p['text'])
    return best


def probe(path):
    o = json.loads(subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=nb_frames,avg_frame_rate',
                                   '-of', 'json', path], capture_output=True, text=True, check=True).stdout)['streams'][0]
    a, b = map(int, o['avg_frame_rate'].split('/'))
    return round(a / b), int(o['nb_frames'])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('song'); ap.add_argument('--work', default='work'); ap.add_argument('--out', default='review.mp4')
    ap.add_argument('--pdf'); ap.add_argument('--midi')
    ap.add_argument('--still', type=float, nargs='*', help='only write PNG previews at these times (seconds) to WORK/still_*.png')
    a = ap.parse_args()
    song = Song(a.song); R = os.path.join(a.work, 'render'); os.makedirs(R, exist_ok=True)
    video, wav = os.path.join(a.work, 'video.mp4'), os.path.join(a.work, 'full.wav')
    eng = Engraver(song, R)
    if a.pdf: eng.sheet(a.pdf)
    if a.midi: write_midi(song, a.midi)

    first = 4 if song.first <= 0 else song.first + 3        # a pickup bar shares the first line
    lines = [(song.first, min(first, song.last))]
    while lines[-1][1] < song.last: lines.append((lines[-1][1] + 1, min(lines[-1][1] + 4, song.last)))
    good = [p for p in song.phrases if p['kind'] == 'good']
    pages = [Page(song, eng, f'p{i}', *l) for i, l in enumerate(lines)]
    licks = [Page(song, eng, f'l{i}', p['a'] // song.B, (p['b'] - 1) // song.B) for i, p in enumerate(good)]
    H = HEAD_H + layout(pages + licks)
    fps, frames = probe(video)

    def main_panel(t):
        page = next((p for p in pages if t < p.t1), pages[-1])
        return panel(page, t, True, caption_at(song, t))

    if a.still is not None:
        for t in a.still:
            ff('-ss', t, '-i', video, '-frames:v', 1, f'{R}/v.png')
            Image.fromarray(np.vstack([np.array(Image.open(f'{R}/v.png').convert('RGB')), main_panel(t)])).save(f'{a.work}/still_{t:g}.png')
        return

    enc = ['-c:v', 'libx264', '-preset', 'veryfast', '-crf', '22', '-pix_fmt', 'yuv420p', '-r', fps, '-colorspace', 'bt709',
           '-color_primaries', 'bt709', '-color_trc', 'bt709', '-video_track_timescale', fps * 1000]

    def clip(name, frame, n, t0=None, t1=None, speed=1):
        src = ['-i', video] if t0 is None else ['-ss', f'{t0:.6f}', '-t', f'{t1 - t0:.6f}', '-i', video]
        fc = f'[0]setpts=(PTS-STARTPTS)/{speed},fps={fps}[a];[1]scale=out_color_matrix=bt709:out_range=tv,format=yuv420p[b];[a][b]vstack=shortest=1'
        p = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', *src, '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(fps), '-i', '-',
                              '-filter_complex', fc, '-frames:v', str(n), *map(str, enc), '-an', f'{R}/{name}'], stdin=subprocess.PIPE)
        try:
            for i in range(n): p.stdin.write(frame(i).tobytes())
            p.stdin.close()
        except BrokenPipeError: pass
        if p.wait(): raise RuntimeError(f'ffmpeg failed on {name}')
        parts.append(name)

    import soundfile as sf
    x, sr = sf.read(wav, always_2d=True); assert sr == SR
    spf = SR // fps
    fit = lambda s, n: np.vstack([s[:n], np.zeros((max(0, n - len(s)), s.shape[1]))])

    def fade(s, i=.05, o=.12):
        s = s.copy(); i, o = int(i * SR), int(o * SR)
        s[:i] *= np.linspace(0, 1, i)[:, None]; s[-o:] *= np.linspace(1, 0, o)[:, None]
        return s

    parts, audio = [], []
    clip('main.mp4', lambda i: main_panel(i / fps), frames); audio.append(fade(fit(x, frames * spf), .005, .3))
    if good:
        im = Image.new('RGB', (W, VIDEO_H + H)); word = 'lick' if len(good) == 1 else 'licks'
        ImageDraw.Draw(im).text((W // 2, (VIDEO_H + H) // 2), f'{len(good)} good {word}', font=F_CARD, fill=(255, 255, 255), anchor='mm')
        im.save(f'{R}/card.png')
        ff('-loop', 1, '-t', CARD_SECONDS, '-i', f'{R}/card.png', *enc, '-an', f'{R}/card.mp4'); parts.append('card.mp4')
        audio.append(np.zeros((CARD_SECONDS * SR, x.shape[1])))
        stretch = f'rubberband=tempo={SLOW}:transients=crisp:pitchq=quality' if ' rubberband ' in filters() else f'atempo={SLOW}'
        for i, (p, page) in enumerate(zip(good, licks)):
            t0 = max(0, round((clock(song, p['a']) - .4) * fps) / fps)
            t1 = min(frames / fps, round((clock(song, p['b']) + .3) * fps) / fps)
            for speed in (1, SLOW):
                n = round((t1 - t0) / speed * fps)
                clip(f'lick{i}_{int(speed * 100)}.mp4', lambda j: panel(page, t0 + j / fps * speed, False, ('good', p['text'])), n, t0, t1, speed)
                s = x[int(t0 * SR):int(t1 * SR)]
                if speed != 1: s = slow(s, stretch, R)
                audio.append(fade(fit(s, n * spf)))
    sf.write(f'{R}/audio.wav', np.vstack(audio), SR)
    open(f'{R}/list.txt', 'w').write(''.join(f"file '{p}'\n" for p in parts))
    ff('-f', 'concat', '-safe', 0, '-i', f'{R}/list.txt', '-i', f'{R}/audio.wav', '-map', '0:v', '-map', '1:a', '-c:v', 'copy',
       '-c:a', 'aac', '-b:a', '256k', '-movflags', '+faststart', a.out)
    print(f'{a.out}: {W}x{VIDEO_H + H}, {fps} fps, {sum(map(len, audio)) / SR:.1f} s, {len(good)} good phrase(s) replayed')


def slow(s, stretch, R):
    """Time-stretch without changing pitch, then remove the filter's own delay."""
    import soundfile as sf
    sf.write(f'{R}/s.wav', np.vstack([s, np.zeros((SR // 2, s.shape[1]))]), SR)
    ff('-i', f'{R}/s.wav', '-af', stretch, f'{R}/s2.wav')
    z = sf.read(f'{R}/s2.wav', always_2d=True)[0]
    env = lambda v: np.sqrt(np.convolve(v.mean(1) ** 2, np.ones(480) / 480, 'same'))
    a, b, tt = env(s), env(z), np.arange(0, len(s) / SR - .2, .004)
    if len(tt) < 20 or a.std() < 1e-6: return z
    ref = np.interp(tt, np.arange(len(a)) / SR, a)
    lag = max(np.arange(-.15, .15, .005), key=lambda l: np.corrcoef(ref, np.interp(tt / SLOW + l, np.arange(len(b)) / SR, b))[0, 1])
    k = int(lag * SR)
    return z[k:] if k > 0 else np.vstack([np.zeros((-k, z.shape[1])), z])


def write_midi(song, path):
    import pretty_midi as pm
    m, ins = pm.PrettyMIDI(initial_tempo=song.bpm), pm.Instrument(26)
    t0 = min(0, song.time(song.first * song.B))
    for n in song.notes:
        ins.notes.append(pm.Note(60 if n['t'] in song.uncertain else 90, n['midi'], song.time(n['t']) - t0, song.time(n['t'] + n['d']) - t0 - .01))
    m.instruments.append(ins); m.write(path)


if __name__ == '__main__':
    main()
