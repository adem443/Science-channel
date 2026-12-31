#!/usr/bin/env bash
# Voice + speech-recognition models (Apache-2.0 / MIT). Safe to re-run.
set -euo pipefail
pip install -q -r "$(dirname "$0")/requirements.txt"
C="${WORLDLAB_CACHE:-$HOME/.cache/worldlab}"; mkdir -p "$C/asr"
for f in kokoro-v1.0.onnx voices-v1.0.bin; do [ -s "$C/$f" ] || curl -fL -o "$C/$f" "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/$f"; done
ls "$C"/asr/*whisper* >/dev/null 2>&1 || curl -fL https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-whisper-base.en.tar.bz2 | tar xj -C "$C/asr"
