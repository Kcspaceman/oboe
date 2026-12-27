# What stays where?

## On your Newton

Bookmarks and preferences stay on the Newton. Oboe also keeps a temporary copy of recent pages so Back can take you straight to where you were reading. Closing Oboe clears that session, including any ink on the pages. Downloaded packages stay in In Box until you deal with them. A Newton backup may contain browsing data.

## On your network

The first time you open Oboe in Auto mode without a helper address, it sends a short request asking nearby helpers to identify themselves. The request contains no page or bookmark information. Match the reply to the address on your computer before choosing it.

Direct HTTP sends the address and page in plain text. When you use the helper, your computer sees the address and any search terms. HTTPS protects the connection from that computer to the website. The Newton's end is still plain HTTP. See [Oboe on a home network](SECURITY.md).

## On the helper computer

The dashboard shows recent device addresses, versions and request counts. Under **Connection help & diagnostics**, **Clear browsing caches** removes temporary sections, pictures, previews and recent device records. You can also quit the helper. Review any diagnostics before sharing them.

A page preview opens the site in Chromium on the computer. It may load pictures, scripts and other resources from third parties.

## On GitHub

GitHub hosts the source and setup pages. The site adds no analytics scripts.

There is no public update feed yet. The Newton asks your helper for updates. A local check looks for a package on that computer. If you configure a signed GitHub feed, GitHub receives the computer's IP address and request details. The update request doesn't include browsing history.

Automatic checks are off by default. If you opt in, the helper checks every three days while running. It saves your choice, the last check time and the versions already announced in its folder. Windows notifications can show those version numbers.
