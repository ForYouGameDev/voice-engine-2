# Local Voice Studio AI

Offline Hindi/English TTS + voice cloning desktop app (Windows). **Status: Phase 1 (foundation).**

Implemented: config, hardware detection, RAM profiles, power modes, resource manager, UI shell with live dashboard, tests, GitHub Actions build.
Not yet implemented (shown as such in the UI): TTS engines, cloning, emotion, chunking, library, batch, history, model manager.

## Run
    py -3.11 -m venv .venv && .venv\Scripts\activate
    pip install -r requirements/base.txt
    python app.py

## Test
    pip install -r requirements/dev.txt && python -m pytest

## Build (GitHub)
Push to GitHub; Actions runs tests and uploads a portable Windows build as an artifact.

## Privacy
No telemetry, no network requests in Phase 1.

## Phase 2 status
Working & unit-tested (logic): Hindi/English/Hinglish normalizer, chunker, pronunciation dictionary,
voice-direction tags (mapped to speed/volume/pause only, never spoken), stitching, safe normalization,
WAV export, generation pipeline with cancel/retry, engine registry (honest states).
Written but NOT yet run on a real Windows desktop (needs your check): Studio page, worker thread, audio player, Piper adapter.

### Piper setup (manual for now; Model Manager with confirmed downloads comes later)
1. Download a Piper release for Windows and put it in `<data>/models/piper/` (so `piper.exe` is there).
2. Put a voice (`xxx.onnx` + `xxx.onnx.json`) in `<data>/models/piper/voices/`. Check the Piper voices list for Hindi voices; I could not verify availability offline.
3. `<data>` = `%LOCALAPPDATA%\LocalVoiceStudio` (or the app folder in portable mode).
Known limitation: Piper CLI reloads the voice per chunk (small overhead).
Test mode without any model: set `LVS_TEST_MODE=1` (adds a tone engine, no speech).

## Emotions (Phase 4, early)
- 15 presets + intensity 0-100 (interpolated from neutral) + 10 storytelling presets (Off by default, no automatic changes).
- **Chatterbox Multilingual** (MIT licence, lists Hindi): real expressiveness control (exaggeration / cfg / temperature). No speed control (we do not fake it with pitch shifting).
  Setup: `pip install chatterbox-tts` in the app environment (large: needs PyTorch) and place the model files in `<data>/models/chatterbox/`. App forces offline mode; nothing downloads silently.
- **Piper**: no emotion model. Emotion is approximated using speed/volume/pauses only; the UI and warnings say so.
- Not offered: Sarcastic (no engine supports it reliably), true whisper phonation (Whisper = quiet delivery).
- Preset values are hand-picked starting points, not yet tuned by listening tests. Chatterbox code has NOT been run in the dev sandbox.
- Tags `[Whisper softly]`, `[Excited]`, `[Pause]`, ... are never spoken.

## Hinglish (Roman Hindi)
Choose Language = hinglish (Text handling switches to "Hinglish -> Hindi voice") or pick it manually.
Roman words are converted to Devanagari (dictionary of ~400 common Hinglish words/English loanwords + rule-based fallback), then read by the Hindi voice.
Limits: unknown names and English words can be mispronounced -> add them to the pronunciation dictionary (`pronunciation.json`, e.g. "Rahul": "राहुल"). ALL-CAPS short words (AI, USA) are spelled out.

## Quick Hindi voice setup (Piper)
    pip install piper-tts
    # voices go here:  %LOCALAPPDATA%\LocalVoiceStudio\models\piper\voices\
Hindi voices in the Piper voice collection: hi_IN pratham / priyamvada / rohan (medium, ~60 MB each).
Licence note: pratham's weights are MIT but its dataset licence is reported as CC BY-NC-SA 4.0 -> treat output as non-commercial unless you verify otherwise.

## Windows .exe via GitHub Actions
Every push to `main` builds: `LocalVoiceStudio-Setup.exe` (installer) and `LocalVoiceStudio-Portable.zip`
(Actions -> run -> Artifacts). Pushing a tag `v0.1.0` also attaches both to a GitHub Release.
CI smoke-tests the built exe headlessly (`LocalVoiceStudio.exe --selftest out.txt`).
The exe is unsigned: Windows SmartScreen may warn ("More info" -> "Run anyway"); some antivirus tools flag PyInstaller apps.
Models are NOT bundled: add Piper + a voice separately (see above).

## Model Manager (in the app)
Sidebar -> Model Manager: install the **Piper engine** and **Hindi voices** (pratham / priyamvada / rohan) with one click.
Nothing downloads without your confirmation (source URL, size, licence and target folder are shown first).
Only https downloads from github.com / huggingface.co; resumable, cancellable, retry = press Install again. Folder can be changed.
Integrity: size match + readable config only (no published hashes are checked). Chatterbox is not offered here (multi-GB): manual setup above.
