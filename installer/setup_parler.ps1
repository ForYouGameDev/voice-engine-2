# Local Voice Studio: Indic Parler-TTS setup (separate Python environment, offline afterwards).
# Run:  powershell -ExecutionPolicy Bypass -File setup_parler.ps1
param([string]$Models = "$env:LOCALAPPDATA\LocalVoiceStudio\models")
$ErrorActionPreference = "Stop"
$root = Join-Path $Models "parler"; $venv = Join-Path $root "venv"; $py = Join-Path $venv "Scripts\python.exe"

Write-Host "Indic Parler-TTS (Apache-2.0) will be installed into: $root"
Write-Host "Downloads: PyTorch CPU (~200 MB), parler-tts from GitHub, the model (several GB) and a small tokenizer."
Write-Host "Requires: Python 3.11 ('py -3.11') and Git. Nothing is sent anywhere except these downloads."
if ((Read-Host "Continue? (y/N)") -ne "y") { Write-Host "Cancelled."; exit 0 }

if (-not (Get-Command git -ErrorAction SilentlyContinue)) { throw "Git is required: install from git-scm.com and retry." }
New-Item -ItemType Directory -Force $root | Out-Null
if (-not (Test-Path $py)) { py -3.11 -m venv $venv; if ($LASTEXITCODE -ne 0) { throw "Python 3.11 (py -3.11) not found." } }

& $py -m pip install --upgrade pip
& $py -m pip install torch --index-url https://download.pytorch.org/whl/cpu
& $py -m pip install soundfile numpy huggingface_hub
& $py -m pip install "git+https://github.com/huggingface/parler-tts.git"
if ($LASTEXITCODE -ne 0) { throw "Installing parler-tts failed (see messages above)." }

$code = "from huggingface_hub import snapshot_download as d; d('ai4bharat/indic-parler-tts', local_dir=r'$root\model'); d('google/flan-t5-large', local_dir=r'$root\desc-tokenizer', allow_patterns=['*.json','spiece.model','*.model'])"
& $py -c $code
if ($LASTEXITCODE -ne 0) {
  Write-Host ""
  Write-Host "Model download failed. If the model is gated: log in at huggingface.co, accept its conditions, create a token, then run:"
  Write-Host "  & `"$venv\Scripts\hf.exe`" auth login     (older versions: huggingface-cli login)"
  Write-Host "and run this script again (finished steps are skipped/resumed)."
  exit 1
}
Write-Host "Done. Open Local Voice Studio -> Studio -> choose 'Indic Parler' voices."
