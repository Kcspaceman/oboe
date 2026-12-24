# Oboe

A web reader for the Apple Newton MessagePad 2100. Follow a link with the pen, write in the margins and pick up where you left off.

[Downloads](https://github.com/Kcspaceman/oboe/releases) · [Setup](https://kcspaceman.github.io/oboe/setup.html) · [FAQ](https://kcspaceman.github.io/oboe/faq.html) · [Watch MacRumors load](docs/demo.gif)

![Oboe Home](docs/home.png) ![Reading on a Newton](docs/reading.png)

## Features

- Read HTTP pages and small GIFs directly on the Newton.
- Use the optional Oboe Helper for HTTPS, converted pictures and page previews.
- Search with simple GET forms, save bookmarks and revisit cached pages with Back and Forward.
- Read long articles in sections, annotate with ink and navigate with a Newton Keyboard.
- Download Newton packages to In Box for installation.

## Requirements

- A MessagePad 2100 with Newton OS 2.1, 4 MiB RAM, Newton Internet Enabler (NIE), a working network connection and **NHttpLib 3.5**. Oboe also runs in Einstein with equivalent networking.
- **IC/VC** for installing downloaded packages with In Box → Put Away. Ordinary browsing doesn't require it.
- For HTTPS, a computer on the same trusted network. The portable helper runs on 64-bit Windows. The [source edition](helper/Quickstart.md) uses Python 3.12.

## Installation

1. Back up your Newton. Install NIE, the driver for your network card and NHttpLib 3.5. Confirm Internet Setup connects.
2. Download **Oboe.pkg** from [Releases](https://github.com/Kcspaceman/oboe/releases). Transfer it with your Newton package installer and open Oboe in Extras.
3. Tap **The first website** on Home to check direct HTTP.
4. For HTTPS, extract **Oboe-helper-Windows.zip** and open **Oboe Helper.exe**. Enter the dashboard's LAN address and port in Oboe Preferences, select Auto and open Wikipedia.

## FAQ

**Do I need a proxy account?** No. Your own computer can run the helper. The Newton link is unencrypted, so use public pages and avoid passwords.

**Will Oboe find my computer?** Enter its address once on the Newton. Oboe remembers it. Update Preferences if the computer's address changes.

**Why does a site look different?** Oboe lays out text and images for the Newton. For a visual snapshot, enable previews from the helper tray menu, tap the page title and choose Page preview. Interactive JavaScript, streaming and secure sign-in are outside scope.

[More questions](https://kcspaceman.github.io/oboe/faq.html) · [Support](SUPPORT.md) · [Privacy](PRIVACY.md) · [Security](SECURITY.md)

## Authors and tools

Kerry Cupit, a hobbyist programmer for 20 years, conceived Oboe, directed development and tested it on a real MP2100. Over roughly three months, Kerry worked with Sol 6.1, Sol 6.2 and Astra 6.3. These AI collaborators wrote most of the code and helped design, debug and test the reader and helper.

[Codex](https://openai.com/codex/) supported development. [tntk](https://github.com/ekoeppen/tntk) compiled the NewtonScript packages. [Einstein](https://github.com/pguyot/Einstein) made repeatable Newton tests and screen captures possible. Pillow prepares images, and Playwright and Chromium render optional previews.

[Build](BUILD.md) · [Contribute](CONTRIBUTING.md) · [Changes](CHANGELOG.md) · [GPLv3](LICENSE) · [Credits](NOTICES.md)
