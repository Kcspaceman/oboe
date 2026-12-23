# Oboe Helper · Private beta

The helper brings HTTPS pages, article formatting, converted images and package downloads to Oboe. Direct HTTP works with the helper off. Some interactive sites, sign-ins and pages that block automated access may fail.

## Windows x64 portable ZIP

Extract the entire ZIP into a writable folder. Run **Oboe Helper.exe**. No Python setup is needed. This private test build is unsigned. Use only a copy from a trusted source.

Double-click the green O in the notification area to reopen the dashboard. Right-click for these options.

- **Start at sign-in** adds a shortcut for your account. Turn it off before moving or deleting the folder.
- **Enable previews** downloads Chromium into the browsers folder and restarts the helper. Finish active requests first. Disable previews to stop using Chromium. Quit before removing downloaded browsers.
- **Quit Oboe Helper** stops the service. Closing the dashboard alone leaves it running.

Only run one helper on a given port. Quit an older copy before switching versions. To change the port, launch the executable with `--port 8081` and use the new address on the Newton.

## Source ZIP · Python 3.12

On Windows run **Start Oboe Helper.cmd**. For optional Chromium, stop with Ctrl+C and run **Enable Oboe Previews.cmd**. On macOS or Linux, run these commands in the extracted folder.

```sh
python3 -m venv .venv-helper
.venv-helper/bin/python -m pip install -r requirements-helper.txt
.venv-helper/bin/python tooling/scripts/serve_oboe_helper.py --bind 0.0.0.0 --port 8080
```

Open http://127.0.0.1:8080/ on the computer. Stop with Ctrl+C. For optional previews install requirements-preview.txt in the same environment, run `.venv-helper/bin/python -m playwright install chromium` and add `--preview` to the server command. Linux may need additional browser libraries. Mac and Linux are pending platform tests.

## Connect

Use only a trusted private LAN. Anyone with network access to the port can use the helper. The Newton connection is unencrypted, including for HTTPS websites. Avoid passwords and private data. Keep the port off the public internet.

1. On the Newton open Oboe Preferences. Enter the LAN address shown on the dashboard, including http:// and the port. Choose Auto.
2. Open https://www.wikipedia.org/ and watch Newton activity. If there is no contact, check the address, firewall and guest Wi-Fi isolation. The Newton does not automatically select a helper.
3. Open Connection help for aggregate counters and troubleshooting. Inspect the diagnostics JSON before sharing. No browsing history is included.

By default Check package verifies the local private release. Public checks require a separately trusted publisher configuration. Daily checks are optional. On Windows, choose Update and restart helper when offered. Finish transfers first. The tray starts a verified copy in a separate folder and checks its version and health twice. Failed startup restarts the prior service. Keep the previous folder for recovery and shared preview browsers. Source users switch folders manually. After the helper is ready, check for updates on your Newton and install from In Box.

Private destinations are blocked by default. To permit a trusted intranet server, add its numeric private address and port on one line of oboe-intranet.txt next to the launcher, for example 192.168.1.42:80. Restart the helper. All connected clients and websites can request allowed destinations. Avoid adding administrative services. Clear caches from the local dashboard after browsing, or quit to discard in-memory state.

By default updates stay local. The bundled releases folder is a snapshot. On the Newton choose Check for Updates to request an available package, then install it manually from In Box.
