"""Double-click entry point. Keep setup and service output in one terminal."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import venv
import webbrowser
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tooling/scripts'))
from helper_discovery import healthy


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--enable-preview', action='store_true')
    parser.add_argument('--no-browser', action='store_true')
    parser.add_argument('--port', type=int, default=8080)
    parser.add_argument('--updates-dir', type=Path)
    args = parser.parse_args()
    address = 'http://127.0.0.1:'+str(args.port)
    if healthy(address):
        print('Oboe helper is already running: '+address+'/', flush=True)
        if not args.no_browser: webbrowser.open(address+'/')
        return 0
    environment = ROOT/'.venv-helper'
    python = environment/('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
    if not python.exists():
        print('First launch: preparing an isolated Python environment...', flush=True)
        venv.EnvBuilder(with_pip=True).create(environment)
    # Preserve preview opt-in across upgrades, including Chromium revision changes.
    args.enable_preview |= (environment/'.oboe-preview-ready').exists()
    requirement = ROOT/('requirements-preview.txt' if args.enable_preview else 'requirements-helper.txt')
    import hashlib
    wanted = hashlib.sha256(requirement.read_bytes()+(ROOT/'requirements-helper.txt').read_bytes()).hexdigest()
    marker = environment/('.oboe-preview-ready' if args.enable_preview else '.oboe-ready')
    if not marker.exists() or marker.read_text() != wanted:
        print('Preparing the helper dependencies. This is needed once per update.', flush=True)
        subprocess.run([str(python),'-m','pip','install','-r',str(requirement)],check=True)
        marker.write_text(wanted)
    browser_path = ROOT/'tooling/runs/preview-browsers'
    if not browser_path.exists(): browser_path = ROOT/'.oboe-browsers'
    os.environ.setdefault('PLAYWRIGHT_BROWSERS_PATH',str(browser_path))
    worker = ROOT/'tooling/scripts/preview_worker.py'
    probe = subprocess.run([str(python),str(worker),'--check'],capture_output=True)
    if args.enable_preview and probe.returncode:
        print('Installing the optional Chromium preview browser...',flush=True)
        subprocess.run([str(python),'-m','playwright','install','chromium'],check=True)
        probe = subprocess.run([str(python),str(worker),'--check'],capture_output=True)
    preview = probe.returncode == 0
    print('Starting Oboe helper. Keep this terminal open; Ctrl+C stops it.',flush=True)
    if not preview:
        print('For live snapshots, double-click Enable Oboe Previews.cmd after stopping this helper.',flush=True)
    command = [str(python),'-u',str(ROOT/'tooling/scripts/serve_oboe_helper.py'),
               '--bind','0.0.0.0','--port',str(args.port)]
    if preview: command.append('--preview')
    if args.updates_dir: command.extend(['--updates-dir',str(args.updates_dir)])
    try:
        process = subprocess.Popen(command)
        until = time.monotonic()+20
        while not healthy(address):
            if process.poll() is not None:
                return process.returncode
            if time.monotonic() > until:
                print('Helper is still starting; its address will appear below.', flush=True)
                break
            time.sleep(.2)
        if not args.no_browser and healthy(address): webbrowser.open(address+'/')
        return process.wait()
    except KeyboardInterrupt:
        return 0


if __name__ == '__main__':
    raise SystemExit(main())
