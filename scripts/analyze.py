#!/usr/bin/env python3
"""Step 2. Find the beat, the form and note candidates.

    python scripts/analyze.py grid  --work work [--bpm 170]                      tempo, beat phase, backbeat hint
    python scripts/analyze.py form  --work work --bpm 170.02 --beat 0.44 [--chords "Bb7 | Eb7 | ... | Dm7b5 G7 | ..."]
    python scripts/analyze.py notes --work work --song song.json                 candidates per bar + WORK/notes_*.png

`grid` and `form` print rankings, not verdicts: read the top few and confirm them against the pictures and the bass.
"""
import argparse, os, pickle, sys
import numpy as np
import librosa
from common import NAMES, QUALITY, Song, note_name, split_chord

SR = 22050
FORMS = {   # semitones above the key : quality ; '/' = two chords in the bar
    'jazz blues': '0:7 5:7 0:7 0:7 5:7 6:dim 0:7 4:m7b5/9:7 2:m7 7:7 0:7/9:7 2:m7/7:7',
    'quick-change blues': '0:7 5:7 0:7 0:7 5:7 5:7 0:7 0:7 7:7 5:7 0:7 7:7',
    'basic blues': '0:7 0:7 0:7 0:7 5:7 5:7 0:7 0:7 7:7 5:7 0:7 7:7',
    'minor blues': '0:m7 5:m7 0:m7 0:m7 5:m7 5:m7 0:m7 0:m7 8:7 7:7 0:m7 7:7',
}


def load(work, name):
    p = os.path.join(work, 'stems', name + '.wav')
    return librosa.load(p if os.path.exists(p) else os.path.join(work, 'mono.wav'), sr=SR)[0]


def onsets(y, hop=128, delta=.1):
    return librosa.onset.onset_detect(y=y, sr=SR, hop_length=hop, units='time', delta=delta)


def grid(a):
    y = load(a.work, 'drums'); src = 'drums stem'
    mix = librosa.load(os.path.join(a.work, 'mono.wav'), sr=SR)[0]
    if np.sqrt((y ** 2).mean()) < .003 * max(1e-9, np.abs(mix).max()) / .1:
        y, src = mix, 'full mix (no drums found)'
    o = onsets(y); dur = len(y) / SR
    env = librosa.onset.onset_strength(y=y, sr=SR, hop_length=128)
    guess = float(np.atleast_1d(librosa.feature.tempo(onset_envelope=env, sr=SR, hop_length=128, start_bpm=a.bpm or 120))[0])
    print(f'{len(o)} onsets from the {src}; rough tempo {guess:.1f}')
    seen = []
    for base in ([a.bpm] if a.bpm else [guess / 2, guess, guess * 2, guess * 2 / 3, guess * 3 / 2]):
        if not 40 <= base <= 320: continue
        best = None
        for bpm in np.arange(base * .97, base * 1.03, .02):
            T = 60 / bpm; ph = np.arange(0, T, .005)
            d = (o[None] - ph[:, None] + T / 2) % T - T / 2
            sc = np.exp(-(d / .012) ** 2).sum(1); i = sc.argmax()
            if best is None or sc[i] > best[0]: best = (sc[i], bpm, ph[i])
        s, bpm, p = best; T = 60 / bpm
        f = ((o - p) / T) % 1; mid = f[(f > .35) & (f < .85)]
        strength = [np.mean([env[min(len(env) - 1, int((p + (4 * k + q) * T) * SR / 128))] for k in range(int((dur - p) / T / 4))]) for q in range(4)]
        seen.append((s / len(o), bpm, p, np.median(mid) if len(mid) else np.nan, strength))
    for s, bpm, p, sw, st in sorted(seen, reverse=True):
        # drift: does the same grid still fit late in the take?
        T = 60 / bpm; r = [np.median(((o[(o >= u) & (o < u + dur / 4)] - p + T / 2) % T - T / 2)) * 1000 for u in np.arange(4) * dur / 4 if ((o >= u) & (o < u + dur / 4)).any()]
        print(f'bpm {bpm:7.2f}  first beat {p:.3f} s  onsets on grid {s:.0%}  offbeat at {sw:.2f}  drift by quarter {np.round(r).astype(int).tolist()} ms  accents of 4 beats {np.round(st, 1).tolist()}')
    print('If drift grows steadily past 40 ms the tempo is not constant: list the beats in "beat_times" instead of trusting one bpm.')


def chroma(y, lo='E2', octaves=4):
    c = librosa.feature.chroma_cqt(y=y, sr=SR, hop_length=256, fmin=librosa.note_to_hz(lo), n_octaves=octaves, norm=None)
    return c, librosa.times_like(c, sr=SR, hop_length=256)


def template(root, quality):
    z = np.zeros(12)
    for i, iv in enumerate(QUALITY[quality][0][:4]): z[(root + iv) % 12] = [1.5, 1, .6, 1][i]
    return (z - z.mean()) / z.std()


def form(a):
    T = 60 / a.bpm; mix = librosa.load(os.path.join(a.work, 'mono.wav'), sr=SR)[0]
    backing = mix - load(a.work, 'guitar') if a.minus_guitar else mix
    c, t = chroma(backing); dur = len(mix) / SR
    half = a.beats // 2 or 1; H = a.beats / half
    def rows(off):
        X = []
        for h in range(int((dur - a.beat - off * T) / (H * T))):
            u = a.beat + (off + H * h) * T; v = c[:, (t >= u) & (t < u + H * T)].mean(1)
            v = np.log1p(v / (np.median(c) + 1e-9)); X.append((v - v.mean()) / (v.std() + 1e-9))
        return np.array(X)
    X = {o: rows(o) for o in range(a.beats)}
    cands = []
    if a.chords:
        bars = [b.split() for b in a.chords.replace('||', '|').strip('| ').split('|')]
        cands.append(('given chords', [[(NAMES.index(split_chord(s)[0]), split_chord(s)[1]) for s in b] for b in bars]))
    else:
        for n, f in FORMS.items():
            for k in range(12):
                cands.append((f'{n} in {NAMES[k]}', [[((int(x.split(":")[0]) + k) % 12, x.split(':')[1]) for x in b.split('/')] for b in f.split()]))
    res = []
    for name, bars in cands:
        tm = np.array([template(*b[min(i * len(b) // half, len(b) - 1)]) for b in bars for i in range(half)])
        for off in range(a.beats):
            for start in range(len(bars)):
                idx = (np.arange(len(X[off])) + half * start) % len(tm)
                res.append((float((X[off] * tm[idx]).mean()), name, off, start))
    res.sort(reverse=True)
    # hi-hat on 2 and 4: compare the treble hits on alternating beats
    hi = np.abs(librosa.stft(mix, n_fft=512, hop_length=128)); hi = np.sqrt((hi[librosa.fft_frequencies(sr=SR, n_fft=512) > 5000] ** 2).sum(0))
    hit = lambda q: np.median([hi[max(0, int((a.beat + (2 * k + q) * T - .03) * SR / 128)):int((a.beat + (2 * k + q) * T + .05) * SR / 128)].max() for k in range(1, int((dur - a.beat) / T / 2) - 1)])
    h0, h1 = hit(0), hit(1); clear = a.beats == 4 and max(h0, h1) > 1.5 * min(h0, h1); loud = 0 if h0 > h1 else 1
    print('score  form                        downbeat         first full bar is form bar   bar1_time   hi-hat on 2 and 4')
    for s, name, off, start in res[:8]:
        first = a.beat + off * T; top = first + ((-start) % (len(cands[0][1]))) * a.beats * T
        print(f'{s:.3f}  {name:26s}  +{off} beat(s) {first:6.3f} s   {start + 1:3d}   {top:.3f}   {('yes' if (off + 1) % 2 == loud else 'no') if clear else '-'}')
    print('bar1_time is the first top of the form. Rows that differ by one beat are common: prefer the one with the hi-hat on 2 and 4, then confirm it against where chords visibly change.')
    if not a.chords:
        off = res[0][2]; print(f'\nChord guesses per bar, downbeat +{off}:')
        lib = [(NAMES[r] + q, template(r, q)) for r in range(12) for q in ('7', 'maj7', 'm7', 'm7b5', 'dim')]
        for i in range(0, len(X[off]) - half + 1, half):
            out = []
            for x in X[off][i:i + half]:
                k = sorted(((float((x * z).mean()), n) for n, z in lib), reverse=True)[:3]; out.append(' '.join(f'{n}({v:.2f})' for v, n in k))
            print(f'{i // half + 1:3d}  {a.beat + (off + i // half * a.beats) * T:6.1f} s  ' + '  |  '.join(out))


def candidates(work):
    """basic-pitch on the lead stem and the mix (cached)."""
    cache = os.path.join(work, 'candidates.pkl')
    if os.path.exists(cache): return pickle.load(open(cache, 'rb'))
    import pathlib, basic_pitch
    from basic_pitch.inference import predict
    model = next(pathlib.Path(basic_pitch.__file__).parent.rglob('*.onnx'))
    R = {}
    for n, f in (('lead', os.path.join(work, 'stems', 'guitar.wav')), ('mix', os.path.join(work, 'mono.wav'))):
        if not os.path.exists(f): continue
        ev = predict(f, model, onset_threshold=.5, frame_threshold=.3, minimum_note_length=70, minimum_frequency=40, maximum_frequency=2100)[2]
        R[n] = sorted((float(s), float(e), int(m), float(v)) for s, e, m, v, _ in ev)
    pickle.dump(R, open(cache, 'wb')); return R


def loudest_line(y, lo=43, n=45):
    """Follow the loudest fundamental: [(start, end, midi, dB)]. The soloist is normally louder than the backing."""
    H = 128
    C = np.abs(librosa.cqt(y, sr=SR, hop_length=H, fmin=librosa.midi_to_hz(lo - .4), n_bins=5 * (n + 21), bins_per_octave=60, filter_scale=.55))
    S = C.reshape(n + 21, 5, -1).max(1); t = librosa.times_like(S, sr=SR, hop_length=H)
    sal = np.array([S[k] + .5 * S[k + 12] + .35 * S[k + 19] - .9 * (S[k - 12] if k >= 12 else 0) - .6 * (S[k - 19] if k >= 19 else 0) for k in range(n)]).clip(0)
    dB = 20 * np.log10(sal / np.percentile(sal.max(0), 99) + 1e-6); pk, pv = sal.argmax(0), dB.max(0)
    pk = np.array([np.bincount(pk[max(0, i - 4):i + 5]).argmax() for i in range(len(pk))])
    out, i = [], 0
    while i < len(t):
        if pv[i] < -15: i += 1; continue
        j = i
        while j + 1 < len(t) and pk[j + 1] == pk[i] and pv[j + 1] >= -18: j += 1
        if t[j] - t[i] >= .07: out.append((t[i], t[j], int(pk[i]) + lo, float(pv[i:j + 1].max())))
        i = j + 1
    return out


def notes(a):
    s = Song(a.song); y = librosa.load(os.path.join(a.work, 'mono.wav'), sr=SR)[0]; lead = load(a.work, 'guitar')
    R = candidates(a.work); L = loudest_line(y)
    where = lambda t: divmod((t - s.time(s.first * s.B)) / s.beat + .15, s.bpb)
    # The soloist's tuning against the band separates the two: the band sits on one offset, the player on another.
    print(f'tuning of the mix {librosa.estimate_tuning(y=y, sr=SR) * 100:+.0f} cents, of the lead stem {librosa.estimate_tuning(y=lead, sr=SR) * 100:+.0f} cents')
    print('bar chord | loudest line: beat note/length(dB) || single-note onsets in the lead stem || chords in the lead stem (backing bleed)')
    ev = R.get('lead', R['mix']); groups = []
    for n in ev:
        if groups and n[0] - groups[-1][0][0] < .05: groups[-1].append(n)
        else: groups.append([n])
    for b in range(s.first, s.last + 1):
        k = b - s.first
        fl = ' '.join(f'{where(u)[1] - .15 + 1:.2f}{note_name(m)}/{(e - u) / s.beat:.1f}({v:.0f})' for u, e, m, v in L if where(u)[0] == k)
        sel = [g for g in groups if where(g[0][0])[0] == k]
        fmt = lambda G: ' '.join(f'{where(g[0][0])[1] - .15 + 1:.2f}[' + ','.join(note_name(n[2]) + ('' if n[3] > .45 else '?') for n in sorted(g, key=lambda n: -n[3])) + ']' for g in G)
        print(f"{b:3d} {' '.join(s.bar_chords(b)):10s}| {fl} || {fmt([g for g in sel if len({n[2] for n in g}) < 3])} || {fmt([g for g in sel if len({n[2] for n in g}) >= 3])}")
    pictures(s, a.work, y, ev)


def pictures(s, work, y, ev, per=4, rows=3):
    import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
    lo, n = 45, 40
    C = np.abs(librosa.cqt(y, sr=SR, hop_length=256, fmin=librosa.midi_to_hz(lo - 1 / 3), n_bins=3 * n, bins_per_octave=36, filter_scale=.8)); t = librosa.times_like(C, sr=SR, hop_length=256)
    starts = list(range(s.first, s.last + 1, per))
    for pg in range(0, len(starts), rows):
        fig, ax = plt.subplots(rows, 1, figsize=(22, 21), squeeze=False); ax = ax[:, 0]
        for r, a in zip(range(rows), ax):
            if pg + r >= len(starts): a.axis('off'); continue
            b = starts[pg + r]; u, v = s.time(b * s.B), s.time((b + per) * s.B); m = (t >= u - .1) & (t <= v + .1)
            if not m.any(): a.axis('off'); continue
            X = librosa.amplitude_to_db(C[:, m], ref=C[:, m].max()); T = s.beat
            a.imshow(X, origin='lower', aspect='auto', extent=[-.1 / T, (t[m][-1] - u) / T, -.5, n - .5], vmin=-32, vmax=0, cmap='magma')
            for q in range(per * s.bpb + 1): a.axvline(q, color='w' if q % s.bpb == 0 else 'gray', lw=1.5 if q % s.bpb == 0 else .6)
            for e in ev:
                if u - .05 < e[0] < v: a.plot([(e[0] - u) / T, (min(e[1], v) - u) / T], [e[2] - lo] * 2, color='cyan', lw=1)
            for k in s.notes:
                if b * s.B <= k['t'] < (b + per) * s.B: a.plot((s.time(k['t']) - u) / T, k['midi'] - lo, 'o', mfc='none', mec='lime', ms=11, mew=2)
            a.set_yticks(range(n)); a.set_yticklabels([note_name(lo + i) for i in range(n)], fontsize=9)
            a.set_xticks([i * s.bpb + .1 for i in range(per)]); a.set_xticklabels([f"bar {b + i}: {' '.join(s.bar_chords(b + i))}" for i in range(per)])
        plt.tight_layout(); f = os.path.join(work, f'notes_{pg // rows + 1}.png'); plt.savefig(f, dpi=62); plt.close(); print('wrote', f)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); sub = ap.add_subparsers(dest='cmd', required=True)
    g = sub.add_parser('grid'); g.add_argument('--work', default='work'); g.add_argument('--bpm', type=float)
    f = sub.add_parser('form'); f.add_argument('--work', default='work'); f.add_argument('--bpm', type=float, required=True); f.add_argument('--beat', type=float, required=True, help='time of any beat')
    f.add_argument('--beats', type=int, default=4); f.add_argument('--chords'); f.add_argument('--minus-guitar', action='store_true')
    n = sub.add_parser('notes'); n.add_argument('--work', default='work'); n.add_argument('--song', required=True)
    a = ap.parse_args(); {'grid': grid, 'form': form, 'notes': notes}[a.cmd](a)
