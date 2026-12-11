# MiniMax H3 Studio one-click setup: ComfyUI portable + ComfyUI-GGUF node + 5 MiniMax H3 model files (~32 GB) + H3 Studio.
# Safe to run again: anything already there is skipped, and a broken download continues where it stopped.
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
$Studio = Split-Path -Parent $PSScriptRoot           # ...\MiniMax-H3-Studio
$Base   = Split-Path -Parent $Studio                 # the folder that holds MiniMax-H3-Studio (C:\AI recommended)
$Dl     = Join-Path $Base "_downloads"
# use a ComfyUI portable that is already on this PC, otherwise install one next to the Studio folder
$Comfy = Join-Path $Base "ComfyUI_windows_portable"
foreach ($p in @($env:H3_COMFY_DIR, $Comfy, "C:\AI\ComfyUI_windows_portable", (Join-Path $env:USERPROFILE "AI\ComfyUI_windows_portable"))) {
    if ($p -and (Test-Path (Join-Path $p "ComfyUI\main.py"))) { $Comfy = $p; break }
}
$Py = Join-Path $Comfy "python_embeded\python.exe"
function Short($p) { return $p.Replace($env:USERPROFILE, "%USERPROFILE%") }
$Total = 6
function Step($n, $t) { Write-Host ""; Write-Host "[$n/$Total] $t" -ForegroundColor Cyan }
function Ok($t) { Write-Host "   OK  $t" -ForegroundColor Green }
function Size($f) { $b = (Get-Item $f).Length; if ($b -ge 1e9) { return ("{0:N2} GB" -f ($b / 1e9)) } else { return ("{0:N0} MB" -f ($b / 1e6)) } }
function Get-File($url, $out, $bytes) {
    $name = Split-Path -Leaf $out
    if (Test-Path $out) { $len = (Get-Item $out).Length; if (($bytes -and $len -eq $bytes) -or (-not $bytes -and $len -gt 1MB)) { Ok ("{0,-62} {1}" -f $name, (Size $out)); return } }
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $out) | Out-Null
    $tmp = "$out.part"
    Write-Host "   downloading $name ..."
    & curl.exe -L --fail --retry 30 --retry-delay 5 --retry-all-errors -C - --progress-bar -o $tmp $url
    if ($LASTEXITCODE -ne 0) { throw "Download failed: $name  (run the setup again - it continues where it stopped)" }
    Move-Item -Force $tmp $out
    Ok ("{0,-62} {1}" -f $name, (Size $out))
}
Write-Host "====================================================" -ForegroundColor Yellow
Write-Host "   MiniMax H3 Studio  -  one-click setup" -ForegroundColor Yellow
Write-Host "   video + sound AI: on your laptop (NVIDIA GPU) or on Modal cloud" -ForegroundColor Yellow
Write-Host "====================================================" -ForegroundColor Yellow

Write-Host ""; Write-Host "[1] Checking your PC" -ForegroundColor Cyan
# Laptop mode = MiniMax H3 on this PC's NVIDIA GPU (8 GB VRAM tested). No NVIDIA GPU / under 4 GB VRAM -> Cloud mode only (Modal).
$gpu = $null; $vram = 0
try { $gpu = & nvidia-smi --query-gpu=name,memory.total --format=csv,noheader,nounits 2>$null | Select-Object -First 1 } catch { $gpu = $null }
if ($gpu) { $gpuName = ($gpu -split ",")[0].Trim(); try { $vram = [math]::Round([double](($gpu -split ",")[-1].Trim()) / 1024, 1) } catch { $vram = 0 } }
$CloudOnly = $false
if ($env:H3_CLOUD_ONLY -eq "1") {
    $CloudOnly = $true; Write-Host "   H3_CLOUD_ONLY=1  ->  Cloud-only setup" -ForegroundColor Yellow
} elseif (-not $gpu) {
    $CloudOnly = $true
    Write-Host "   No NVIDIA GPU found. Laptop mode needs an NVIDIA GPU (at least 4 GB VRAM, 8 GB recommended)." -ForegroundColor Yellow
    Write-Host "   No problem: installing CLOUD MODE only (small download). Videos are made on Modal's 48 GB GPU." -ForegroundColor Yellow
} elseif ($vram -lt 4) {
    $CloudOnly = $true
    Write-Host "   GPU: $gpuName, $vram GB VRAM. Laptop mode needs at least 4 GB VRAM (8 GB recommended)." -ForegroundColor Yellow
    Write-Host "   Installing CLOUD MODE only (small download). Videos are made on Modal's 48 GB GPU." -ForegroundColor Yellow
} elseif ($vram -lt 7.5) {
    Write-Host "   GPU: $gpuName, $vram GB VRAM." -ForegroundColor Yellow
    Write-Host "   Laptop mode is tested on 8 GB. With $vram GB it is much slower and may run out of memory." -ForegroundColor Yellow
    $ans = Read-Host "   Type L = Laptop + Cloud (about 40 GB download)   or   C = Cloud only (small download).  [Enter = C]"
    if ($ans -notmatch '^\s*[Ll]') { $CloudOnly = $true }
    Ok ("GPU: $gpuName, $vram GB VRAM  ->  " + $(if ($CloudOnly) { "Cloud only" } else { "Laptop + Cloud" }))
} else { Ok "GPU: $gpuName, $vram GB VRAM  ->  Laptop + Cloud" }
$Flag = Join-Path $Studio "cloud_only.txt"

if ($CloudOnly) {
    $Total = 4
    Step 2 "Python for H3 Studio (small, about 30 MB with the packages)"
    $PyDir = Join-Path $Base "H3_python"; $Py = Join-Path $PyDir "python.exe"
    if (-not (Test-Path $Py)) {
        Get-File "https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip" (Join-Path $Dl "python-3.12.10-embed-amd64.zip")
        Expand-Archive -Force (Join-Path $Dl "python-3.12.10-embed-amd64.zip") $PyDir
    }
    Get-ChildItem $PyDir -Filter "python3*._pth" | ForEach-Object {   # let the small Python load pip packages
        $t = [IO.File]::ReadAllText($_.FullName); if ($t -match '(?m)^#\s*import site') { [IO.File]::WriteAllText($_.FullName, ($t -replace '(?m)^#\s*import site', 'import site')) } }
    if (-not (Test-Path (Join-Path $PyDir "Lib\site-packages\pip"))) {   # (no "pip --version" probe: its error text would stop this script)
        Get-File "https://bootstrap.pypa.io/get-pip.py" (Join-Path $Dl "get-pip.py")
        & $Py (Join-Path $Dl "get-pip.py") --no-warn-script-location -q
        if ($LASTEXITCODE -ne 0) { throw "Could not set up pip. Check the internet and run the setup again." }
    }
    Ok ("Python  ->  " + (Short $PyDir))

    Step 3 "H3 Studio app + Modal tool"
    Write-Host "   installing the app packages (1-3 min) ..."
    & $Py -m pip install --disable-pip-version-check --no-warn-script-location -q websocket-client imageio-ffmpeg pillow modal truststore
    if ($LASTEXITCODE -ne 0) { throw "pip could not install the Studio packages. Check the internet and run the setup again." }
    Set-Content -Path $Flag -Value ("Cloud-only setup, " + (Get-Date -Format "yyyy-MM-dd") + ". Run the setup again on a PC with an NVIDIA GPU for Laptop mode.")
    Ok "app packages + Modal"

    Step 4 "Desktop shortcut"
    $sh = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path ([Environment]::GetFolderPath("Desktop")) "MiniMax H3 Studio.lnk"))
    $sh.TargetPath = Join-Path $Studio "2 - Start H3 Studio.bat"; $sh.WorkingDirectory = $Studio; $sh.IconLocation = "shell32.dll,115"; $sh.Save()
    Ok "Desktop  ->  MiniMax H3 Studio"
    Write-Host ""
    Write-Host "ALL DONE!  Cloud-only setup is finished." -ForegroundColor Green
    Write-Host "H3 Studio opens in your browser now. Press 'Connect Modal' (free Modal account, `$30 credit every month), then Generate." -ForegroundColor Green
    exit 0
}
if (Test-Path $Flag) { Remove-Item -Force $Flag }   # full setup on an NVIDIA PC: Laptop mode on again
$freeGB = [math]::Round((Get-Item $Base).PSDrive.Free / 1GB)
if ($freeGB -lt 45) { Write-Host "   WARNING: only $freeGB GB free on this drive (about 40 GB is needed)" -ForegroundColor Red } else { Ok "$freeGB GB free disk" }

Step 2 "ComfyUI portable"
if (Test-Path (Join-Path $Comfy "ComfyUI\main.py")) { Ok ("ComfyUI is ready  ->  " + (Short $Comfy)) } else {
    Get-File "https://www.7-zip.org/a/7zr.exe" (Join-Path $Dl "7zr.exe")
    Get-File "https://github.com/Comfy-Org/ComfyUI/releases/download/v0.43.0/ComfyUI_windows_portable_nvidia.7z" (Join-Path $Dl "ComfyUI_windows_portable_nvidia.7z")
    Write-Host "   extracting (2-5 min) ..."
    & (Join-Path $Dl "7zr.exe") x (Join-Path $Dl "ComfyUI_windows_portable_nvidia.7z") "-o$Base" -y | Out-Null
    if (-not (Test-Path (Join-Path $Comfy "ComfyUI\main.py"))) { throw "Extract failed. Delete $Dl\ComfyUI_windows_portable_nvidia.7z and run the setup again." }
    Ok ("ComfyUI  ->  " + (Short $Comfy))
}

Step 3 "ComfyUI-GGUF node (runs the small 8 GB model)"
$gg = Join-Path $Comfy "ComfyUI\custom_nodes\ComfyUI-GGUF"
if (-not (Test-Path (Join-Path $gg "__init__.py"))) {
    Get-File "https://github.com/city96/ComfyUI-GGUF/archive/refs/heads/main.zip" (Join-Path $Dl "ComfyUI-GGUF-main.zip")
    Expand-Archive -Force (Join-Path $Dl "ComfyUI-GGUF-main.zip") (Join-Path $Dl "gguf")
    Move-Item -Force (Join-Path $Dl "gguf\ComfyUI-GGUF-main") $gg
}
$lp = Join-Path $gg "loader.py"; $src = [IO.File]::ReadAllText($lp)
if ($src -notmatch '"minimax_h3"') { [IO.File]::WriteAllText($lp, $src.Replace('IMG_ARCH_LIST = {', 'IMG_ARCH_LIST = {"minimax_h3", ')) }   # lets the node load MiniMax H3 GGUF files
& $Py -s -m pip install --disable-pip-version-check --no-warn-script-location -q -r (Join-Path $gg "requirements.txt")
if ($LASTEXITCODE -ne 0) { throw "pip could not install the GGUF package. Check the internet and run the setup again." }
Ok "ComfyUI-GGUF node + MiniMax H3 support"

Step 4 "5 model files (~32 GB)  -  the long part, you can leave it running"
$M  = Join-Path $Comfy "ComfyUI\models"
$HF = "https://huggingface.co"
Get-File "$HF/Comfy-Org/MiniMax-H3/resolve/main/text_encoders/qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors" "$M\text_encoders\qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors" 15687142551
Get-File "$HF/Comfy-Org/MiniMax-H3/resolve/main/vae/minimax_h3_video_vae_int8_convrot.safetensors" "$M\vae\minimax_h3_video_vae_int8_convrot.safetensors" 2811065184
Get-File "$HF/Comfy-Org/MiniMax-H3/resolve/main/vae/minimax_h3_audio_vae_fp32.safetensors" "$M\vae\minimax_h3_audio_vae_fp32.safetensors" 605254808
Get-File "$HF/molbal/MiniMax-H3-GGUF/resolve/main/minimax_h3_fl2va_pruned_fp8_Q4_0.gguf" "$M\unet\minimax_h3_fl2va_pruned_fp8_Q4_0.gguf" 11377542880
Get-File "$HF/lightx2v/Minimax-h3-Turbo/resolve/main/minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors" "$M\loras\minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors" 1956193000

Step 5 "H3 Studio app"
Write-Host "   installing the app packages (1-2 min, longer on a slow connection) ..."
& $Py -s -m pip install --disable-pip-version-check --no-warn-script-location -q websocket-client imageio-ffmpeg pillow
if ($LASTEXITCODE -ne 0) { throw "pip could not install the Studio packages. Check the internet and run the setup again." }
Copy-Item -Force (Join-Path $Studio "workflow\MiniMax_H3_8GB.json") (Join-Path $Comfy "MiniMax_H3_8GB.json")
Ok "app packages + ComfyUI workflow (MiniMax_H3_8GB.json)"

Step 6 "Desktop shortcut"
$sh = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path ([Environment]::GetFolderPath("Desktop")) "MiniMax H3 Studio.lnk"))
$sh.TargetPath = Join-Path $Studio "2 - Start H3 Studio.bat"; $sh.WorkingDirectory = $Studio; $sh.IconLocation = "shell32.dll,115"; $sh.Save()
Ok "Desktop  ->  MiniMax H3 Studio"
Write-Host ""
Write-Host "ALL DONE!  Laptop setup is finished." -ForegroundColor Green
Write-Host "H3 Studio opens in your browser now. Next time: double-click 'MiniMax H3 Studio' on the desktop." -ForegroundColor Green
