"""Astra-Setup.exe: double-click installer. Runs the same one-line PowerShell install."""
import subprocess

URL = "https://raw.githubusercontent.com/YashRaJShaRMaCODE/astra/main/install.ps1"
print("Installing Astra. The first time takes a while (about 450 MB of voice files). Keep this window open.\n")
code = subprocess.call(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", f"irm {URL} | iex"])
input("\nPress Enter to close." if code == 0 else
      "\nAstra is not installed yet. The message above says why. Fix that, then run this setup again;\n"
      "it continues from where it stopped. If there is no message, check your internet.\nPress Enter to close.")
