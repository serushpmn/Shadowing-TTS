$ErrorActionPreference='Stop'
Set-Location (Split-Path $PSScriptRoot)
if (!(Get-Command git -ErrorAction SilentlyContinue)) {throw 'Git is required. Install Git for Windows.'}
if (!(Get-Command py -ErrorAction SilentlyContinue)) {throw 'Python launcher missing. Install Python 3.12.'}
& py -3.12 --version
if ($LASTEXITCODE) {throw 'Python 3.12 is required for the native speech environment.'}
if (!(Test-Path -LiteralPath '.venv/Scripts/python.exe')) {throw 'Install application requirements first. See docs/installation.md.'}
function Invoke-CheckedCommand {
    $exe,$params=$args
    & $exe @params
    if ($LASTEXITCODE) {throw "Failed to run $exe"}
}
$engine=Join-Path $PWD 'data/engine'
$source=Join-Path $engine 'source'
$python=Join-Path $engine 'env/Scripts/python.exe'
if (Test-Path -LiteralPath "$engine/ready") {Remove-Item -LiteralPath "$engine/ready"}
if (!(Test-Path $source)){
    Invoke-CheckedCommand git clone --depth 1 --filter=blob:none --sparse --branch v1.0 https://github.com/hangry-labs/kokoroTTS.git $source
}
if ((git -C $source rev-parse HEAD) -ne '4705067088d5b07ae15b2727c60eb12998ba8bec'){throw 'Unexpected engine revision'}
Invoke-CheckedCommand git -C $source sparse-checkout set kokorotts
Invoke-CheckedCommand py -3.12 -m venv "$engine/env"
Invoke-CheckedCommand $python -m pip install --upgrade pip==26.3.1 setuptools==81.0.0
Invoke-CheckedCommand $python -m pip install torch==2.11.0 --index-url https://download.pytorch.org/whl/cpu
Invoke-CheckedCommand $python -m pip install fastapi uvicorn defusedxml loguru numpy==2.2.6 transformers==5.27.1 'misaki[de,en] @ https://github.com/hexgrad/misaki/archive/bbaf917e7bf7fbbe830f74f4acda6583ce1c0caf.tar.gz' espeakng-loader
$env:HF_HUB_DISABLE_XET='1'
$env:HF_HUB_DOWNLOAD_TIMEOUT='300'
Invoke-CheckedCommand $python -c "from huggingface_hub import hf_hub_download as get; get('hexgrad/Kokoro-82M','config.json'); [get('kikiri-tts/kikiri-german-'+v,f) for v in ['martin','victoria'] for f in ['voices/'+v+'.pt','kikiri_german_'+v+'_ep10.pth']]"
Copy-Item "$source/kokorotts" $engine -Recurse -Force
Copy-Item "$source/VERSION" $engine -Force
$ffmpeg=& .venv/Scripts/python -c 'import imageio_ffmpeg;print(imageio_ffmpeg.get_ffmpeg_exe())'
if ($LASTEXITCODE) {throw 'FFmpeg package missing. Reinstall application requirements.'}
Copy-Item $ffmpeg "$engine/ffmpeg.exe" -Force
Set-Content "$engine/ready" 'v1.0'
Write-Output 'CPU engine installed. Start EchoSpeak.bat will launch the service.'
