#!/usr/bin/env python3
"""Step 1. Normalise the video and split the sound.

    python scripts/prepare.py input.mov --work work [--no-stems]

Writes WORK/video.mp4 (1920x1080, SDR, constant 24/25/30 fps), WORK/full.wav (48 kHz stereo), WORK/mono.wav (22.05 kHz)
and WORK/stems/{guitar,bass,drums,piano,other,vocals}.wav.
"""
import argparse, glob, json, os, shutil, subprocess, sys


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('video'); ap.add_argument('--work', default='work'); ap.add_argument('--no-stems', action='store_true')
    a = ap.parse_args(); os.makedirs(a.work, exist_ok=True)
    v = json.loads(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'stream=codec_type,width,height,avg_frame_rate,color_transfer:stream_side_data=rotation:format=duration',
                                   '-of', 'json', a.video], capture_output=True, text=True, check=True).stdout)
    streams = {s.get('codec_type'): s for s in reversed(v['streams'])}
    if 'video' not in streams or 'audio' not in streams: sys.exit('The file needs both a picture and a sound track.')
    s = streams['video']; n, d = map(int, s['avg_frame_rate'].split('/')); rate = n / d
    fps = 24 if rate < 24.6 else 25 if rate < 25.6 else 30
    hdr = s.get('color_transfer') in ('arib-std-b67', 'smpte2084')
    fit = 'scale=1920:1080:force_original_aspect_ratio=decrease:flags=bicubic'
    vf = fit + (',zscale=t=linear:npl=280,format=gbrpf32le,zscale=p=bt709,tonemap=reinhard:desat=0:param=0.5,zscale=t=bt709:m=bt709:r=tv:p=bt709' if hdr else '')
    vf += ',pad=1920:1080:(ow-iw)/2:(oh-ih)/2:black,setsar=1,format=yuv420p'
    out = lambda f: os.path.join(a.work, f)
    ff = lambda *x: subprocess.run(['ffmpeg', '-v', 'error', '-y', *x], check=True)
    ff('-i', a.video, '-an', '-vf', vf, '-r', str(fps), '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '14', out('video.mp4'))
    ff('-i', a.video, '-vn', '-ar', '48000', '-ac', '2', out('full.wav'))
    ff('-i', a.video, '-vn', '-ar', '22050', '-ac', '1', out('mono.wav'))
    print(f"{float(v['format']['duration']):.1f} s, source {s['width']}x{s['height']} at {rate:.2f} fps{', HDR converted to SDR' if hdr else ''}, output {fps} fps")
    if not a.no_stems:
        subprocess.run([sys.executable, '-m', 'demucs', '-n', 'htdemucs_6s', '-o', out('demucs'), out('mono.wav')], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        shutil.rmtree(out('stems'), ignore_errors=True); shutil.move(glob.glob(out('demucs/htdemucs_6s/*'))[0], out('stems'))
        print('stems:', ' '.join(sorted(os.path.basename(f) for f in glob.glob(out('stems/*.wav')))))


if __name__ == '__main__':
    main()
