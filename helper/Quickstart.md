# Oboe Helper

With Oboe Helper running on a PC on the same network as your Newton, you can browse HTTPS sites and read articles that would otherwise be too large to fit in the MessagePad's memory.

The helper fetches each page, divides long articles into sections and converts GIF, JPEG, PNG and WebP pictures to 16 levels of greyscale. Oboe lays out the page on the Newton, using its own fonts and controls for reading, following links and filling in forms.

The Newton uses HTTP to reach the helper, which generally uses HTTPS to reach the website. Keep the helper on a network you trust and use it for public pages.

## Running the Windows helper

On a 64-bit Windows PC, extract [**Oboe-helper-Windows.zip**](https://github.com/Kcspaceman/oboe/releases/latest/download/Oboe-helper-Windows.zip) to a folder you can write to and open **Oboe Helper.exe** in the top folder. If Windows asks about network access, allow it on your private network.

The dashboard opens in your web browser and shows the address to use on the Newton. Closing the dashboard leaves the helper running. Double-click the green O in the Windows tray to reopen it, or right-click the icon to enable previews, start the helper at sign-in or quit.

## Connecting the Newton

1. On its first run in **Auto** mode, Oboe looks for a helper on your network. If you see **Helper found** on the welcome screen, tap it and select **Choose helper**.
2. Choose the address that matches **Newton helper address** on the dashboard. The address beginning with `127.0.0.1` is for the dashboard on the PC itself.
3. If you started the helper after opening Oboe, tap **i → Preferences → Find Helper**. If you already have a list of addresses, use **Choose helper → Search again**.
4. With **Auto** selected, open Wikipedia from Bookmarks and try a search. You'll see the request register on the dashboard.

If Oboe can't find the PC, you can enter the address shown on the dashboard by hand, including `http://` and the port. Discovery uses UDP port 19880, while pages come over TCP port 8080 by default. Guest Wi-Fi and firewall settings can prevent devices from finding each other even when a manual connection works.

## Running the helper with Python

You can also run Oboe Helper using Python 3.12. In the top folder of the [Oboe source tree](https://github.com/Kcspaceman/oboe), create a virtual environment with `python -m venv .venv`, using `python3.12` if that's how your system names it.

Activate the environment with `.\.venv\Scripts\Activate.ps1` in PowerShell or `. .venv/bin/activate` in a Unix shell, then run

```sh
python -m pip install -r requirements-helper.txt
python tooling/scripts/serve_oboe_helper.py --bind 0.0.0.0 --port 8080
```

This listens on all network interfaces, so limit incoming connections to your home network. While the helper is running, you can open the dashboard at <http://127.0.0.1:8080/> on the PC. Press Ctrl+C in the terminal to stop the helper.

## Page previews

To see a snapshot of the original page layout, choose **Enable previews** from the Windows tray menu. This downloads Chromium and restarts the helper, so let any transfers finish first.

If you're running the Python version, stop the helper, run the following commands in the same environment and add `--preview` to the server command above.

```sh
python -m pip install -r requirements-preview.txt
python -m playwright install chromium
```

On the Newton, tap the title of a web page and choose **Page preview**. Tapping the title again returns you to the article.

## Updates

The Newton's **Check for updates** command asks the helper for a newer Oboe package. If one is available, you can download it to In Box. On the PC, the dashboard lets you check the configured update source yourself or select **Check every three days** for Windows tray notifications. Follow the [GitHub release link](https://github.com/Kcspaceman/oboe/releases/latest) to download a new version yourself.
