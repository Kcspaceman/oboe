# Oboe Helper

Open the dashboard to check for updates. Choose **Check every three days** for automatic checks while the helper is running. Windows tray alerts open the dashboard for review. Helper installation requires confirmation. On the Newton, use **Check for Updates** to request a download to In Box. Check the known issues before replacing an installed copy.

Oboe Helper runs on a computer on the same trusted network as your Newton. It retrieves HTTPS pages, prepares pictures and splits long articles into reading sections. Direct HTTP works without it.

## Windows x64

1. Extract **Oboe-helper-Windows.zip** to a folder you can write to. Keep the files together.
2. Open **Oboe Helper.exe** in the top folder. If Windows asks about network access, allow Oboe Helper on trusted private networks only.
3. Open Oboe on your Newton. With no saved helper, it looks for one the first time you open it in Auto mode. Tap **Helper found**, then **Choose helper**. Select the address that matches your dashboard.
4. To look again, open Preferences and tap **Find Helper**, or **Choose helper → Search again**. For manual setup, enter the dashboard's LAN address, including http:// and the port. Choose Auto and open Wikipedia.

Double-click the green O in the notification area to reopen the dashboard. Right-click it to start at sign-in, enable page previews or quit. Closing the dashboard leaves the helper running. Enabling previews installs Chromium and restarts the helper. Finish transfers first.

Keep the same folder when possible. Moving the listener can prompt Windows to ask again. Run the helper only on a trusted network, such as your home network. Anyone who can reach the helper can use it, so keep port forwarding off. The Newton connection is unencrypted. For HTTPS addresses, the helper automatically encrypts the connection from your computer to the website.

## Connection problems

Check the dashboard on the computer at http://127.0.0.1:8080/. On the Newton use the LAN address shown there. Check the private firewall rule and guest Wi-Fi isolation. If the computer's address changes, use Find Helper again. Networks that block local UDP discovery on port 19880 can still allow you to connect by entering the address yourself.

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
