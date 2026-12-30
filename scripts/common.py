"""Shared helpers: song.json loading, the beat grid, chords and the fretboard."""
import json, os
import numpy as np

TICKS = 12                       # ticks per beat: 6 = eighth, 3 = sixteenth, 4 = triplet eighth
NAMES = 'C Db D Eb E F Gb G Ab A Bb B'.split()
ALIAS = {'C#': 'Db', 'D#': 'Eb', 'F#': 'Gb', 'G#': 'Ab', 'A#': 'Bb', 'Cb': 'B', 'Fb': 'E', 'B#': 'C', 'E#': 'F'}
QUALITY = {                      # suffix -> (intervals, LilyPond chordmode suffix)
    '7': ((0, 4, 7, 10), '7'), 'maj7': ((0, 4, 7, 11), 'maj7'), 'm7': ((0, 3, 7, 10), 'm7'),
    'm7b5': ((0, 3, 6, 10), 'm7.5-'), 'dim': ((0, 3, 6, 9), 'dim'), 'dim7': ((0, 3, 6, 9), 'dim7'),
    '6': ((0, 4, 7, 9), '6'), 'm6': ((0, 3, 7, 9), 'm6'), '': ((0, 4, 7), ''), 'm': ((0, 3, 7), 'm'),
    'mmaj7': ((0, 3, 7, 11), 'm7+'), '9': ((0, 4, 7, 10, 2), '9'), '13': ((0, 4, 7, 10, 9), '7.9.13'),
    '7b9': ((0, 4, 7, 10, 1), '7.9-'), '7#9': ((0, 4, 7, 10, 3), '7.9+'), '7alt': ((0, 4, 10, 1, 3, 8), '7.9+.13-'),
    '7sus4': ((0, 5, 7, 10), 'sus4.7'), 'm9': ((0, 3, 7, 10, 2), 'm9'), 'maj9': ((0, 4, 7, 11, 2), 'maj9'),
    'aug': ((0, 4, 8), 'aug'), '7#5': ((0, 4, 8, 10), '7.5+'), '5': ((0, 7), '1.5'),
}
SUFFIX_ALIAS = {'o7': 'dim7', '°7': 'dim7', 'o': 'dim', '°': 'dim', 'ø': 'm7b5', 'ø7': 'm7b5', '-7': 'm7', 'min7': 'm7',
                '-': 'm', 'min': 'm', 'M7': 'maj7', 'Δ': 'maj7', 'Δ7': 'maj7', '-7b5': 'm7b5', '+': 'aug', '+7': '7#5',
                'sus4': '7sus4', '7sus': '7sus4', 'maj': ''}
STANDARD_TUNING = [64, 59, 55, 50, 45, 40]      # string 1 (high E) .. string 6 (low E)


def flat(name):
    return ALIAS.get(name, name)


def midi(note):
    """'Bb3' -> 58 (C4 = 60, sounding pitch)."""
    return NAMES.index(flat(note[:-1])) + 12 * (int(note[-1]) + 1)


def note_name(m):
    return f'{NAMES[m % 12]}{m // 12 - 1}'


def split_chord(symbol):
    """'Bbm7b5' -> ('Bb', 'm7b5'). Slash bass is ignored."""
    s = symbol.split('/')[0]
    root = s[:2] if len(s) > 1 and s[1] in 'b#' else s[:1]
    suffix = s[len(root):]
    suffix = SUFFIX_ALIAS.get(suffix, suffix)
    if suffix not in QUALITY:
        raise ValueError(f'Unknown chord "{symbol}". Known suffixes: {sorted(QUALITY)}')
    return flat(root), suffix


def chord_tones(symbol):
    root, suffix = split_chord(symbol)
    r = NAMES.index(root)
    return [NAMES[(r + i) % 12] for i in QUALITY[suffix][0]]


SHARPS = {'Db': 'C#', 'Eb': 'D#', 'Gb': 'F#', 'Ab': 'G#', 'Bb': 'A#'}
SHARP_KEYS = {'G major', 'D major', 'A major', 'E major', 'B major', 'F# major', 'C# major',
              'E minor', 'B minor', 'F# minor', 'C# minor', 'G# minor', 'D# minor', 'A# minor'}


class Song:
    """song.json plus everything derived from it. See references/song-format.md."""

    def __init__(self, path):
        self.path = os.path.abspath(path)
        self.dir = os.path.dirname(self.path)
        d = self.raw = json.load(open(path))
        self.bpm = float(d['bpm'])
        self.beat = 60 / self.bpm
        self.bpb = int(d.get('beats_per_bar', 4))
        self.bar1 = float(d['bar1_time'])
        self.swing = float(d.get('swing', 0.67))
        self.key = d.get('key', 'C major')
        self.form = [b.split() if isinstance(b, str) else b for b in d['chords']]
        self.repeat = d.get('repeat_form', True)
        self.first = int(d.get('first_bar', 1))
        self.last = int(d['last_bar'])
        self.beat_times = d.get('beat_times')
        self.tab = d.get('tab', True)        # False for anything without frets: staff only
        self.clef = d.get('clef', 'treble_8' if self.tab else 'treble')
        self.tuning = d.get('tuning', STANDARD_TUNING)
        self.video = d.get('video')
        self.title = d.get('title', '')
        self.B = self.bpb * TICKS            # ticks per bar
        self.uncertain = {self.pos(*u) for u in d.get('uncertain', [])}
        self.notes = self._notes(d.get('notes', {}))
        self.phrases = sorted(
            [dict(kind=p['kind'], a=self.pos(*p['from']), b=self.pos(*p['to']), text=p['text']) for p in d.get('phrases', [])],
            key=lambda p: p['a'])

    # ---- positions -------------------------------------------------------------------------
    def pos(self, bar, beat):
        """(bar, beat) -> tick. beat 1 = downbeat, 2.5 = 'and' of 2, 3.33 / 3.67 = triplets, .25/.75 = sixteenths."""
        return int(bar) * self.B + round((beat - 1) * TICKS)

    def bar_beat(self, tick):
        return tick // self.B, round(tick % self.B / TICKS + 1, 2)

    def time(self, tick):
        """Tick -> seconds, with swing applied to eighths and sixteenths but not to triplets."""
        n, r = divmod(tick, TICKS)
        f = r / TICKS
        if r % 4 or r == 0:                  # binary subdivision
            f = f * 2 * self.swing if f <= .5 else self.swing + (f - .5) * 2 * (1 - self.swing)
        beats = n - self.bpb + f             # beats counted from bar 1 beat 1
        if self.beat_times:                  # measured beats for music without a steady tempo; index 0 = first_bar beat 1
            t, i = np.asarray(self.beat_times, float), beats - (self.first - 1) * self.bpb
            if i <= 0: return float(t[0] + i * (t[1] - t[0]))
            if i >= len(t) - 1: return float(t[-1] + (i - len(t) + 1) * (t[-1] - t[-2]))
            return float(np.interp(i, np.arange(len(t)), t))
        return self.bar1 + beats * self.beat

    # ---- chords ----------------------------------------------------------------------------
    def bar_chords(self, bar):
        i = bar - 1
        if self.repeat: return self.form[i % len(self.form)]
        return self.form[min(max(i, 0), len(self.form) - 1)]

    def chord(self, tick):
        c = self.bar_chords(tick // self.B)
        return c[min(tick % self.B * len(c) // self.B, len(c) - 1)]

    # ---- notes -----------------------------------------------------------------------------
    def _notes(self, bars):
        out = []
        for bar in sorted(bars, key=int):
            for item in filter(None, (x.strip() for x in bars[bar].split(';'))):
                f = item.split(); slide = f[-1] == 'slide'
                if slide: f.pop()
                if len(f) != (4 if self.tab else 3):
                    raise ValueError(f'bar {bar}: "{item}" should be "beat note {"string " if self.tab else ""}length"')
                beat, name, length = float(f[0]), f[1], float(f[-1])
                n = dict(bar=int(bar), beat=beat, t=self.pos(int(bar), beat), name=note_name(midi(name)), midi=midi(name),
                         d=max(1, round(length * TICKS)), slide=slide)
                if self.tab:
                    n['string'] = int(f[2]); n['fret'] = n['midi'] - self.tuning[n['string'] - 1]
                    if not 0 <= n['fret'] <= 24: raise ValueError(f'bar {bar} beat {beat}: {name} is not playable on string {f[2]}')
                out.append(n)
        out.sort(key=lambda n: n['t'])
        for a, b in zip(out, out[1:]):
            if b['t'] <= a['t']: raise ValueError(f"two notes at bar {b['bar']} beat {b['beat']}; the renderer is for single-note lines")
            a['d'] = min(a['d'], b['t'] - a['t'])
        for a, b in zip(out, out[1:]): b['slid'] = a['slide']                # reached by a slide, not picked
        if out: out[-1]['slide'] = False; out[-1]['d'] = min(out[-1]['d'], (self.last + 1) * self.B - out[-1]['t'])
        return out

    def spell(self, name):
        return SHARPS.get(name, name) if self.key in SHARP_KEYS else name

    def kind(self, tick):
        for p in self.phrases:
            if p['a'] <= tick < p['b']: return p['kind']
