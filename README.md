# Vessia

Vessia is a local multilingual voice-avatar assistant. The first prototype is:

```text
microphone -> whisper.cpp -> Ollama /api/chat -> Piper -> Three.js avatar -> speaker
```

It also includes Trello and Miro connectors so the assistant can inspect project
boards and the UI can create Trello cards or Miro sticky notes.

## Current Local Model

The stock assistant on this machine uses local Ollama with:

```env
OLLAMA_API_BASE=http://localhost:11434
OLLAMA_MODEL=qwen3:8b
```

`qwen3:8b` is already installed locally and responds in French, so the scaffold
defaults to that model. You do not need to download `llama3.2` for the first
prototype unless you want to compare model quality.

## Setup

```bash
cp .env.example .env
uv sync --extra dev
```

App-specific settings use the `VESSIA_*` prefix. Rename any older local `.env`
variables to match before running the app.

On macOS, Vessia can also read your open Google Chrome tabs when you ask about
them. The first tab request may trigger a local Automation permission prompt for
Terminal or Python.

To let Vessia summarize the visible contents of a Chrome tab, including visible
WhatsApp messages on screen, enable Chrome's menu item View > Developer > Allow
JavaScript from Apple Events.

Install frontend dependencies:

```bash
cd frontend
npm install
```

### Local voice tools (macOS)

#### 1) Whisper.cpp

```bash
brew install whisper-cpp
mkdir -p ~/models/whisper
curl -L -o ~/models/whisper/ggml-base.bin \
  https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-base.bin
```

Homebrew has a `whisper-cpp` formula, and it requires GGML model files separately.
The `ggml-base.bin` model is multilingual and works for French, Russian, English,
and the other selectable languages. Do not use an `.en` Whisper model if you want
non-English transcription.

#### 2) Piper

```bash
brew install piper
mkdir -p ~/models/piper/fr_FR-siwis-medium
curl -L -o ~/models/piper/fr_FR-siwis-medium/fr_FR-siwis-medium.onnx \
  https://huggingface.co/rhasspy/piper-voices/resolve/main/fr/fr_FR/siwis/medium/fr_FR-siwis-medium.onnx
curl -L -o ~/models/piper/fr_FR-siwis-medium/fr_FR-siwis-medium.onnx.json \
  https://huggingface.co/rhasspy/piper-voices/resolve/main/fr/fr_FR/siwis/medium/fr_FR-siwis-medium.onnx.json
```

The French `fr_FR-siwis-medium` voice has the matching `.onnx.json` config.

For English, grab a second voice (e.g. British male):

```bash
mkdir -p ~/models/piper/en_GB-alan-medium
curl -L -o ~/models/piper/en_GB-alan-medium/en_GB-alan-medium.onnx \
  https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_GB/alan/medium/en_GB-alan-medium.onnx
curl -L -o ~/models/piper/en_GB-alan-medium/en_GB-alan-medium.onnx.json \
  https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_GB/alan/medium/en_GB-alan-medium.onnx.json
```

Browse [`rhasspy/piper-voices`](https://huggingface.co/rhasspy/piper-voices) for other voices (e.g. `en_US-amy-medium`, `en_US-lessac-medium`, `en_GB-jenny_dioco-medium`). Each voice ships as an `.onnx` plus a matching `.onnx.json`.

For Russian, grab a Russian voice:

```bash
mkdir -p ~/models/piper/ru_RU-irina-medium
curl -L -o ~/models/piper/ru_RU-irina-medium/ru_RU-irina-medium.onnx \
  https://huggingface.co/rhasspy/piper-voices/resolve/main/ru/ru_RU/irina/medium/ru_RU-irina-medium.onnx
curl -L -o ~/models/piper/ru_RU-irina-medium/ru_RU-irina-medium.onnx.json \
  https://huggingface.co/rhasspy/piper-voices/resolve/main/ru/ru_RU/irina/medium/ru_RU-irina-medium.onnx.json
```

If you want the English voice chooser in the UI, configure three English voices:

```env
PIPER_VOICE_PATH_EN=/Users/YOUR_MAC_USERNAME/models/piper/en_GB-alan-medium/en_GB-alan-medium.onnx
PIPER_VOICE_PATH_EN_JENNY=/Users/YOUR_MAC_USERNAME/models/piper/en_GB-jenny_dioco-medium/en_GB-jenny_dioco-medium.onnx
PIPER_VOICE_PATH_EN_AMY=/Users/YOUR_MAC_USERNAME/models/piper/en_US-amy-medium/en_US-amy-medium.onnx
```

When English is selected, the UI exposes `Alan`, `Jenny`, and `Amy` so you can compare the current male voice against two female options.

Then add these lines to `.env` (replace `YOUR_MAC_USERNAME` with your username, or run the snippet below to append them with `$HOME` resolved):

```env
WHISPER_MODEL_PATH=/Users/YOUR_MAC_USERNAME/models/whisper/ggml-base.bin
PIPER_VOICE_PATH=/Users/YOUR_MAC_USERNAME/models/piper/fr_FR-siwis-medium/fr_FR-siwis-medium.onnx
PIPER_VOICE_PATH_FR=/Users/YOUR_MAC_USERNAME/models/piper/fr_FR-siwis-medium/fr_FR-siwis-medium.onnx
PIPER_VOICE_PATH_EN=/Users/YOUR_MAC_USERNAME/models/piper/en_GB-alan-medium/en_GB-alan-medium.onnx
PIPER_VOICE_PATH_RU=/Users/YOUR_MAC_USERNAME/models/piper/ru_RU-irina-medium/ru_RU-irina-medium.onnx
```

`PIPER_VOICE_PATH` is the fallback. `PIPER_VOICE_PATH_<LANG>` (e.g. `PIPER_VOICE_PATH_EN`, `PIPER_VOICE_PATH_FR`) overrides it when the request matches that language code, so the right phonemes are used.

```bash
cat >> .env <<EOF
WHISPER_MODEL_PATH=$HOME/models/whisper/ggml-base.bin
PIPER_VOICE_PATH=$HOME/models/piper/fr_FR-siwis-medium/fr_FR-siwis-medium.onnx
PIPER_VOICE_PATH_FR=$HOME/models/piper/fr_FR-siwis-medium/fr_FR-siwis-medium.onnx
PIPER_VOICE_PATH_EN=$HOME/models/piper/en_GB-alan-medium/en_GB-alan-medium.onnx
PIPER_VOICE_PATH_RU=$HOME/models/piper/ru_RU-irina-medium/ru_RU-irina-medium.onnx
EOF
```

Verify:

```bash
ls -lh "$HOME/models/whisper/ggml-base.bin"
ls -lh "$HOME/models/piper/fr_FR-siwis-medium/fr_FR-siwis-medium.onnx"
ls -lh "$HOME/models/piper/fr_FR-siwis-medium/fr_FR-siwis-medium.onnx.json"
ls -lh "$HOME/models/piper/ru_RU-irina-medium/ru_RU-irina-medium.onnx"
ls -lh "$HOME/models/piper/ru_RU-irina-medium/ru_RU-irina-medium.onnx.json"
which whisper-cli || which whisper-cpp
which piper
```

Then restart your app/server. `POST /api/voice` should stop returning `424 ToolUnavailable` once those paths resolve.

`ffmpeg` is used to convert browser audio before transcription.

## Trello And Miro

Add credentials to `.env`:

```env
TRELLO_API_KEY=
TRELLO_API_TOKEN=
TRELLO_BOARD_ID=
TRELLO_DEFAULT_LIST=Inbox

MIRO_ACCESS_TOKEN=
MIRO_BOARD_ID=
```

The app reads board state before writes. Trello list and label IDs are resolved
from the live board instead of being hard-coded.

## Run

Start the backend:

```bash
make api
```

Start the frontend in another terminal:

```bash
make frontend
```

Open:

```text
http://127.0.0.1:5173
```

## macOS Launcher

To open Vessia like a normal app, install the launcher apps:

```bash
make macos-app
```

This creates native macOS `Vessia.app` and `Quit Vessia.app` launchers in
`~/Applications`. Opening `Vessia` starts Ollama when available, starts the
FastAPI backend and Vite frontend in the background, then opens
`http://127.0.0.1:5173`. The launcher stays alive as a small background
controller while the local services are running. Opening `Quit Vessia` stops the
services and the controller.

Launcher logs are written to `data/logs/`.

## Checks

```bash
make doctor
make test
```

`make doctor` does not print secrets. It reports whether Ollama, ffmpeg,
whisper.cpp, Piper, Trello, and Miro are reachable or configured.

## API

- `GET /api/health`
- `POST /api/chat`
- `POST /api/voice`
- `GET /api/audio/{filename}`
- `GET /api/trello/board`
- `GET /api/trello/cards`
- `POST /api/trello/cards`
- `GET /api/miro/board`
- `GET /api/miro/items`
- `POST /api/miro/sticky-notes`

## Project Structure

```text
main.py
src/vessia_app/
  adapters/
    miro.py
    ollama.py
    stt.py
    trello.py
    tts.py
  core/
    assistant.py
    voice_pipeline.py
  api.py
  config.py
frontend/
scripts/
tests/
```
