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

## English words inside Hindi (mixed voices)
A Hindi voice cannot pronounce English well. Text handling -> **Mixed: Hindi voice + English voice**:
Devanagari and known Roman-Hindi words go to the Hindi voice, other Latin words go to an English Piper voice
(install "English voice: ljspeech" in Model Manager, then pick it in Studio). Voices are matched in loudness and sample rate.
Without an English voice the app falls back to converting English words to Devanagari (less accurate, warning shown).
Unknown names/Hindi words in Roman letters are treated as English: add them with "Add pronunciation…".
Switching voices mid-sentence can sound slightly uneven; this is a limit of using two separate voices.

## Storytelling (Mahabharat etc.)
Pick a Storytelling preset (e.g. "Mahabharat Storytelling"): the text is read sentence by sentence and each sentence is delivered by its role:
narration, dialogue (in quotes), question, exclamation (!), suspense (... / —): small changes in intensity, speed and pause length.
"Natural variation" adds +/-3% speed between sentences so the rhythm is not metronomic (untick to turn it off).
Piper gets extra pitch/rhythm variability (noise_scale / noise_w); Chatterbox gets real exaggeration/cfg control.
Piper still has NO emotion model: for truly emotional delivery use Chatterbox (heavy on CPU; check RAM first).
Sample script: `samples/mahabharat_abhimanyu.txt`. Write short sentences, end each with । and use "..." for suspense.

## Indic Parler-TTS (emotion by text description)
Engine from AI4Bharat + Hugging Face (Apache-2.0 per model card). Hindi speakers: Divya, Rohit (recommended), Aman, Rani.
Emotion is requested via a description built from the emotion preset, intensity and speed
(e.g. "Divya speaks in a sad tone with highly expressive delivery at a slow pace ... very clear audio").
Model card: emotion prompts are officially tested for 10 other Indian languages; Hindi emotion is "not extensively tested" -> judge by ear.
Setup (separate environment, needs Python 3.11 + Git, asks before downloading several GB):
    powershell -ExecutionPolicy Bypass -File installer\setup_parler.ps1
Runs as an isolated worker process (model stays loaded between sentences). Slow on CPU; budget ~4-5 GB RAM (estimate).
If the model download is refused (gated), accept its conditions on Hugging Face and log in (script prints how).
The real model has NOT been run by the developer (only the worker protocol was tested with a fake worker).

## Indic Parler-TTS (one-click setup)
Model Manager -> select "Indic Parler-TTS" -> **Install selected**. The app asks first, then creates a separate Python
environment in `<models>/parler/`, installs PyTorch (CPU) + parler-tts, and downloads the model (several GB). Shows progress,
a live log and Cancel. Needs Python 3.11 (`py` launcher); Git is optional. If the model is gated, the app asks for a
Hugging Face read token (used for that run only, never saved). Manual fallback: `installer\setup_parler.ps1`.
Status: step runner unit-tested with fake commands; the real pip/Hugging Face run has not been tested yet.

## Low-RAM mode (Indic Parler-TTS) and the Performance system
Dashboard -> "Low-RAM mode (Parler)": **auto** (default), on, off. Parler is estimated at ~4500 MB in normal mode, which does not fit the
8 GB profile budget (40% of RAM), so auto switches to bf16 weights (~2800 MB estimate) only when normal mode does not fit.
Threads come from your power mode; real free RAM still clamps the budget. Both estimates are NOT measured; effect on speed/voice quality is untested.

## Mithi v1 Flash (light Hindi engine)
Model Manager -> "Mithi v1 Flash" -> Install selected (asks first). Small (~99M params, ~197 MB model), CPU-friendly, Apache-2.0,
voices Satvik (male) / Charvi (female). Runs in its own venv `<models>/mithi/`. Emotion is flat (model card): the app only approximates it
(volume/pauses); no speed or seed control. Needs Python 3.11. Status: adapter/setup unit-tested with fake workers; the real install and
the model's output were NOT run in the dev sandbox. Its requirements.txt is installed after CPU PyTorch; the setup log shows any conflict.
