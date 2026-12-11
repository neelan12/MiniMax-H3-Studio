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
function Step($n, $t) { Write-Host ""; Write-Host "[$n/6] $t" -ForegroundColor Cyan }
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
Write-Host "   video + sound AI on your own laptop (8 GB GPU)" -ForegroundColor Yellow
Write-Host "====================================================" -ForegroundColor Yellow

Step 1 "Checking your PC"
try { $gpu = & nvidia-smi --query-gpu=name,memory.total --format=csv,noheader 2>$null } catch { $gpu = $null }
if (-not $gpu) { throw "No NVIDIA GPU found (nvidia-smi). H3 Studio needs an NVIDIA GPU with 8 GB VRAM or more. Update your NVIDIA driver and try again." }
Ok "GPU: $gpu"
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
