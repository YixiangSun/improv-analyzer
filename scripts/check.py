#!/usr/bin/env python3
"""Step 6. Validate song.json and print the chord-tone table used to judge phrases.

    python scripts/check.py song.json
"""
import sys
from common import Song, chord_tones


def main():
    s = Song(sys.argv[1]); bad = []
    print('* = chord tone. share = part of the sounding time spent on chord tones (1 3 5 7).')
    share = lambda ns: (sum(sum(n['name'][:-1] in chord_tones(s.chord(n['t'] + i)) for i in range(n['d'])) for n in ns), sum(n['d'] for n in ns))
    mark = lambda n: s.spell(n['name'][:-1]) + ('*' if n['name'][:-1] in chord_tones(s.chord(n['t'])) else '')
    for b in range(s.first, s.last + 1):
        ns = [n for n in s.notes if n['bar'] == b]
        if ns: c, t = share(ns); print(f"{b:3d} {' '.join(s.bar_chords(b)):12s} {c / t:4.0%}  {' '.join(mark(n) for n in ns)}")
    print('\nPhrases')
    for i, p in enumerate(s.phrases):
        ns = [n for n in s.notes if p['a'] <= n['t'] < p['b']]; a, z = s.bar_beat(p['a']), s.bar_beat(p['b']); where = f"bar {a[0]} beat {a[1]:g} to bar {z[0]} beat {z[1]:g}"
        if not ns: bad.append(f'{where}: no notes inside'); continue
        c, t = share(ns); print(f"  {p['kind']:5s}{where:34s}{c / t:4.0%}  {' '.join(mark(n) for n in ns)}   \"{p['text']}\"")
        if p['kind'] not in ('good', 'off', 'time'): bad.append(f'{where}: kind must be good, off or time')
        if not p['text'].isascii() or ':' in p['text'] or len(p['text']) > 34 or len(p['text'].split()) > 7: bad.append(f'{where}: caption should be a few plain English words, no colon, no special characters')
        if p['kind'] == 'off' and c / t > .34: bad.append(f'{where}: marked off chord tones but {c / t:.0%} of it is chord tones')
        if i and p['a'] < s.phrases[i - 1]['b']: bad.append(f'{where}: overlaps the phrase before it')
    if not s.title: bad.append('no title: the top-left corner of the score will be empty')
    elif not s.title.isascii(): bad.append('title: the bundled font only has Latin characters')
    if not any(p['kind'] == 'good' for p in s.phrases): bad.append('no good phrases: the video will end without the lick replay')
    print('\n' + ('\n'.join('CHECK  ' + b for b in bad) if bad else 'No problems found.'))


if __name__ == '__main__':
    main()
