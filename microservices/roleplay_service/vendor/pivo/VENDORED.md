# Vendored: PiVo-1.4M inference code

Source: https://huggingface.co/empero-ai/PiVo-1.4M at revision `515d84fc3420da6ae138f1b81017fcbc24d622a8`
(Empero Research, Apache-2.0; FARGAN-derived parts Opus BSD-3-Clause; CMU dictionary under its own licence).

Copied unchanged: `__init__.py`, `engine.py`, `runtime.py`, `text.py`, `phase.py`, `audio.py`.
Left out: `api.py`, `cli.py`, `__main__.py` (HTTP server, CLI and downloader are not needed here).

The model weights (`onnx/*`, `model_manifest.json`) and `cmudict.dict` are not in git. `pivo_voice.py`
downloads them on first use into `data/pivo-1.4m/`, pinned to the revision above and checked against
SHA-256 hashes, and `PiVo` re-checks the weights against the manifest every time it loads.
