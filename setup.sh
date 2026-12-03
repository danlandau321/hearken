#!/bin/bash
# One-time setup on an Apple Silicon Mac. Expects this folder at ~/listen.
set -e
cd "$(dirname "$0")"
command -v brew >/dev/null || { echo "Install Homebrew first: https://brew.sh"; exit 1; }
brew install uv ffmpeg espeak-ng
export UV_NATIVE_TLS=1            # use the Mac's own certificates
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt
ln -sf "$PWD/listen" /opt/homebrew/bin/hearken
ln -sf "$PWD/listen" /opt/homebrew/bin/listen
./app/build.sh                    # builds /Applications/Hearken.app
echo "Done. Open Hearken from Applications. The first run downloads the voice (about 330 MB)."
