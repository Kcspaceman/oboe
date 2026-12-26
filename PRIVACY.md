# Privacy

Oboe stores preferences, bookmarks and cached pages on the Newton. Packages you download stay in In Box until you handle them. Treat backups as browsing data.

## Finding a helper

When you first open Oboe in Auto mode without a helper address, it sends a short discovery request on the local network. Nearby helpers can reply with their addresses. The request contains no page or bookmark information. Compare the address with your computer before choosing it.

## Who sees a page request?

Direct HTTP sends the address and content across the network in clear text. With Oboe Helper, your computer receives the address and search terms and requests the page for you. For HTTPS addresses, the helper automatically encrypts its connection to the website. The link between the Newton and the helper remains unencrypted. Run the helper only on a trusted network, such as your home network, because anyone who can reach it can use it.

A preview can load third-party resources in Chromium. The helper dashboard shows recent client addresses, versions and request counts. Quit the helper to discard its in-memory reading sessions. Review diagnostics before sharing them.

## Who handles updates?

The Newton asks your local helper for an update. By default the helper checks a local package. With the project's signed update feed enabled, the helper contacts GitHub for releases published by Kcspaceman in [Kcspaceman/oboe](https://github.com/Kcspaceman/oboe/releases). GitHub receives the computer's IP address and request details. Browsing history is not part of the update request.

Automatic checks are off by default. If you enable them, the helper checks every three days while running. It saves your choice, the last check time and the versions already announced in the helper folder. The Windows tray can show version numbers in a notification.

GitHub also hosts the project website. The site adds no analytics scripts.
