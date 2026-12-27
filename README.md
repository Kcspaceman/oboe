# Oboe

Oboe is a web browser for the **Apple Newton MessagePad 2100** and the [Einstein emulator](https://github.com/pguyot/Einstein), written in NewtonScript for Newton OS 2.1.

Reading an article in Oboe is much like reading a Newton Book. The text flows to the width of the screen in the Newton's own fonts, and you turn the pages with the familiar scroll arrows. If you follow a link halfway through an article, tapping Back returns you to the paragraph you were reading.

[![Opening MacRumors from Bookmarks and paging through the news in Oboe](docs/demo.gif)](docs/demo.gif)

*Reading MacRumors in Oboe, captured in Einstein with 4 MiB of RAM and Oboe Helper running on the PC.*

## Features

- **Bookmarks** for your favourite sites, with a selection of Newton, vintage computing, reference and news sites to get you started. UNNA is already bookmarked, making it easy to browse for Newton software and download packages to In Box.
- **Web pages** with headings, numbered and bulleted lists, tables, quotations, links and picture captions. You can choose Geneva or New York and adjust the type size, spacing and contrast.
- **Pen input** in text fields, so you can write a search term directly into a page. You can also mark up a page temporarily in ink or copy text and the page address into Notes.
- **Page navigation** using the Newton's up and down arrows. Tap either arrow to move a screenful at a time, or tap the dot between them to jump to the top or bottom of the page.
- **Back and Forward** with a history of recently visited pages. Holding either arrow lets you choose a page from the list, and Oboe can often bring it back from the cache without another download.
- **Newton Keyboard support** for entering addresses, filling in forms, selecting links and moving between pages. The [FAQ lists the keyboard shortcuts](https://kcspaceman.github.io/oboe/faq.html#keyboard).
- **Direct HTTP** for browsing, submitting simple forms and displaying small GIFs using the Newton's own internet connection.
- **HTTPS** with [Oboe Helper](helper/Quickstart.md) running on a PC on the same network. You can read Wikipedia, visit Amazon or catch up on the latest news from sites such as CBC and MacRumors.
- **Pictures in 16 levels of greyscale**, converted from GIF, JPEG, PNG and WebP by Oboe Helper and scaled to fit the screen. You can start reading while the pictures load or choose which ones to download as you go.
- **Page load times** averaged about five seconds in a test of 12 pages with Einstein and Oboe Helper on the same PC. We timed how long it took for the first screen to appear, with pictures still loading in the background.

## Browsing the modern web

<p align="center">
  <a href="docs/helper-dashboard.png"><img src="docs/helper-dashboard.png" width="256" alt="Oboe Helper dashboard showing the Newton helper address, activity and update checks"></a>
  <a href="docs/helper-tray.png"><img src="docs/helper-tray.png" width="472" alt="Oboe Helper's green O and its menu in the Windows system tray"></a>
</p>

*Double-click the green O in the Windows system tray to open the dashboard, or right-click it for the menu.*

Oboe Helper handles the connection to the website and divides longer articles into sections that fit in the Newton's memory. The Newton itself lays out the text and handles the links, forms and scrolling. On pages where Oboe finds the site's navigation links, **Site menu** keeps them within reach as you read. If you'd like to see the original layout, **Page preview** displays a snapshot of the page as it appears in Chromium on the PC.

With the helper, we could browse most of the modern sites we tried, although pages that rely on JavaScript can be incomplete. The Newton connects to the helper over HTTP, and the helper generally connects to the website over HTTPS.

## Getting started

You'll need a networked MessagePad 2100 or Einstein with 4 MiB of RAM, Newton OS 2.1, Newton Internet Enabler and [NHttpLib 3.5](https://40hz.org/Pages/newton/packages/nhttplib/). Install [**Oboe.pkg**](https://github.com/Kcspaceman/oboe/releases/latest/download/Oboe.pkg) with your usual Newton package installer and open Oboe in Extras.

The [setup guide](https://kcspaceman.github.io/oboe/setup.html) covers connecting Oboe to the [Windows helper](https://github.com/Kcspaceman/oboe/releases/latest/download/Oboe-helper-Windows.zip) and installing packages from In Box. You can also [run the helper with Python](helper/Quickstart.md).

## About Oboe

Work on Oboe began in April 2026. The author, a hobbyist programmer for 20 years, designed the browser and tested it on a MessagePad 2100. Sol 6.1, Sol 6.2 and Astra 6.3 wrote most of the code and helped debug and test it.

Development used [Codex](https://openai.com/codex/), [tntk](https://github.com/ekoeppen/tntk) to compile NewtonScript and Einstein for repeatable tests and screenshots. The helper uses Pillow for pictures and, optionally, Playwright and Chromium for previews.

🎵 You can [listen to Oboe's startup tune](https://kcspaceman.github.io/oboe/#tune) or play it again on the Newton by tapping the illustration on the welcome screen.

[Help](SUPPORT.md) · [Privacy](PRIVACY.md) · [Home network notes](SECURITY.md) · [Build notes](BUILD.md) · [Contributing](CONTRIBUTING.md) · [Changes](CHANGELOG.md) · [GPLv3](LICENSE) · [Credits](NOTICES.md)
