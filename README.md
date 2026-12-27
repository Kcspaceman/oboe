# Oboe

Oboe is a new web browser for the **Apple Newton MessagePad 2100**. It also runs in [Einstein](https://github.com/pguyot/Einstein).

There's something especially satisfying about using a Newton to go looking for Newton software. Point Oboe at a copy of the UNNA archive on your home network, follow the links with the pen and tap a `.pkg` file. It lands in your In Box.

Or you could read the morning news.

[![Oboe opens MacRumors from Bookmarks and pages down to a photograph on the Newton screen](docs/demo.gif)](docs/demo.gif)

*MacRumors via Oboe Helper, captured in Einstein.*

**Source code only for now.** The [build notes](BUILD.md) explain what's needed to make a package. The compiler used for RC2 includes changes that aren't in this repository. If you already have Oboe on a MessagePad, [keep that copy in place](SUPPORT.md).

## Two ways to get online

Oboe reads plain HTTP pages, follows links, submits simple search forms and displays small GIFs on its own. Try **The first website** on the welcome screen, or [put a few Newton packages on your own web server](https://kcspaceman.github.io/oboe/setup.html#shelf).

For HTTPS, run [Oboe Helper](helper/Quickstart.md) on a computer at home. It fetches pages, splits long articles into sections and scales photos to the screen in 16 shades of gray. The Newton lays out the text so you can start reading while the pictures arrive.

Open Wikipedia from Bookmarks and try writing *Apple Newton* in the search box. There's also a **Newton & retro** group with UNNA, NewtonTalk and Low End Mac. Add your own favorites and they'll be there next time you open Oboe.

Some sites depend on scripts and come through only in part. If you're curious about the original layout, the helper can send a snapshot. The Newton's connection to the helper is plain HTTP, even for HTTPS sites, so stick to public pages on a network you trust.

## ✍️ A few things to try with the pen

- **Try New York or Geneva.** In **Preferences → Reading**, change the type size and spacing, or set pictures to **Tap to load**.
- **Circle something on the page.** The ink is temporary. For something worth keeping, use **Copy page text** in the **i** menu and paste it into Notes.
- **Hold Back or Forward** to pick a page from your history. Oboe remembers your place and can reuse cached text. If a **Site menu** appears, you can jump to another part of the site without scrolling back up.
- **Try the dot** beside the Newton's scroll arrows to jump to either end. On a long article, another Page Down at the bottom takes you to the next section.
- **Tap the welcome picture** to hear the little [startup tune](https://kcspaceman.github.io/oboe/#tune) again. 🎵

With a Newton Keyboard, Tab moves between links, Return opens one and the left and right arrows go Back and Forward. If the backlight times out while you're waiting for a page, Oboe brings it back when the page is ready.

## What you'll need

- A MessagePad 2100 or Einstein with 4 MiB of RAM, Newton OS 2.1, a working network connection, Newton Internet Enabler (NIE) and [NHttpLib 3.5](https://40hz.org/Pages/newton/packages/nhttplib/).
- [NTox](https://40hz.org/Pages/newton/packages/ntox/) and [IC/VC](https://40hz.org/Pages/newton/packages/icvc/) if you want to use **Put Away** to install packages from In Box.
- For HTTPS, a computer running the optional helper. You can run it with Python 3.12 or build the Windows x64 tray version.

[Set up your Newton](https://kcspaceman.github.io/oboe/setup.html) · [Reading tips and FAQ](https://kcspaceman.github.io/oboe/faq.html)

## About Oboe

Oboe began in April 2026 as a hobby project. The author, a hobbyist programmer for 20 years, designed the browser and tested it on a real MP2100. Sol 6.1, Sol 6.2 and Astra 6.3 wrote most of the code and helped debug and test it.

Development used [Codex](https://openai.com/codex/), [tntk](https://github.com/ekoeppen/tntk) to compile NewtonScript and Einstein for repeatable tests and screenshots. The helper uses Pillow for pictures and, optionally, Playwright and Chromium for previews.

[Known issues](SUPPORT.md) · [Privacy](PRIVACY.md) · [Home network notes](SECURITY.md) · [Pitch in](CONTRIBUTING.md) · [Changes](CHANGELOG.md) · [GPLv3](LICENSE) · [Credits](NOTICES.md)
