# Oboe

A web reader for Newton OS 2.1 on the 4 MiB MessagePad 2100 and Einstein. Browse plain HTTP directly, follow links with a pen and save bookmarks. The optional local helper fetches HTTPS and prepares long articles and pictures for the Newton.

[Setup](https://kcspaceman.github.io/oboe/setup.html) · [Build from source](BUILD.md) · [Helper guide](helper/Quickstart.md) · [Changes](CHANGELOG.md)

![Oboe Home](docs/home.png) ![Reading in Oboe](docs/reading.png)

## Try it

1. Back up your Newton. Build Oboe.pkg or check [Releases](https://github.com/Kcspaceman/oboe/releases) for a tested binary. Install with a Newton package installer.
2. Tap **The first website** on Home. This checks direct HTTP independently.
3. For HTTPS start the helper on your trusted LAN. Set its dashboard address in Preferences, choose Auto and open Wikipedia. The Newton link is unencrypted. Keep passwords and private data out of Oboe.

Tap the page title for timing and an optional preview. Hold Back or Forward for history. Press Page Down at the end of an article section to continue. [Watch the demo](docs/demo.gif).

Some sites block automated retrieval. Expect partial pages, limited GIFs and simple GET forms. Full JavaScript interaction, CSS rendering, secure login and streaming are outside scope. MP2000 is untested.

## Project

The NewtonScript modules live in newton/tntk. The Python helper and its dashboard live in tooling/scripts. The Windows tray host lives in helper. The static site is in docs.

[Privacy](PRIVACY.md) · [Security](SECURITY.md) · [Support](SUPPORT.md) · [Contributing](CONTRIBUTING.md) · [GPLv3](LICENSE) · [Dependencies](NOTICES.md)
