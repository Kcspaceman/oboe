# Oboe

**Today's web on your Newton.**

Open the morning news, follow a link or look something up on Wikipedia. Oboe fits the story to your MessagePad, with room for headlines, photographs and a note in your own handwriting.

[Get Oboe](https://github.com/Kcspaceman/oboe/releases) · [Set up your Newton](https://kcspaceman.github.io/oboe/setup.html)

[![Watch Oboe open MacRumors](docs/demo.gif)](docs/demo.gif)

## 📖 Start reading while the pictures arrive

Oboe gives the words a head start. Photos load as you reach them, scaled to the screen in 16 shades of gray. Headings, captions, lists and links help you find your way around a page. At the end of a long section, press Page Down to keep reading.

Looking for another section of a site? When Oboe finds the main navigation, **Site menu** stays within reach as you read. Tap it to jump to another section without scrolling back to the top.

Tap a link with the pen. Write a search term in a field. Add a bookmark or leave an ink mark beside a passage. Hold either history arrow to jump back several pages. When a page is still in the cache, Oboe can bring it back without downloading the text again.

## Pen or keyboard, light or dark

With a Newton Keyboard, press Tab to move between links and Return to open one. Use the left and right arrows for Back and Forward, Command-L for an address and Command-B for Bookmarks.

Oboe remembers whether you were reading with the backlight on. If it times out while a page loads, the light comes back when the page is ready. For longer battery life, open **Preferences → Display & input** and choose **Turn off backlight while loading**. Oboe switches the light off while you wait and restores it when you can read again.

## Two ways to browse

The Newton can open plain HTTP pages, submit simple searches and display small GIFs on its own. For HTTPS sites, run **Oboe Helper** on a computer on your network. It turns modern pages and large images into smaller pieces the Newton can display. You decide whether to enable a browser preview for a look at the original layout.

## What you'll need

- A MessagePad 2100 with Newton OS 2.1 and 4 MiB RAM, a working network connection, Newton Internet Enabler (NIE) and NHttpLib 3.5. Einstein works with the same Newton software.
- NTox and IC/VC if you want to install downloaded packages with **Put Away** in In Box.
- For HTTPS, a computer on the same trusted network. The portable helper runs on 64-bit Windows. The [source version](helper/Quickstart.md) uses Python 3.12.

## Get started

1. Install NIE, your network card driver and NHttpLib 3.5. Check your connection in Internet Setup.
2. Transfer [Oboe.pkg](https://github.com/Kcspaceman/oboe/releases) with your Newton package installer. Open Oboe in Extras and tap **The first website** to try direct HTTP.
3. For HTTPS, extract **Oboe-helper-Windows.zip** and open **Oboe Helper.exe**. On the Newton, open Preferences and tap **Find Helper**. Choose the address shown on your computer, then try Wikipedia.

## FAQ

**Can I connect by hand?** Yes. Enter the full address from the helper dashboard in Preferences. Oboe remembers it.

**Can I see the original page?** Enable previews in the Windows tray menu, tap the page title and choose **Page preview**. Some sites block access or require interactive scripts.

**Why use a trusted home network?** The connection between the Newton and the helper is unencrypted. Anyone who can reach the helper can use it. When you open an HTTPS address, the helper automatically encrypts its connection to that site. Plain HTTP stays unencrypted.

**How do I check for updates?** On the Newton, use **Check for Updates** to compare your copy of Oboe with the package on your helper. On the computer, open the helper dashboard and choose **Check for updates**. Turn on **Check every three days** for Windows tray alerts about Oboe and Oboe Helper. Click an alert to review the available versions. You choose when to install. A local folder only reports what it contains. A signed GitHub feed can also install verified helper upgrades after confirmation.

**Can I update from In Box?** Choose **Download to In Box** after checking for updates. If Put Away reports that Oboe is already on Internal, keep your installed copy. Deleting Oboe can crash an MP2100. See [known issues](SUPPORT.md).

[More questions](https://kcspaceman.github.io/oboe/faq.html) · [Support](SUPPORT.md) · [Privacy](PRIVACY.md) · [Security](SECURITY.md)

## Authors and tools

The author has been a hobbyist programmer for 20 years. The idea behind Oboe was simple. Could a MessagePad still be a pleasant place to read today's web, using the pen, the screen and the software it already had?

The first Oboe prototypes date to April 2026. The author guided the design and tested Oboe on a real MP2100. Sol 6.1, Sol 6.2 and Astra 6.3 wrote most of the code and helped develop, debug and test the reader and helper.

Development used [Codex](https://openai.com/codex/), the [tntk](https://github.com/ekoeppen/tntk) NewtonScript compiler and [Einstein](https://github.com/pguyot/Einstein) for repeatable tests and screenshots. Pillow prepares images. Playwright and Chromium render optional previews.

[Build](BUILD.md) · [Contribute](CONTRIBUTING.md) · [Changes](CHANGELOG.md) · [GPLv3](LICENSE) · [Credits](NOTICES.md)
