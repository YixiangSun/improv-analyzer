# song.json

```json
{
  "title": "Jazz blues in Bb",
  "key": "Bb major",
  "bpm": 170.02,
  "bar1_time": 1.851,
  "swing": 0.67,
  "first_bar": 0,
  "last_bar": 48,
  "chords": ["Bb7", "Eb7", "Bb7", "Bb7", "Eb7", "Eo", "Bb7", "Dm7b5 G7", "Cm7", "F7", "Bb7 G7", "Cm7 F7"],
  "notes": {
    "22": "1 G3 4 0.5; 1.5 A3 4 0.5; 2 Bb3 4 0.5; 2.5 C4 3 0.5",
    "23": "4.5 Gb3 4 0.5 slide"
  },
  "uncertain": [[27, 3.5]],
  "phrases": [
    {"kind": "good", "from": [22, 1], "to": [24, 2.5], "text": "Hits A twice over F7"}
  ]
}
```

| Field | Meaning |
|---|---|
| `title` | Shown at the top left of the score. Latin characters only |
| `key` | `"Bb major"`, `"F# minor"`. Sets the key signature and whether accidentals are written as sharps or flats |
| `bpm`, `bar1_time` | Tempo, and the time in seconds of bar 1 beat 1, the first top of the form |
| `beat_times` | Optional list of measured beat times in seconds, starting at beat 1 of `first_bar`. Use it when there is no steady backing |
| `beats_per_bar` | Default 4 |
| `swing` | Where the offbeat eighth falls inside the beat: 0.67 swung, 0.5 straight |
| `first_bar`, `last_bar` | Use `first_bar: 0` when there are notes before the first top of the form |
| `chords` | One string per bar. Two chords in a bar are separated by a space and share it equally |
| `repeat_form` | Default true: the chord list repeats. Set false when the list covers the whole piece |
| `notes` | Per bar: `beat pitch string length`, separated by semicolons. Add `slide` at the end when the note slides into the next one |
| `tab`, `clef` | `"tab": false` for instruments without frets. Then leave the string out: `beat pitch length`. `clef` defaults to `treble`; use `bass` for low instruments |
| `tuning` | MIDI numbers from string 1 to the lowest string. Default is standard guitar, `[64, 59, 55, 50, 45, 40]`. Bass is `[43, 38, 33, 28]` |
| `uncertain` | `[bar, beat]` of notes printed in brackets |
| `phrases` | `kind` is `good`, `off` or `time`. `to` is the first position after the phrase. Phrases may not overlap |

**Beats.** 1 is the downbeat and 2.5 the "and" of 2. Sixteenths are .25 and .75. Triplets are .33 and .67. One beat uses either sixteenths or triplets, not both. Write swung eighths as .5, not as triplets.

**Lengths** are in beats: 0.5 is an eighth, 1 a quarter, 0.33 a triplet eighth. A note is cut off where the next begins.

**Pitch** is sounding pitch with C4 = middle C. The guitar's open strings are E2 A2 D3 G3 B3 E4. The score uses an octave clef, so no transposing by hand. String 1 is the high E.

**Chord suffixes:** none, `m`, `7`, `maj7`, `m7`, `m7b5`, `dim` or `o`, `dim7`, `6`, `m6`, `9`, `13`, `m9`, `maj9`, `7b9`, `7#9`, `7alt`, `7#5`, `7sus4`, `mmaj7`, `aug`, `5`. `Dø` and `E°` also work.
