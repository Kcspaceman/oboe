# Oboe Helper

If you're browsing a home web server over plain HTTP, the Newton has everything it needs. For Wikipedia, Low End Mac and other HTTPS sites, give it a hand with a computer on the same network.

The computer fetches the page, breaks long articles into sections and turns big photographs into small grayscale pictures. The Newton draws the text in its own fonts and handles the links, pen and keyboard.

Use a home network you trust. Anyone who can reach the helper can use it. Leave port forwarding off. The Newton's connection to the computer is plain HTTP, so keep passwords and private information out of it.

## Start the helper

### From source with Python 3.12

In the top folder of the [Oboe source](https://github.com/Kcspaceman/oboe), make a virtual environment with `python -m venv .venv`. Use `python3.12` if that's how your system names it.

Activate it with `.\.venv\Scripts\Activate.ps1` in PowerShell or `. .venv/bin/activate` in a Unix shell. Then run

```sh
python -m pip install -r requirements-helper.txt
python tooling/scripts/serve_oboe_helper.py --bind 0.0.0.0 --port 8080
```

This listens on all network interfaces. Allow incoming connections only from your trusted LAN. Leave the terminal open and visit <http://127.0.0.1:8080/> on that computer. Ctrl+C stops the helper.

### If you have a Windows x64 build

Extract **Oboe-helper-Windows.zip** to a writable folder. Keep the files together and open **Oboe Helper.exe** in the top folder. If Windows asks, allow access on your private network only.

Double-click the green O in the tray to reopen the dashboard. Right-click it to start at sign-in or quit. Closing the dashboard leaves the helper running. Moving the folder can prompt Windows to ask about network access again.

## Connect the Newton

1. Look for **Newton helper address** on the dashboard. That's the address to use on the Newton. The one beginning with `127.0.0.1` only works on the computer itself.
2. On first use in **Auto** with no saved address, Oboe looks for a helper. Tap **Helper found**, then **Choose helper**. Pick the address that matches the dashboard.
3. If you opened Oboe before starting the helper, go to **i → Preferences → Find Helper**. If you already have a list, tap **Choose helper → Search again**. You can also write in the whole address, including `http://` and the port.
4. Choose **Auto**. Open **Bookmarks**, pick Wikipedia and try a search. The dashboard should show the Newton's visit.

If the search for a helper comes up empty, try the address by hand first. Discovery uses UDP port 19880. The pages themselves come over TCP port 8080 by default, so one can work without the other. Check for guest Wi-Fi isolation, firewall rules and a change of address on the computer.

## A peek at the original page

For an occasional look at the site's layout, you can ask Chromium for a snapshot. On Windows, **Enable previews** in the tray menu downloads Chromium and restarts the helper. Let any transfers finish first.

From source, stop the helper, run these commands in the same environment and add `--preview` to the server command above.

```sh
python -m pip install -r requirements-preview.txt
python -m playwright install chromium
```

On a web page, tap the title and choose **Page preview**. Tap the title again to get back to reading.

## Checking for updates

There is no public update feed yet. The Newton's **Check for updates** asks this helper for a package. The dashboard can check a configured local update folder by hand or every three days if you opt in. Windows tray alerts open the dashboard for review. You choose when to install.

If you already have Oboe on a MessagePad, [keep your installed copy](https://github.com/Kcspaceman/oboe/blob/main/SUPPORT.md). Removing it has caused crashes.
