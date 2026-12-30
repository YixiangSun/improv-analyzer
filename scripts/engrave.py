"""LilyPond engraving: staff + TAB + chord names, coloured by phrase, and the x-position of every beat."""
import os, re, subprocess
from common import TICKS, NAMES, QUALITY, SHARP_KEYS, split_chord

COLORS = {'good': (0, .48, .22), 'off': (.80, .08, .08), 'time': (.80, .42, 0)}
FLAT = dict(zip(NAMES, 'c df d ef e f gf g af a bf b'.split()))
SHARP = dict(zip(NAMES, 'c cs d ds e f fs g gs a as b'.split()))
PAGE_W, PAGE_H, TALL_H, DPI, MARGIN, STAFF = 320, 58, 140, 152.4, 9, 25      # mm, mm, mm, dpi, mm, pt: 320 mm at 152.4 dpi = 1920 px
SS = STAFF / 4 / 72.27 * DPI                                     # one staff space in pixels
LEFT = MARGIN / 25.4 * DPI


def lilypond():
    try:
        import lilypond as l
        return str(l.executable())
    except ImportError:
        return 'lilypond'


def lily_root(name):
    return name[0].lower() + {'b': 'f', '#': 's'}.get(name[1:2], '')


class Engraver:
    def __init__(self, song, work):
        self.s, self.work = song, work
        self.names = SHARP if song.key in SHARP_KEYS else FLAT
        os.makedirs(work, exist_ok=True)

    def pitch(self, m):
        o = m // 12 - 1
        return self.names[NAMES[m % 12]] + ("'" * (o - 3) if o >= 3 else ',' * (3 - o))

    # ---- rhythm ----------------------------------------------------------------------------
    def split(self, pos, length, fine):
        """Split a length that starts at `pos` inside a bar into printable durations: [(ticks, lily, tuplet?)]."""
        out = []
        if not fine:                                          # bars of quarters and eighths, 4/4
            E, D = TICKS // 2, {1: '8', 2: '4', 3: '4.', 4: '2', 6: '2.', 8: '1'}
            s, l = pos // E, length // E
            while l:
                r = 8 - s if s == 0 else (4 - s % 4 if s % 4 else 4)
                k = max(x for x in D if x <= min(l, r))
                if s % 2 and k == 3 and s % 4 != 1: k = 1
                out.append((k * E, D[k], None)); s = (s + k) % 8; l -= k
            return out
        D = {3: '16', 6: '8', 9: '8.', 12: '4', 24: '2', 36: '2.', 48: '1'}
        T3 = {4: '8', 8: '4'}
        while length:
            room = TICKS - pos % TICKS
            if room == TICKS and length >= TICKS:             # whole beats
                n = length // TICKS
                b = pos // TICKS
                n = self.s.bpb if b == 0 and n >= self.s.bpb and self.s.bpb in (3, 4) else min(n, 2 if b % 2 == 0 else 1)
                k, t = n * TICKS, None
            else:
                k = min(length, room)
                t = 'trip' if (pos % 3 or k % 3) else None
                if t is None and k not in D: k = 3
            out.append((k, T3[k] if t else D[k], t)); pos += k; length -= k
        return out

    def music(self, b0, b1):
        s, B = self.s, self.s.B
        a0, a1 = b0 * B, (b1 + 1) * B
        spans, pos = [], a0
        for n in s.notes:
            t0, t1 = n['t'], n['t'] + n['d']
            if t1 <= a0 or t0 >= a1: continue
            u, v = max(t0, a0), min(t1, a1)
            if u > pos: spans.append((pos, u, None, False))
            spans.append((u, v, n, t1 > a1)); pos = v
        if pos < a1: spans.append((pos, a1, None, False))
        fine_bars = {b for b in range(b0, b1 + 1) if s.bpb != 4 or any(
            x % (TICKS // 2) for u, v, *_ in spans for x in (u, v) if b * B <= x <= (b + 1) * B)}
        trip_beats = {x // TICKS for u, v, *_ in spans for x in (u, v) if x % 3}
        out, open_trip, drawn = '', False, {n['t'] for u, v, n, _ in spans if n}
        follow = {a['t']: b['t'] for a, b in zip(s.notes, s.notes[1:])}
        for u, v, n, hangs in spans:
            while u < v:
                bar = u // B
                seg = min(v, (bar + 1) * B) - u
                fine = bar in fine_bars
                pieces = self.split(u % B, seg, fine)
                # inside a triplet beat everything has to be written in triplet values
                fixed = []
                p = u
                for k, d, t in pieces:
                    if fine and p // TICKS in trip_beats and k < TICKS or (fine and k == TICKS and p // TICKS in trip_beats):
                        fixed.append((k, {4: '8', 8: '4', 12: '4.'}.get(k) or self._bad(p), 'trip'))
                    else: fixed.append((k, d, None))
                    p += k
                for k, d, t in fixed:
                    if t and not open_trip: out += ' \\tuplet 3/2 {'; open_trip = True
                    u += k
                    if n is None: out += f' r{d}'
                    else:
                        kind = s.kind(n['t'])
                        c = '#(rgb-color %g %g %g)' % COLORS[kind] if kind else 'black'
                        out += (f' \\nc {c}' + (' \\parenthesize' if n['t'] in s.uncertain else '') +
                                f" {self.pitch(n['midi'])}{d}" + (f"\\{n['string']}" if s.tab else '') + ('~' if u < v or hangs else '') +
                                ('\\glissando' if n['slide'] and u == v and follow.get(n['t']) in drawn else ''))
                    if open_trip and u % TICKS == 0: out += ' }'; open_trip = False
                    if u % B == 0 and u < a1: out += ' |\n'
        return out, self.chords(b0, b1)

    def _bad(self, tick):
        bar, beat = self.s.bar_beat(tick)
        raise ValueError(f'bar {bar} beat {beat}: triplets and sixteenths are mixed inside one beat; move the note to one grid')

    def chords(self, b0, b1):
        out = []
        for b in range(b0, b1 + 1):
            c = self.s.bar_chords(b)
            for i, sym in enumerate(c):
                root, suffix = split_chord(sym)
                raw = sym[:2] if len(sym) > 1 and sym[1] in 'b#' else sym[:1]
                beats = self.s.bpb * (i + 1) // len(c) - self.s.bpb * i // len(c)
                dur = {4: '1', 2: '2', 1: '4', 3: '2.'}.get(beats, f'4*{beats}')
                q = QUALITY[suffix][1]
                out.append(f'{lily_root(raw)}{dur}' + (f':{q}' if q else ''))
        return ' '.join(out)

    # ---- output ----------------------------------------------------------------------------
    def key(self):
        k, mode = self.s.key.split()
        return f'\\key {lily_root(k)} \\{mode}'

    NC = r'''nc = #(define-music-function (c m) (color? ly:music?) #{ \once \override NoteHead.color = #c \once \override TabNoteHead.color = #c \once \override Stem.color = #c #m #})
black = #(rgb-color 0 0 0)
exc = { <c e g bf d' a'>1-\markup { \super "13" } <c e g bf ds' af'>1-\markup { \super "7alt" } }
names = \with { chordNameExceptions = #(append (sequential-music-to-chord-exceptions exc #t) ignatzekExceptions) }'''

    def tab_tuning(self):
        from common import STANDARD_TUNING
        if list(self.s.tuning) == STANDARD_TUNING: return ''
        return '\\set TabStaff.stringTunings = \\stringTuning <' + ' '.join(self.pitch(m) for m in reversed(self.s.tuning)) + '> '

    def tab(self, opts=''):
        return f'\\new TabStaff {opts}{{ {self.tab_tuning()}\\mus }}' if self.s.tab else ''

    def strip(self, name, b0, b1, height=PAGE_H):
        """One line of music, 1920 px wide, plus <name>.txt with grob positions."""
        m, ch = self.music(b0, b1)
        base = os.path.join(self.work, name)
        ly = r'''\version "2.24.0" \language "english"
#(set-global-staff-size %d)
#(define port (open-output-file "%s"))
#(define ((dump tag) grob) (let* ((s (ly:grob-system grob))) (if (ly:grob? s) (let* ((x (ly:grob-relative-coordinate grob s X)) (e (ly:grob-extent grob s X)) (m (grob::when grob))) (format port "~a ~a ~a ~a ~a\n" tag (exact->inexact (ly:moment-main m)) x (car e) (cdr e)) (force-output port)))))
%s
\paper { #(set! paper-alist (cons '("p" . (cons (* %d mm) (* %d mm))) paper-alist)) #(set-paper-size "p") indent=0 left-margin=%d\mm right-margin=%d\mm top-margin=2\mm bottom-margin=1\mm oddFooterMarkup=##f evenFooterMarkup=##f oddHeaderMarkup=##f evenHeaderMarkup=##f ragged-right=##f ragged-last=##f ragged-bottom=##t system-system-spacing.basic-distance=#0 top-system-spacing.basic-distance=#0 top-system-spacing.padding=#0 }
mus = { %s \time %d/4 \set Score.currentBarNumber=#%d %s }
\score { << \new ChordNames \with { \names \override ChordName.font-size=#3 } { \chordmode { %s } }
\new Staff { \clef "%s" \override Score.BarNumber.break-visibility=##(#f #t #t) \override Score.BarNumber.font-size=#-1 \omit StringNumber
 \override NoteHead.after-line-breaking=#(dump "N") \override Rest.after-line-breaking=#(dump "R") \override Staff.BarLine.after-line-breaking=#(dump "B") \mus }
%s >>
\layout { \context { \Score \override SpacingSpanner.base-shortest-duration=#(ly:make-moment 1/8) \override SpacingSpanner.uniform-stretching=##t \override StaffGrouper.staff-staff-spacing.basic-distance=#9 } \context { \Staff \override VerticalAxisGroup.default-staff-staff-spacing.basic-distance = #10 } } }
''' % (STAFF, os.path.abspath(base) + '.txt', self.NC, PAGE_W, height, MARGIN, MARGIN, self.key(), self.s.bpb, b0, m, ch, self.s.clef, self.tab('\\with { \\override TabNoteHead.font-size=#1 } '))
        self._run(base, ly)
        subprocess.run(['pdftoppm', '-r', str(DPI), '-png', '-singlefile', base + '.pdf', base], check=True)
        return base

    def _run(self, base, ly):
        open(base + '.ly', 'w').write(ly)
        if os.path.exists(base + '.pdf'): os.remove(base + '.pdf')
        p = subprocess.run([lilypond(), '-o', base, base + '.ly'], capture_output=True, text=True)
        if not os.path.exists(base + '.pdf'): raise RuntimeError(f'LilyPond failed on {base}.ly\n{p.stderr[-1500:]}')
        if 'barcheck' in p.stderr: raise RuntimeError(f'Bar lengths do not add up in {base}.ly\n{p.stderr[-800:]}')

    def sheet(self, out, per_line=4):
        """Letter-size PDF of the whole solo."""
        s = self.s
        m, ch = self.music(s.first, s.last)
        bars, txt = m.split(' |\n'), ''
        for i, b in enumerate(bars):
            n = s.first + i
            txt += b
            if i < len(bars) - 1:
                txt += (' | \\break ' if n % per_line == 0 else ' |')
                if s.repeat and n % len(s.form) == 0: txt += ' \\mark \\markup \\box \\bold "%d"' % (n // len(s.form) + 1)
                txt += '\n'
        ly = r'''\version "2.24.0" \language "english"
#(set-global-staff-size 17)
%s
\paper { #(set-paper-size "letter") indent=0 left-margin=13\mm right-margin=13\mm top-margin=10\mm bottom-margin=10\mm ragged-last-bottom=##f }
\header { title="%s" tagline=##f }
\markup \fontsize #-1 { \with-color #(rgb-color 0 .48 .22) "Green" " = good phrase.  " \with-color #(rgb-color .8 .08 .08) "Red" " = off chord tones.  " \with-color #(rgb-color .8 .42 0) "Orange" " = unsteady time.  ( ) = uncertain note." }
mus = { %s \time %d/4 \set Score.currentBarNumber=#%d %s \bar "|." }
\score { << \new ChordNames \with { \names } { \chordmode { %s } } \new Staff { \clef "%s" \omit StringNumber \tempo %s4=%d \override Score.RehearsalMark.self-alignment-X=#LEFT \mus } %s >> \layout { } }
''' % (self.NC, (s.title or 'Improvised Solo').replace('"', "'"), self.key(), s.bpb, s.first, txt, ch, s.clef, '\\markup "Swing" ' if s.swing > .55 else '', round(s.bpm), self.tab())
        base = os.path.splitext(out)[0]
        self._run(base, ly)
        os.remove(base + '.ly')
