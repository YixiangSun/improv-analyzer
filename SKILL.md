---
name: improv-analyzer
description: Turns a video of an improvised solo into an annotated review video. It transcribes the solo, puts a synced staff, guitar TAB and chord symbols under the picture, colours good phrases green, phrases off the chord tones red and unsteady time orange, then replays every good lick at full speed and slowed down. Use it whenever someone uploads a video of themselves or another musician improvising, jamming or soloing (guitar, bass, sax, piano, any single-note line) and asks how it sounds, wants feedback, a transcription, TAB, "扒谱", a chord-tone check, or the good licks pulled out. Works from a video plus the chords, or from the video alone.
---

# Improv Analyzer

Input: a video of a solo, with or without the chord changes. Output: one annotated MP4 in a fixed layout, plus a PDF of the score and a MIDI file.

The layout is locked inside `scripts/render.py`. Everything about a particular solo goes into one file, `song.json`, so two different solos always come out looking the same. If the user wants a different look, change it because they asked, not to improve on it.

All text in the video is English. Talk to the user in their own language.

## Before you start

Run `bash scripts/setup.sh` once per machine. It needs ffmpeg and poppler, and installs the Python packages.

Settle three things from the request, and only ask about what you cannot work out:

| | If given | If missing |
|---|---|---|
| Chords | Use them as written, one entry per bar | Detect them (step 2). Tell the user which chords you assumed, because every red mark depends on them |
| Title | Use it | Form plus key, such as "Jazz blues in Bb" |
| Player | Beginner feedback and a professional's solo need different judgement, see `references/judging.md` | Assume it is the user |

You measure sound, you do not hear it. Say so once when you report, and do not comment on tone, touch or feel.

## Workflow

Work in a folder beside the video. `S` stands for this skill's `scripts` folder.

### 1. Prepare

```bash
python $S/prepare.py input.mov --work work
```

Gives a 1920x1080 SDR video, the audio, and separated stems. Takes about three times the length of the video.

### 2. Beat, form, chords

```bash
python $S/analyze.py grid --work work
python $S/analyze.py form --work work --bpm 169.98 --beat 0.100 [--chords "Bb7 | Eb7 | Bb7 | Bb7 | ..."]
```

`grid` ranks tempos. Take the one with the most onsets on the grid and a flat drift, and check it against the half and double. `form` finds the downbeat and the top of the form. Without `--chords` it also tries common blues forms in all keys and prints chord guesses per bar, so you can recognise other tunes.

Being one beat off is the classic mistake here. When the top rows differ by a beat, trust the row with the hi-hat on 2 and 4, then confirm in the pictures from step 3 that the backing chords change on beat 1.

Now start `song.json` with the tempo, `bar1_time` and chords. `references/song-format.md` has the format, and `examples/song.json` is a complete small file.

### 3. Transcribe

```bash
python $S/analyze.py notes --work work --song song.json
```

Prints candidates bar by bar and draws `work/notes_*.png`: brightness is loudness, cyan lines are detected notes, green circles are what `song.json` already holds. Look at the pictures. The soloist is the bright line, the backing is dim.

Three ways to tell the soloist from the backing:
- Clusters of three or more notes starting together are comping, not the line.
- The player's tuning usually sits 10 to 20 cents away from the backing track, so the two have different offsets.
- Backing tracks loop. If the form comes round again with the same comping, whatever changed is the player.

Write the notes into `song.json`, run the command again, and check that every bright segment has a circle and every circle has a bright segment.

### 4. Check every note against the fingers (fretted instruments)

```bash
python $S/frets.py frame  --work work --at 30
python $S/frets.py fit    --work work --points points.json
python $S/frets.py strips --work work --points points.json --song song.json
```

Read `work/frame.png`, enlarge the neck, and write down where the fret wires meet both edges of the board (the format is at the top of `frets.py`). `fit` draws the straightened neck: do not go on until the ticks sit on the fret wires.

`strips` shows the neck just after each note, with a ring at every place that pitch exists. The ring under a fingertip gives the string and fret. This is what makes the TAB the player's real fingering instead of a guess, and it also catches wrong notes: if no fingertip is near any ring, the pitch is wrong or the note belongs to the backing. Slides show up as a hand that is already moving.

If the neck is out of shot, choose the most playable position and tell the user the TAB is a suggestion. For instruments without frets set `"tab": false` and skip this step.

### 5. Time

```bash
python $S/timing.py song.json --work work
```

Reports how far each note sits from the beat and suggests unsteady stretches. Check each one in `work/timing_*.png` before marking it. A slide, or a rhythm you wrote down wrongly, looks exactly like bad time.

### 6. Judge the phrases

Read `references/judging.md`, then add `phrases` to `song.json` and run:

```bash
python $S/check.py song.json
```

It prints the chord tones per bar and flags captions that are too long or marks that the numbers do not support.

### 7. Render

```bash
python $S/render.py song.json --work work --still 12 31.9 58       # look at a few frames first
python $S/render.py song.json --work work --out "Title_Annotated.mp4" --pdf "Title.pdf" --midi "Title.mid"
```

Look at the stills for clipped notes, captions on the wrong phrase, and a playhead that misses the notes. Rendering takes about twice the length of the video.

## Reporting back

Keep it short: the best phrase, the one or two things most worth fixing, and what you were unsure of. Name bars so the user can find them. Say which chords you assumed if they gave none, and how many notes are in brackets.

When the player corrects a note, change it in `song.json` and render again. They know what they played. If the recording clearly shows another pitch, make the change they asked for and mention what you measured.

Captions and earlier claims depend on the notes. After a correction, reread the caption of that phrase: "Resolves to Eb" is wrong once the last note is no longer Eb.
