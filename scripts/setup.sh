#!/usr/bin/env bash
# Installs what the scripts need. Safe to run again.
set -e
for c in ffmpeg ffprobe pdftoppm; do
  command -v $c >/dev/null || { echo "Missing $c. Install ffmpeg and poppler first (macOS: brew install ffmpeg poppler, Debian/Ubuntu: apt install ffmpeg poppler-utils)."; exit 1; }
done
ffmpeg -hide_banner -filters 2>/dev/null | grep -q ' zscale ' || echo "Note: this ffmpeg has no zscale filter, so HDR videos (most iPhone clips) cannot be converted. SDR videos are fine."
cd "$(dirname "$0")/.."
case "$(python3 -c 'import platform; print(platform.machine())')" in
  x86_64|AMD64) ;;
  *) command -v lilypond >/dev/null || { echo "Missing lilypond. There is no pip package for this processor (macOS: brew install lilypond, Debian/Ubuntu: apt install lilypond)."; exit 1; } ;;
esac
PIP="python3 -m pip install -q"
if python3 -m pip install --help | grep -q break-system-packages && [ -z "$VIRTUAL_ENV" ]; then PIP="$PIP --break-system-packages"; fi
$PIP -r requirements.txt
$PIP --no-deps basic-pitch==0.4.0        # its declared TensorFlow pin is not needed: the ONNX model is used
python3 - <<'PY'
import cv2, demucs, librosa, onnxruntime, pretty_midi, soundfile, PIL, basic_pitch
print("Ready.")
PY
