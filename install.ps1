# Astra installer for Windows. Run in PowerShell:
#   irm https://raw.githubusercontent.com/YashRaJShaRMaCODE/astra/main/install.ps1 | iex
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
$dir = Join-Path $env:LOCALAPPDATA "Astra"
Write-Host "`n  Astra: installing to $dir" -ForegroundColor Magenta
Write-Host "  The first time takes a while: about 450 MB of voice files plus Python packages. If it stops, run it again; it continues.`n"

trap {
  Write-Host "`n  Astra is not installed yet: $($_.Exception.Message)" -ForegroundColor Red
  Write-Host "  Fix that, then run the same command again. Finished steps are not repeated.`n"
  break
}
function Step($n, $text) { Write-Host "  [$n/6] $text" }
function Check($why) { if ($LASTEXITCODE -ne 0) { throw $why } }  # programs like pip do not stop the script by themselves
function Fetch($url, $out) {  # a half-finished download must never look like a finished one
  Invoke-WebRequest $url -OutFile "$out.part"
  Move-Item "$out.part" $out -Force
}
function Has-Python {
  if (-not (Get-Command py -ErrorAction SilentlyContinue)) { return $false }
  $ErrorActionPreference = "Continue"
  py -3.12 -c "print(1)" 2>$null | Out-Null
  return $LASTEXITCODE -eq 0
}

# 1. Python 3.12 (installed per-user with winget if missing)
Step 1 "Python 3.12"
if (-not (Has-Python)) {
  if (-not (Get-Command winget -ErrorAction SilentlyContinue)) { throw "Python 3.12 is missing. Install it from https://www.python.org/downloads/ first." }
  winget install -e --id Python.Python.3.12 --scope user --silent --accept-package-agreements --accept-source-agreements | Out-Null
  $env:Path = [Environment]::GetEnvironmentVariable("Path", "User") + ";" + $env:Path
  if (-not (Has-Python)) { throw "Python 3.12 did not install. Close this window, open a new PowerShell and try again, or get it from https://www.python.org/downloads/" }
}

# 2. Code (fresh copy; keeps your memory in data/, your config.json and downloaded models)
Step 2 "Astra's code"
$zip = Join-Path $env:TEMP "astra.zip"
Invoke-WebRequest "https://github.com/YashRaJShaRMaCODE/astra/archive/refs/heads/main.zip" -OutFile $zip
$tmp = Join-Path $env:TEMP "astra-src"; Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
Expand-Archive $zip $tmp -Force
New-Item -ItemType Directory -Force $dir | Out-Null
# An old copy that is still running would keep its files locked and stay on the old version
Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" | Where-Object { $_.ExecutablePath -eq (Join-Path $dir ".venv\Scripts\pythonw.exe") } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
$new = Join-Path $tmp "astra-main"
if (Test-Path (Join-Path $dir "config.json")) {
  Move-Item (Join-Path $new "config.json") (Join-Path $new "config.default.json") -Force
  Write-Host "        Kept your settings. The new defaults are in config.default.json."
}
Copy-Item (Join-Path $new "*") $dir -Recurse -Force
Set-Location $dir

# 3. Python packages
Step 3 "Packages (a few minutes the first time)"
if (-not (Test-Path ".venv\Scripts\pythonw.exe")) { py -3.12 -m venv .venv; Check "Python could not prepare its folder in $dir." }
.\.venv\Scripts\python -m pip install -q --disable-pip-version-check -r requirements.txt
Check "Some packages did not install. Check your internet and free disk space."

# 4. Offline ears and voice
Step 4 "Ears and voice"
New-Item -ItemType Directory -Force "models\piper" | Out-Null
if (-not (Test-Path "models\speaker.onnx")) {
  Write-Host "        Downloading voice-lock model (27 MB)..."
  Fetch "https://huggingface.co/Wespeaker/wespeaker-voxceleb-resnet34-LM/resolve/main/voxceleb_resnet34_LM.onnx" "$env:TEMP\speaker.onnx"
  if ((Get-FileHash "$env:TEMP\speaker.onnx" -Algorithm SHA256).Hash -ne "7BB2F06E9DF17CDF1EF14EE8A15AB08ED28E8D0EF5054EE135741560DF2EC068") { throw "The voice-lock download is damaged. Run the installer again." }
  Move-Item "$env:TEMP\speaker.onnx" "models\speaker.onnx" -Force
}
if (-not (Test-Path "models\vosk-model-small-en-in-0.4")) {
  Write-Host "        Downloading wake-word model (36 MB)..."
  Fetch "https://alphacephei.com/vosk/models/vosk-model-small-en-in-0.4.zip" "$env:TEMP\vosk.zip"
  Expand-Archive "$env:TEMP\vosk.zip" "models" -Force
}
$voice = "https://huggingface.co/rhasspy/piper-voices/resolve/main/hi/hi_IN/priyamvada/medium/hi_IN-priyamvada-medium.onnx"
foreach ($ext in "", ".json") {
  $out = "models\piper\hi_IN-priyamvada-medium.onnx$ext"
  if (-not (Test-Path $out)) { Write-Host "        Downloading offline voice..."; Fetch "$voice$ext" $out }
}

# 5. Aether key = Astra's brain (tokens count on your Aether account)
Step 5 "Brain"
if (-not [Environment]::GetEnvironmentVariable("AETHER_API_KEY", "User")) {
  Write-Host "`n  Paste your Aether API key (free at https://aether-yrs.vercel.app/keys) and press Enter."
  Write-Host "  What you paste stays hidden. No key? Press Enter to skip; she then needs Ollama (https://ollama.com)."
  $key = [Net.NetworkCredential]::new("", (Read-Host "  Key" -AsSecureString)).Password.Trim()
  if ($key) {
    [Environment]::SetEnvironmentVariable("AETHER_API_KEY", $key, "User")
    Write-Host "  Key saved ($($key.Length) characters)." -ForegroundColor Green
  } else {
    Write-Host "  Skipped. Astra can't answer until you run this again with a key, or install Ollama and run: ollama pull qwen2.5:3b" -ForegroundColor Yellow
  }
}

# 6. Shortcuts: Start menu + start with Windows
Step 6 "Shortcuts"
$shell = New-Object -ComObject WScript.Shell
foreach ($place in [Environment]::GetFolderPath("Programs"), [Environment]::GetFolderPath("Startup")) {
  $lnk = $shell.CreateShortcut((Join-Path $place "Astra.lnk"))
  $lnk.TargetPath = Join-Path $dir ".venv\Scripts\pythonw.exe"
  $lnk.Arguments = "switch.py"
  $lnk.WorkingDirectory = $dir
  $lnk.Save()
}

Start-Process (Join-Path $dir ".venv\Scripts\pythonw.exe") "switch.py" -WorkingDirectory $dir
Write-Host "`n  Done. Astra is waking up: her orb shows at the bottom right of your screen." -ForegroundColor Green
Write-Host "    Talk to her     say 'Astra', or press Ctrl+Alt+N"
Write-Host "    Turn off or on  Ctrl+Alt+A"
Write-Host "    Something wrong cd '$dir'; .venv\Scripts\python doctor.py"
Write-Host "    Uninstall       turn her off, then delete $dir and the two Astra shortcuts (Start menu, Startup)`n"
