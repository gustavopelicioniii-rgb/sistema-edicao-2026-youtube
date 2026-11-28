# Instala/valida tudo que o fluxo usa. Pode rodar de novo: reaproveita o que já existe.
# Uso (PowerShell, dentro de fluxo-video):  powershell -ExecutionPolicy Bypass -File ferramentas\instalar.ps1
$ErrorActionPreference = "Stop"
$raiz = Split-Path $PSScriptRoot -Parent
Set-Location $raiz

function Tem($cmd) { [bool](Get-Command $cmd -ErrorAction SilentlyContinue) }

# 1) Binários do sistema (winget)
if (-not (Tem ffmpeg))  { winget install --id Gyan.FFmpeg -e --accept-source-agreements --accept-package-agreements }
if (-not (Tem yt-dlp))  { winget install --id yt-dlp.yt-dlp -e --accept-source-agreements --accept-package-agreements }
if (-not (Tem node))    { winget install --id OpenJS.NodeJS -e --accept-source-agreements --accept-package-agreements }
$lc = Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Packages\ch.LosslessCut*\LosslessCut.exe" -ErrorAction SilentlyContinue
if (-not $lc) { winget install --id ch.LosslessCut -e --accept-source-agreements --accept-package-agreements }

# 2) Python local (.venv) — torch CPU; troque o índice por cu121/cu124 se tiver GPU NVIDIA
if (-not (Test-Path ".venv\Scripts\python.exe")) { python -m venv .venv }
$py = ".venv\Scripts\python.exe"
& $py -m pip install --upgrade pip
& $py -m pip install torch==2.15.0 torchvision==0.29.2 --index-url https://download.pytorch.org/whl/cpu
& $py -m pip install faster-whisper==1.2.1 scenedetect==0.7.3 opencv-python ftfy regex tqdm pillow numpy
& $py -m pip install git+https://github.com/openai/CLIP.git
# estúdio de 1 clique: SDK oficial da Anthropic (roteiro com Claude) e voz local Piper
& $py -m pip install "anthropic>=2.14" "piper-tts>=1.8"

# 2b) Detector de rosto YuNet (opencv_zoo) para o enquadramento rosto_falante
New-Item -ItemType Directory -Force modelos | Out-Null
if (-not (Test-Path "modelos\face_detection_yunet_2023mar.onnx")) {
  Invoke-WebRequest -Uri "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx" -OutFile "modelos\face_detection_yunet_2023mar.onnx"
}

# 3) Remotion local (templates de motion)
Push-Location motion
npm install --no-audit --no-fund
Pop-Location

# 4) Relatório
& $py fv.py ambiente
