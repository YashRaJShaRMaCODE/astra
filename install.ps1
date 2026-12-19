# Astra installer for Windows. Run in PowerShell:
#   irm https://raw.githubusercontent.com/YashRaJShaRMaCODE/astra/main/install.ps1 | iex
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
$dir = Join-Path $env:LOCALAPPDATA "Astra"
Write-Host "`n  Astra: installing to $dir`n" -ForegroundColor Magenta

# 1. Python 3.12 (installed per-user with winget if missing)
$py = (Get-Command py -ErrorAction SilentlyContinue) -and (py -3.12 -c "print(1)" 2>$null)
if (-not $py) {
  Write-Host "  Installing Python 3.12..."
  winget install -e --id Python.Python.3.12 --scope user --silent --accept-package-agreements --accept-source-agreements | Out-Null
  $env:Path = [Environment]::GetEnvironmentVariable("Path", "User") + ";" + $env:Path
}

# 2. Code (fresh copy; keeps your memory in data/ and downloaded models)
$zip = Join-Path $env:TEMP "astra.zip"
Invoke-WebRequest "https://github.com/YashRaJShaRMaCODE/astra/archive/refs/heads/main.zip" -OutFile $zip
$tmp = Join-Path $env:TEMP "astra-src"; Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
Expand-Archive $zip $tmp -Force
New-Item -ItemType Directory -Force $dir | Out-Null
Copy-Item (Join-Path $tmp "astra-main\*") $dir -Recurse -Force
Set-Location $dir

# 3. Python packages
if (-not (Test-Path ".venv")) { py -3.12 -m venv .venv }
Write-Host "  Installing packages (a few minutes the first time)..."
.\.venv\Scripts\python -m pip install -q --upgrade pip
.\.venv\Scripts\python -m pip install -q -r requirements.txt

# 4. Offline ears and voice
New-Item -ItemType Directory -Force "models\piper","models\kokoro" | Out-Null
foreach ($f in "kokoro-v1.0.onnx","voices-v1.0.bin") {
  if (-not (Test-Path "models\kokoro\$f")) {
    Write-Host "Downloading natural voice ($f)..."
    Invoke-WebRequest "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/$f" -OutFile "models\kokoro\$f"
  }
}
if (-not (Test-Path "models\vosk-model-small-en-in-0.4")) {
  Write-Host "  Downloading wake-word model (36 MB)..."
  Invoke-WebRequest "https://alphacephei.com/vosk/models/vosk-model-small-en-in-0.4.zip" -OutFile "$env:TEMP\vosk.zip"
  Expand-Archive "$env:TEMP\vosk.zip" "models" -Force
}
$voice = "https://huggingface.co/rhasspy/piper-voices/resolve/main/hi/hi_IN/priyamvada/medium/hi_IN-priyamvada-medium.onnx"
foreach ($ext in "", ".json") {
  $out = "models\piper\hi_IN-priyamvada-medium.onnx$ext"
  if (-not (Test-Path $out)) { Write-Host "  Downloading offline voice..."; Invoke-WebRequest "$voice$ext" -OutFile $out }
}

# 5. Aether key = Astra's brain (tokens count on your Aether account)
if (-not [Environment]::GetEnvironmentVariable("AETHER_API_KEY", "User")) {
  Write-Host "`n  Paste your Aether API key (make one at https://aether-yrs.vercel.app/keys)."
  Write-Host "  Press Enter to skip and use a local Ollama brain instead."
  $key = Read-Host "  Key"
  if ($key) { [Environment]::SetEnvironmentVariable("AETHER_API_KEY", $key.Trim(), "User") }
}

# 6. Shortcuts: Start menu + start with Windows
$shell = New-Object -ComObject WScript.Shell
foreach ($place in [Environment]::GetFolderPath("Programs"), [Environment]::GetFolderPath("Startup")) {
  $lnk = $shell.CreateShortcut((Join-Path $place "Astra.lnk"))
  $lnk.TargetPath = Join-Path $dir ".venv\Scripts\pythonw.exe"
  $lnk.Arguments = "switch.py"
  $lnk.WorkingDirectory = $dir
  $lnk.Save()
}

Start-Process (Join-Path $dir ".venv\Scripts\pythonw.exe") "switch.py" -WorkingDirectory $dir
Write-Host "`n  Done. Astra is on: say 'Astra' or press Ctrl+Alt+N. Ctrl+Alt+A turns her off or on." -ForegroundColor Green
Write-Host "  Uninstall: delete $dir and the Astra shortcuts.`n"
