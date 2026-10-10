# Presenter

A 2D presenter, lip-synced to the narration, shown bottom-right on every script render. It is on by
default (`VIDEO_PRESENTER=false` turns it off). The pipeline is described in `Video_Gen.md`
("Narration and presenter").

## Setup

| Needs | How |
|---|---|
| Rhubarb Lip Sync 1.14 (free, MIT) | Download `Rhubarb-Lip-Sync-1.14.0-Windows.zip` (or `-Linux.zip`) from https://github.com/DanielSWolf/rhubarb-lip-sync/releases and unzip it into `<repo>/tools/`. It is found there automatically; otherwise put `rhubarb` on PATH or set `VIDEO_RHUBARB_PATH`. |
| ffmpeg | Comes with `imageio-ffmpeg` (already installed with moviepy). |
| ElevenLabs (optional) | `TRAINING_ELEVENLABS_API_KEY` (or `VIDEO_ELEVENLABS_API_KEY`) in `.env`. With a key, ElevenLabs is the only voice; without one, the free edge-tts voices narrate. Optional `VIDEO_ELEVENLABS_VOICE_ID`; if empty, a female voice from the account is picked. |

Try it on the sample: `python scripts/render_scripts.py Sample_video.json --out generated/sample-presenter.mp4 --debug`
(`--debug` keeps the audio, cues and engine output in `generated/.work/`).

## Replacing the artwork

`assets/default/` holds the current placeholder (original art drawn by `make_assets.py`). To use
other art, make a folder next to it and point `VIDEO_PRESENTER_DIR` at it:

- **Every layer is a PNG of the same size** (the `canvas` in `presenter.json`, 600x660 here), with
  transparency, and everything already in place. Layers are drawn back to front: `backdrop`
  (optional), `body`, `head`, then one `eyes_*`, one `mouth_*` and, during gestures, one hand.
- **Eyes:** `open`, `half`, `closed` (for blinks).
- **Mouths:** Rhubarb's shapes A–H and X
  ([what each one looks like](https://github.com/DanielSWolf/rhubarb-lip-sync#mouth-shapes)).
  With fewer drawings, list only the ones you have under `mouths` and map the rest in `mouth_map`,
  e.g. `{"E": "C", "G": "B", "H": "C"}`. Any unmapped shape shows `X`.
- **Hands:** `wave` (greeting) and `explain` (explaining, emphasis). Each is a forearm rising from
  the bottom edge; `pivot` is the point it turns about (an elbow below the frame).
- **`head_pivot`:** the point the head tilts and nods about (the chin).

The head, eyes and mouth move together, so draw eyes and mouth on the head's position.
The rendered width is `VIDEO_PRESENTER_WIDTH_PERCENT` of the video (18 % by default); the height
follows the canvas's shape.
