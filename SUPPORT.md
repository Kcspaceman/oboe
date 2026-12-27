# Help with Oboe

The [setup guide](https://kcspaceman.github.io/oboe/setup.html) covers installing Oboe and connecting to a helper. The [FAQ](https://kcspaceman.github.io/oboe/faq.html) includes the Newton Keyboard shortcuts, reading preferences and picture formats.

## Checking the connection

- If you can't open any pages, select **Direct** in Preferences and try **The first website** on the welcome screen. This uses the Newton's own HTTP connection. If it doesn't open, check your network card and driver, Internet Setup and [NHttpLib 3.5](https://40hz.org/Pages/newton/packages/nhttplib/).
- If that page opens but Wikipedia doesn't, check that [Oboe Helper](helper/Quickstart.md) is running on the PC and that Oboe is set to **Auto**. Compare the address in Preferences with the **Newton helper address** on the dashboard, including the port number.
- If **Find Helper** comes up empty, try entering the address by hand. Some networks allow the Newton to contact the PC but block the request that Oboe uses to find it.
- If only one site gives you trouble, tap the page title to see **Page info**. An error number or the address of the particular page can help narrow it down.

## Getting in touch

If you [open an issue on GitHub](https://github.com/Kcspaceman/oboe/issues), please mention which Newton or Einstein setup you're using, your Oboe version and whether you're connecting through the helper. For a page that doesn't display as you expected, a public link and a description of what you saw are particularly helpful. Leave personal information and local network addresses out of screenshots.
