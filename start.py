"""Optional launcher. Creates a local virtual environment and opens the pilot."""
from pathlib import Path
import os
import subprocess
import sys
import time
import urllib.request
import venv
import webbrowser

root=Path(__file__).resolve().parent
os.chdir(root)
folder=root/".venv"
python=folder/("Scripts/python.exe" if os.name=="nt" else "bin/python")
if not python.exists():
    print("Creating a private Python environment for Daymark…",flush=True)
    venv.create(folder,with_pip=True)
if subprocess.run([python,"-c","import fastapi, uvicorn, reportlab"],stderr=subprocess.DEVNULL).returncode:
    print("Installing FastAPI, Uvicorn and ReportLab from your configured Python package index…",flush=True)
    subprocess.run([python,"-m","pip","install","-r","requirements.txt"],check=True)
url="http://127.0.0.1:8000/"
server=subprocess.Popen([python,"main.py"])
try:
    for _ in range(80):
        time.sleep(.15)
        if server.poll() is not None:
            sys.exit("Server failed to start. Check that port 8000 is free.")
        try:
            with urllib.request.urlopen(url,timeout=1) as response:
                if b"Daymark" in response.read():
                    print("Open "+url+"  |  Press Ctrl+C to stop.",flush=True)
                    webbrowser.open(url)
                    break
        except OSError:
            pass
    server.wait()
except KeyboardInterrupt:
    pass
finally:
    if server.poll() is None:
        server.terminate()
        server.wait()
