# Oboe Helper

Oboe Helper runs on a computer on the same trusted network as your Newton. It retrieves HTTPS pages, prepares pictures and splits long articles into reading sections. Direct HTTP works without it.

## Windows x64

1. Extract **Oboe-helper-Windows.zip** to a folder you can write to. Keep the files together.
2. Open **Oboe Helper.exe** in the top folder. If Windows asks about network access, allow Oboe Helper on trusted private networks only.
3. Copy the dashboard's LAN address, including http:// and the port, into Oboe Preferences. Choose Auto and open Wikipedia on the Newton.

Double-click the green O in the notification area to reopen the dashboard. Right-click it to start at sign-in, enable page previews or quit. Closing the dashboard leaves the helper running. Enabling previews installs Chromium and restarts the helper. Finish transfers first.

Keep the same folder when possible. Moving the listener can prompt Windows to ask again. Don't forward the port to the internet. Anyone with network access to the helper can use it. The link to the Newton is unencrypted.

## Connection problems

Check the dashboard on the computer at http://127.0.0.1:8080/. On the Newton use the LAN address shown there. Check the private firewall rule and guest Wi-Fi isolation. If the computer's address changes, update Preferences.

## Run from source

Install Python 3.12. In the source folder run

```sh
python -m venv .venv
```

Activate with `.venv\Scripts\Activate.ps1` in Windows PowerShell or `. .venv/bin/activate` in a Unix shell. Use python3 for the first command if needed.

```sh
python -m pip install -r requirements-helper.txt
python tooling/scripts/serve_oboe_helper.py --bind 0.0.0.0 --port 8080
```

Source runs use Python as the network listener. Stop with Ctrl+C. For previews install requirements-preview.txt in the same environment, run `python -m playwright install chromium` and add `--preview` to the server command.
