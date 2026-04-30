# Agent Notes

Vessia is a local multilingual voice-avatar assistant. Keep the app local-first:
speech-to-text through whisper.cpp, reasoning through local Ollama, text-to-speech
through Piper, and avatar animation in the browser.

This repo uses local `.env` credentials for external project-management boards.
Never print API keys, tokens, secrets, or full `.env` values in terminal output or
assistant messages.

## Local Model

Default to the local Ollama HTTP API:

```env
OLLAMA_API_BASE=http://localhost:11434
OLLAMA_MODEL=qwen3:8b
```

Use `/api/chat` directly. Keep `stream=false` for the first prototype and include
`think=false` for Qwen-style reasoning models.

## Trello Board Access

The user may refer to this as "Trolley"; the actual service is Trello.

Required `.env` variables:

```env
TRELLO_API_KEY=
TRELLO_API_TOKEN=
TRELLO_BOARD_ID=
TRELLO_DEFAULT_LIST=Inbox
```

Use the Trello REST API with `key` and `token` query parameters. Do not hard-code
board, list, or label IDs in scripts; read the board state first.

Read-only connection check:

```bash
.venv/bin/python - <<'PY'
import os
import httpx
from dotenv import load_dotenv

load_dotenv(".env")

key = os.getenv("TRELLO_API_KEY", "").strip()
token = os.getenv("TRELLO_API_TOKEN", "").strip()
board_id = os.getenv("TRELLO_BOARD_ID", "").strip()

with httpx.Client(timeout=20.0, follow_redirects=True) as client:
    r = client.get(
        f"https://api.trello.com/1/boards/{board_id}",
        params={
            "key": key,
            "token": token,
            "fields": "name,url,closed",
            "lists": "open",
            "list_fields": "name",
            "labels": "all",
            "label_fields": "name,color",
        },
    )
    print("status:", r.status_code)
    if r.status_code == 200:
        data = r.json()
        print("board:", data.get("name"))
        print("url:", data.get("url"))
        print("lists:", [x.get("name") for x in data.get("lists", [])])
        print("labels:", [x.get("name") or f"unnamed:{x.get('color')}" for x in data.get("labels", [])])
    else:
        print("error:", r.text[:300])
PY
```

Recommended Trello usage:

- Trello is the work queue for smallest shippable tasks.
- Default card creation goes to `TRELLO_DEFAULT_LIST` (`Inbox`).
- Tag tasks as `Creative Coding` when they are playful/exploratory and not directly
  linked to the core voice-avatar app or its connectors.
- Before creating cards, fetch current lists and labels; create missing structure
  only with explicit user intent.

Card lifecycle:

- New tickets land in `Inbox`.
- When you start work on a card, move it to `Doing` (or leave in `Inbox` for very
  short tasks).
- **After a card is implemented, move it to `Review / Ship`** and apply the
  appropriate label (`Bug`, `Main Feature`, `Tiny AI Tool`, etc.) if it doesn't
  already have one. Do this immediately when the implementation lands and tests/build
  pass — do not wait for the user to verify.
- The user moves cards from `Review / Ship` to `Shipped` after they've manually
  verified the change. Agents should not move cards into `Shipped` themselves.
- If a card is rejected during review, the user moves it back to `Inbox` or `Doing`
  with a comment.

Use the Trello REST API to move a card:

```bash
curl -sf -X PUT "https://api.trello.com/1/cards/$CARD_ID" \
  --data-urlencode "idList=$REVIEW_LIST_ID" \
  --data-urlencode "idLabels=$LABEL_ID" \
  --data-urlencode "key=$TRELLO_API_KEY" \
  --data-urlencode "token=$TRELLO_API_TOKEN"
```

## Project Work Style

The preferred project rhythm is gentle project work: small scoped improvements,
creative coding, and tiny AI tool tasks. Avoid vague milestones such as "Build a
multimodal AI assistant." Prefer concrete, shippable slices such as:

- Add a continuous-conversation mode (auto-VAD on Speak, exit on Stop).
- Drive the avatar mouth from Piper visemes instead of audio amplitude alone.
- Add an English-translation toggle to the conversation panel.
- Cache assistant replies and audio for replay.
- Turn one repeated manual workflow into a small script.

## Trello Task Types

Use these labels when they exist. Label colors should follow the shared legend in
this file where Trello supports the color. If labels are missing and the user asks
for board setup, create or suggest creating them.

| Label | Color | Meaning |
|---|---|---|
| `Main Feature` | Blue | Directly improves the core voice-avatar app: voice pipeline, avatar animation, multilingual chat, or Trello/Miro connectors. |
| `Tiny AI Tool` | Violet/Purple | A small standalone AI-assisted workflow or utility that can be shipped independently. |
| `Creative Coding` | Pink | Playful or exploratory coding that is not required for core app utility. Use this for avatar moods, ambient visuals, terminal toys, animations, playful dashboards, and experiments. |
| `Release` | Green | Milestone, release note, release checklist, or shipping coordination task. |
| `Bug` | Red | Broken behavior, regression, failing command, or incorrect output. |
| `Docs` | Yellow | Documentation, setup notes, onboarding, AGENTS.md updates, or README improvements. |
| `Research` | Yellow | Investigation needed before implementation, such as voice/model feasibility or design options. |

Task sizing rules:

- Prefer the smallest useful card that can be completed in one focused session.
- Split broad ideas into one milestone card plus several tiny implementation cards.
- A task should have an observable done state: command works, file exists, endpoint
  returns expected output, card created, board updated, or behavior verified.
- Put fuzzy ideas in `Inbox` or `Ideas / Later`; only promote them when the next
  concrete action is clear.

Recommended Trello lists:

```text
Inbox
Next Tiny Tasks
Doing
Review / Ship
Shipped
Ideas / Later
```

Milestone card style:

```text
Milestone: Continuous voice conversation mode
Milestone: Viseme-driven avatar lip-sync
Milestone: Multilingual chat with English translation toggle
```

Tiny task card style:

```text
Add /api/translate endpoint backed by Ollama
Render English translation under each chat bubble
Wire silence-detection (3s) to stop the current utterance
Add Creative Coding card for an idle avatar breathing animation
```

Creative Coding examples:

- Avatar mood swings driven by sentiment of the last reply.
- Ambient visualization of microphone input (waveform or particles).
- Terminal toy that prints French weather-style mood reports.
- Cute idle animations between turns.
- One-screen avatar showing language flag while speaking.
- Playful loading states for Whisper / Piper calls.

Tiny AI Tool examples:

- One-shot French→English transcript exporter.
- "Summarize my last 10 turns" command.
- Pronunciation tips bot triggered by a slash command.
- Quick voice memo → Trello card pipeline.
- Bull/bear extractor for a finance article (cross-pollination with stock work).
- Personal phrasebook generator from recent conversations.

## Miro Board Access

Required `.env` variables:

```env
MIRO_ACCESS_TOKEN=
MIRO_BOARD_ID=
```

Use the Miro REST API with a bearer token:

```http
Authorization: Bearer $MIRO_ACCESS_TOKEN
```

For the current direct-token setup, `MIRO_CLIENT_ID`, `MIRO_CLIENT_SECRET`,
`MIRO_REDIRECT_URI`, and `MIRO_REFRESH_TOKEN` are not required. They are only needed
if the repo later implements its own OAuth authorization or token refresh flow.

Read-only connection check:

```bash
.venv/bin/python - <<'PY'
import os
import httpx
from dotenv import load_dotenv

load_dotenv(".env")

token = os.getenv("MIRO_ACCESS_TOKEN", "").strip()
board_id = os.getenv("MIRO_BOARD_ID", "").strip()
headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}

with httpx.Client(timeout=20.0, follow_redirects=True) as client:
    board = client.get(f"https://api.miro.com/v2/boards/{board_id}", headers=headers)
    print("board status:", board.status_code)
    if board.status_code == 200:
        data = board.json()
        print("board:", data.get("name"))
        print("viewLink:", data.get("viewLink"))
    else:
        print("board error:", board.text[:300])

    items = client.get(
        f"https://api.miro.com/v2/boards/{board_id}/items",
        headers=headers,
        params={"limit": 10},
    )
    print("items status:", items.status_code)
    if items.status_code == 200:
        data = items.json()
        print("items returned:", len(data.get("data", [])))
        print("item types:", [x.get("type") for x in data.get("data", [])])
    else:
        print("items error:", items.text[:300])
PY
```

Recommended Miro usage:

- Miro is the visual map of the project, not the canonical task queue.
- Trello should hold actionable tasks; Miro should hold workflows, architecture,
  roadmap frames, decision spaces, and creative exploration areas.
- Always read existing items before adding new ones to avoid duplicate frames.
- Handle `429` responses with a short backoff.

Shared Trello/Miro legend:

| Color | Meaning |
|---|---|
| Green | Shipped, stable, release, or working implementation. |
| Yellow | Next action, decision, open question, or near-term focus. |
| Blue | Core app feature or main app workflow. |
| Violet | Tiny AI tool or AI-assisted workflow. |
| Pink | Creative coding or playful exploration. |
| Red | Risk, blocker, broken behavior, or attention needed. |

Recommended Miro frame pattern:

- `Current App Map`: high-level system view (mic → STT → LLM → TTS → avatar).
- `Current App Map - Detailed`: detailed map from entry points through adapters,
  pipelines, connectors, and outputs.
- `Daily Workflow`: routine operating flow.
- `Release Roadmap`: small milestone ideas.
- `Tiny AI Tools`: standalone AI utility ideas.
- `Creative Coding`: playful/non-core experiments.
- `Open Questions / Decisions`: unresolved project decisions.
- `Legend`: color meaning and board conventions.

Common write endpoints:

- `POST /v2/boards/{board_id}/frames`
- `POST /v2/boards/{board_id}/shapes`
- `POST /v2/boards/{board_id}/sticky_notes`
- `POST /v2/boards/{board_id}/texts`

When creating many Miro items, prefer sequential requests and handle `429` responses
with a short backoff.
