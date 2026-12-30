#!/usr/bin/env python3
"""Step 4 (fretted instruments). See which fret and string each note was played on.

    python scripts/frets.py frame  --work work --at 30                            save a frame to pick points from
    python scripts/frets.py fit    --work work --points points.json               check the calibration
    python scripts/frets.py strips --work work --points points.json --song song.json

points.json: {"time": 30, "frets": 22, "bass": {"0": [x, y], "5": [x, y], ...}, "treble": {...}, "exclude": [[x, y], ...]}
Keys are fret numbers (0 = nut); values are where that fret wire meets the edge of the board, in 1920x1080 pixels.
"bass" is the edge next to the low string, "treble" the edge next to the high string. Give at least 3 points per edge, spread out.
"exclude" is an optional polygon around the fretting hand in that frame.
"""
import argparse, json, os, pickle, sys
import numpy as np
import cv2
from common import Song

W, H = 1560, 150
Y0, Y1 = 20, 130


def geometry(frets):
    dist = lambda n: 1 - 2 ** (-n / 12); k = 1500 / dist(frets)
    return lambda n: 1530 - dist(n) * k


def grab(work, t):
    cap = cv2.VideoCapture(os.path.join(work, 'video.mp4')); fps = cap.get(cv2.CAP_PROP_FPS); cap.set(cv2.CAP_PROP_POS_FRAMES, round(t * fps)); ok, f = cap.read()
    if not ok: sys.exit(f'no frame at {t} s')
    return f


def fit(work, path):
    P = json.load(open(path)); X = geometry(P.get('frets', 22)); src, dst = [], []
    for edge, y in (('bass', Y0), ('treble', Y1)):
        for n, p in P[edge].items(): src.append(p); dst.append((X(int(n)), y))
    H0, _ = cv2.findHomography(np.float32(src), np.float32(dst), 0)      # least squares: every picked point counts
    err = np.linalg.norm(cv2.perspectiveTransform(np.float32(src)[None], H0)[0] - np.float32(dst), axis=1)
    return P, X, H0, err


def ruler(w, X, frets):
    for n in range(1, frets + 1):
        x = int(X(n)); cv2.line(w, (x, 0), (x, 18), (0, 255, 255), 1); cv2.putText(w, str(n), (int((X(n) + X(n - 1)) / 2) - 8, 12), 0, .5, (0, 255, 0), 1)
    return w


def track(work, P, H0):
    """Homography from every third frame back to the calibration frame (SIFT + RANSAC on the board, not the hand)."""
    cache = os.path.join(work, 'neck.pkl'); key = json.dumps(P, sort_keys=True)
    if os.path.exists(cache):
        k, v = pickle.load(open(cache, 'rb'))
        if k == key: return v
    g = cv2.cvtColor(grab(work, P['time']), cv2.COLOR_BGR2GRAY); inv = np.linalg.inv(H0)
    quad = cv2.perspectiveTransform(np.float32([[[-40, Y0 - 25], [W + 60, Y0 - 25], [W + 60, Y1 + 25], [-40, Y1 + 25]]]), inv)[0]
    mask = np.zeros(g.shape, np.uint8); cv2.fillPoly(mask, [np.int32(quad)], 255)
    if P.get('exclude'): cv2.fillPoly(mask, [np.int32(P['exclude'])], 0)
    s = cv2.SIFT_create(4000, contrastThreshold=.02); k0, d0 = s.detectAndCompute(g, mask); P0 = np.float32([k.pt for k in k0])
    y0 = max(0, int(quad[:, 1].min()) - 120); y1 = min(g.shape[0], int(quad[:, 1].max()) + 120)
    cap = cv2.VideoCapture(os.path.join(work, 'video.mp4')); out, i, prev = {}, 0, np.eye(3)
    while True:
        ok, f = cap.read()
        if not ok: break
        if i % 3 == 0:
            k1, d1 = s.detectAndCompute(cv2.cvtColor(f[y0:y1], cv2.COLOR_BGR2GRAY), None); best = None
            if d1 is not None and len(k1) > 30:
                P1 = np.float32([k.pt for k in k1]) + [0, y0]; S0 = 2 - 2 * (d0 @ d1.T) / (np.linalg.norm(d0, axis=1)[:, None] * np.linalg.norm(d1, axis=1)[None] + 1e-9)
                for M in (prev, np.eye(3)):
                    pr = cv2.perspectiveTransform(P0[None], M.astype(np.float64))[0]; S = S0.copy()
                    S[((pr[:, None] - P1[None]) ** 2).sum(2) > 45 ** 2] = 9          # frets look alike: only match nearby
                    j = S.argmin(1); good = S[np.arange(len(j)), j] < .25
                    if good.sum() < 12: continue
                    A, inn = cv2.findHomography(P0[good], P1[j[good]].astype(np.float32), cv2.RANSAC, 3)
                    if A is not None and (best is None or inn.sum() > best[0]): best = (int(inn.sum()), A)
            if best and best[0] > 25: prev = best[1]
            out[i] = (best[0] if best else 0, prev.copy())
        i += 1
    pickle.dump((key, out), open(cache, 'wb')); return out


def strips(work, path, song):
    P, X, H0, _ = fit(work, path); s = Song(song); Hs = track(work, P, H0); fr = P.get('frets', 22); keys = np.array(sorted(Hs))
    q = [v[0] for v in Hs.values()]; print(f'tracking: median {np.median(q):.0f} matches, worst {min(q)}' + ('  <- below 25 the strip may be shifted' if min(q) <= 25 else ''))
    cap = cv2.VideoCapture(os.path.join(work, 'video.mp4')); fps = cap.get(cv2.CAP_PROP_FPS); want = {}
    for i, n in enumerate(s.notes): want.setdefault(max(0, round((s.time(n['t']) + .085) * fps)), []).append(i)
    top = max(14, max((n.get('fret', 0) for n in s.notes), default=14) + 2); left = max(0, int(X(min(top, fr))) - 10); out, j = {}, 0; N = len(s.tuning)
    while True:
        ok, f = cap.read()
        if not ok: break
        for i in want.get(j, []):
            M = H0 @ np.linalg.inv(Hs[int(keys[np.abs(keys - j).argmin()])][1]); w = cv2.warpPerspective(f, M / M[2, 2], (W, H)); n = s.notes[i]
            for st, o in enumerate(s.tuning, 1):
                g, y = n['midi'] - o, 30 + (N - st) * (Y1 - Y0 - 23.5) / (N - 1)
                if 1 <= g <= fr: cv2.circle(w, (int(X(g) * .6 + X(g - 1) * .4), int(y)), 7, (255, 255, 0), 2)      # every place this pitch exists
                if g == 0: cv2.circle(w, (int(X(0)) + 12, int(y)), 7, (255, 255, 0), 2)
            ruler(w, X, fr); lab = f"{n['bar']}.{n['beat']:g} {n['name']}" + (f" s{n['string']} f{n['fret']}" if 'fret' in n else '')
            for c, th in (((255, 255, 255), 4), ((0, 0, 200), 2)): cv2.putText(w, lab, (left + 4, 146), 0, .62, c, th)
            out[i] = w[:, left:]
        j += 1
    ks = sorted(out); R = 12
    for pg in range(0, len(ks), 2 * R):
        L = [cv2.resize(out[k], None, fx=.78, fy=.78, interpolation=cv2.INTER_AREA) for k in ks[pg:pg + 2 * R]]; L += [np.zeros_like(L[0])] * (2 * R - len(L))
        p = os.path.join(work, f'frets_{pg // (2 * R) + 1}.jpg'); cv2.imwrite(p, np.hstack([np.vstack(L[:R]), np.vstack(L[R:])]), [1, 88]); print('wrote', p)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('cmd', choices=['frame', 'fit', 'strips']); ap.add_argument('--work', default='work'); ap.add_argument('--at', type=float, default=5)
    ap.add_argument('--points'); ap.add_argument('--song'); a = ap.parse_args()
    if a.cmd == 'frame': cv2.imwrite(os.path.join(a.work, 'frame.png'), grab(a.work, a.at)); print('wrote', os.path.join(a.work, 'frame.png'))
    elif a.cmd == 'fit':
        P, X, H0, e = fit(a.work, a.points); cv2.imwrite(os.path.join(a.work, 'neck.png'), ruler(cv2.warpPerspective(grab(a.work, P['time']), H0, (W, H)), X, P.get('frets', 22)))
        print('error per point (px):', e.round(1).tolist()); print('wrote', os.path.join(a.work, 'neck.png'), '- the yellow ticks must sit on the fret wires and the inlays under 3, 5, 7, 9, 12')
    else: strips(a.work, a.points, a.song)
