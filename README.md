# improv-analyzer

A Claude skill that turns a video of an improvised solo into an annotated review video.

Give it a video of yourself or another musician soloing. You get the same video back with a synced staff, guitar TAB and chord symbols underneath, and each phrase marked by colour:

- **Green**: good phrase
- **Red**: off the chord tones
- **Orange**: unsteady time

At the end, every good lick is replayed twice, once at full speed and once at 60%, so you can learn it. You also get the score as a PDF and a MIDI file.

![A few bars of an annotated video: a red phrase, then a green one](assets/demo.gif)

## Two ways to use it

**Review your own playing.** See which phrases work, where you miss the changes, and where your time slips.

**Study the masters.** Give it a clip of a player you admire, such as Joe Pass, Wes Montgomery or Charlie Parker. It transcribes the solo, shows how each phrase fits the chords, and collects the best licks at full speed and slowed down, with TAB, so you can learn them. For a master, notes outside the chord are treated as a choice to explain, not a mistake to fix.

Recordings and solos by other musicians are usually under copyright. Keep those videos for your own practice unless you have permission to share them.

## Install

**Claude Code**

```bash
git clone https://github.com/YixiangSun/improv-analyzer ~/.claude/skills/improv-analyzer
bash ~/.claude/skills/improv-analyzer/scripts/setup.sh
```

**Claude app**: download this repository as a ZIP and upload it as a skill.

You need Python 3.10 or newer, ffmpeg and poppler. On Apple silicon and other ARM machines, install LilyPond too (`brew install lilypond`). The setup script tells you what is missing.

## Use

Upload a video, with or without the chords:

> Analyze my solo. The chords are Bb7 | Eb7 | Bb7 | Bb7 | Eb7 | Eo | Bb7 | Dm7b5 G7 | Cm7 | F7 | Bb7 G7 | Cm7 F7

> Which licks are good in this video?

> Here's a Wes Montgomery solo. Pull out his best licks and show me how they fit the changes.

If you leave the chords out, the skill works them out from the backing and tells you what it assumed.

You know what you played. If a note or a fret is wrong, say so ("bar 23 beat 3 should be the 6th fret") and it renders the video again.

## How it works

1. Separates the guitar from the backing and finds the tempo, the downbeat and the form.
2. Transcribes the line from the audio.
3. Straightens the picture of the fretboard and checks each note against the player's fingertips, so the TAB shows the real fingering.
4. Measures each note against the beat.
5. Compares each phrase with the chords, then renders the video.

Everything about one solo is stored in a single file, `song.json` ([format](references/song-format.md)). The layout is fixed in `scripts/render.py`, so every video looks the same.

## Limits

- Single-note lines only. Chord solos are not transcribed.
- It works best with a clear backing track, and with the whole neck in the picture.
- It measures pitch and time. It cannot judge tone, touch or feel.
- Very fast or quiet notes can be wrong. Notes it is unsure of are in brackets.

## Try the renderer without a video

```bash
mkdir -p work
ffmpeg -f lavfi -i color=gray:s=1920x1080:r=24:d=15 -c:v libx264 -pix_fmt yuv420p work/video.mp4
ffmpeg -f lavfi -i anullsrc=r=48000:cl=stereo -t 15 work/full.wav
python3 scripts/render.py examples/song.json --work work --out example.mp4
```

## Credits

Uses [Demucs](https://github.com/adefossez/demucs), [basic-pitch](https://github.com/spotify/basic-pitch), [librosa](https://librosa.org), [OpenCV](https://opencv.org) and [LilyPond](https://lilypond.org).

## License

[MIT](LICENSE). The bundled font is a Latin subset of Noto Sans CJK and stays under the [SIL Open Font License](assets/fonts/OFL.txt).
