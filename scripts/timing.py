#!/usr/bin/env python3
"""Step 5. Measure how far each note lands from the grid, and suggest unsteady stretches.

    python scripts/timing.py song.json --work work

Several onset estimates vote per note; a note counts only when they agree. Writes WORK/timing_*.png for checking by eye.
"""
import argparse, os
import numpy as np
import librosa
from common import Song
from analyze import candidates, load, SR

HOP = 32


def rise(y, m, t0, w, until):
    """Half-way point of the steepest rise in the note's own harmonics near t0."""
    a = max(0, int((t0 - .4) * SR)); x = y[a:int((t0 + .5) * SR)]; k = np.arange(len(x)); win = np.hanning(int(w * SR)); win /= win.sum(); E = 0
    for h in (1, 2, 3, 4):
        f = 440 * 2 ** ((m - 69) / 12) * h
        if 190 < f < 2500: E = E + np.abs(np.convolve(x * np.exp(-2j * np.pi * f * k / SR), win, 'same')[::HOP]) ** 2
    A = np.sqrt(E); t = (np.arange(len(A)) * HOP + a) / SR
    end = min(t0 + .2, until - .045); s = np.where((t > t0 - .11) & (t < min(t0 + .08, end)))[0]
    if len(s) < 6: return None
    last = np.searchsorted(t, end); pk = A[s[0]:last].max(); best = None
    for i in s[::3]:
        seg = A[i:min(last, i + int(.075 * SR / HOP))]
        if len(seg) < 5: continue
        j = seg.argmax(); r = (seg[j] - A[i]) / pk
        if best is None or r > best[0] + .02: best = (r, i, i + j)
    if best is None or best[0] < .5: return None
    r, i, j = best; return t[i + np.argmax(A[i:j + 1] >= (A[i] + A[j]) / 2)]


def measure(s, work):
    Y = {'lead': load(work, 'guitar'), 'mix': librosa.load(os.path.join(work, 'mono.wav'), sr=SR)[0]}; R = candidates(work); out = []
    for i, n in enumerate(s.notes):
        t0 = s.time(n['t']); nxt = s.time(s.notes[i + 1]['t']) if i + 1 < len(s.notes) else 1e9; v = []
        if t0 < .3 or n.get('slid'): out.append(np.nan); continue
        for k, w in (('lead', .035), ('lead', .05), ('lead', .07), ('mix', .05), ('mix', .07)):
            o = rise(Y[k], n['midi'], t0, w, nxt)
            if o is not None: v.append((o - t0) * 1000)
        for k in R:
            z = [(abs(e[0] - t0 - .01), e[0]) for e in R[k] if e[2] in (n['midi'], n['midi'] + 12) and abs(e[0] - t0) < .11]
            if z: v.append((min(z)[1] - t0) * 1000 - 8)
        b = max(([x for x in v if abs(x - u) <= 18] for u in v), key=len) if v else []
        out.append(float(np.median(b)) if len(b) >= 4 or (len(b) == 3 and len(v) <= 4) else np.nan)
    return np.array(out)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('song'); ap.add_argument('--work', default='work'); a = ap.parse_args()
    s = Song(a.song); d = measure(s, a.work); ok = np.isfinite(d)
    if ok.sum() < 5: print('Too few reliable onsets to judge the time. Do not mark anything as unsteady.'); return
    on = np.array([n['t'] % 12 == 0 for n in s.notes]); base = np.nanmedian(d[on]) if (ok & on).any() else 0; up = np.nanmedian(d[~on]) if (ok & ~on).any() else 0
    print(f'{ok.sum()} of {len(d)} onsets are reliable. Usual placement: on the beat {base:+.0f} ms, off the beat {up:+.0f} ms (against swing {s.swing}).')
    if (ok & ~on).sum() > 8 and abs(up) > 25: print(f"  -> the player's own swing is nearer {s.swing + up / 1000 / s.beat:.2f}; consider setting that")
    bar = None
    for n, x in zip(s.notes, d):
        if n['bar'] != bar: bar = n['bar']; print(f'\n{bar:3d}:', end=' ')
        print(f"{n['beat']:g}{s.spell(n['name'][:-1])}{n['name'][-1]}" + ('?' if not np.isfinite(x) else f'{x:+.0f}'), end='  ')
    print('\n\nSuggested unsteady stretches (2+ neighbouring reliable notes off by 60 ms or more the same way, compared with the usual placement):')
    run, found = [], False
    def flush():
        nonlocal run, found
        if len(run) > 1:
            found = True; p, q = run[0], run[-1]
            print(f"  bar {p[0]['bar']} beat {p[0]['beat']:g} to bar {q[0]['bar']} beat {q[0]['beat']:g}: " + ', '.join(f"{s.spell(n['name'][:-1])}{n['name'][-1]} {r:+.0f} ms" for n, r in run))
        run = []
    for n, x, o in zip(s.notes, d, on):
        if not np.isfinite(x): continue
        r = x - (base if o else up)
        if abs(r) >= 60:
            if run and (run[-1][1] > 0) != (r > 0): flush()
            run.append((n, r))
        else: flush()
    flush()
    if not found: print('  none')
    print('Look at each one in the picture before marking it: slides, ghost notes and wrong rhythms in song.json look like bad time.')
    pictures(s, a.work, load(a.work, 'guitar'), d)


def pictures(s, work, y, d, per=4, rows=4):
    import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
    S = np.abs(librosa.stft(y, n_fft=2048, win_length=1100, hop_length=64)); t = np.arange(S.shape[1]) * 64 / SR; f = librosa.fft_frequencies(sr=SR, n_fft=2048)
    top = max(700, 2.2 * 440 * 2 ** ((np.percentile([n['midi'] for n in s.notes], 90) - 69) / 12)); fs = (f > 90) & (f < top); starts = list(range(s.first, s.last + 1, per))
    for pg in range(0, len(starts), rows):
        fig, ax = plt.subplots(rows, 1, figsize=(26, 28))
        for r, a in enumerate(ax):
            if pg + r >= len(starts): a.axis('off'); continue
            b = starts[pg + r]; u, v = s.time(b * s.B), s.time((b + per) * s.B); m = (t > u - .1) & (t < v)
            if not m.any(): a.axis('off'); continue
            X = 20 * np.log10(S[fs][:, m] + 1e-4); a.pcolormesh((t[m] - u) / s.beat, f[fs], X, vmin=X.max() - 36, vmax=X.max() - 3, cmap='magma', shading='auto')
            for q in range(per * s.bpb): a.axvline(q, color='w', lw=1.2 if q % s.bpb else 3); a.axvline(q + s.swing, color='w', lw=.6, ls=':')
            for n, x in zip(s.notes, d):
                if b * s.B <= n['t'] < (b + per) * s.B:
                    g = np.isfinite(x); p = (s.time(n['t']) + (x / 1000 if g else 0) - u) / s.beat; h = 440 * 2 ** ((n['midi'] - 69) / 12); c = 'cyan' if g else 'lime'
                    a.plot([p, p], [h * .93, h * 1.5], color=c, lw=2); a.text(p + .03, h * 1.5, n['name'] + (f'{x:+.0f}' if g else '?'), color=c, fontsize=13)
            a.set_title(f'bars {b}-{b + per - 1}'); a.set_xlim(-.2, per * s.bpb); a.set_ylim(90, top)
        plt.tight_layout(); p = os.path.join(work, f'timing_{pg // rows + 1}.png'); plt.savefig(p, dpi=58); plt.close(); print('wrote', p)


if __name__ == '__main__':
    main()
