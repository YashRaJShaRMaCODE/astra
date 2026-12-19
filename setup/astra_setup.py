"""Astra-Setup.exe: double-click installer. Runs the same one-line PowerShell install."""
import subprocess

URL = "https://raw.githubusercontent.com/YashRaJShaRMaCODE/astra/main/install.ps1"
print("Installing Astra... this takes a few minutes the first time.\n")
code = subprocess.call(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", f"irm {URL} | iex"])
input("\nDone. Say 'Hey Astra' to start. Press Enter to close." if code == 0 else "\nSomething went wrong. Press Enter to close.")
