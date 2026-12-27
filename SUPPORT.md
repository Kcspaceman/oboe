# Help with Oboe

For a first connection, try the [setup guide](https://kcspaceman.github.io/oboe/setup.html). The [FAQ](https://kcspaceman.github.io/oboe/faq.html) covers reading, missing pictures and keyboard shortcuts. If HTTP works but Wikipedia doesn't, start with the [helper guide](helper/Quickstart.md).

## Please keep your installed copy on a MessagePad 2100

Removing Oboe has caused a real MP2100 to hang and reboot. If **Put Away** says Oboe is already installed or refuses the new copy, leave the old one in place. Downloading a package to In Box doesn't replace the running app.

In **In Box → i → IC/VC Prefs → Packages**, leave **Old package** set to **Keep**. Changing it to **Delete automatically** can remove the old copy and affects other packages too. See [IC/VC package import](https://40hz.org/Pages/newton/packages/icvc/).

On the MessagePad, the first tap after removal sometimes made a sound but left the screen stuck. Waking the Newton then caused a reboot. There's no need to try to reproduce this.

In Einstein, we saw the same symptoms with beta 17.2 and RC1 when another extension held on to Oboe's backlight code. RC2 handles the backlight differently and passed that test. We still need to confirm the fix on hardware.

## Found a page that looks odd?

[A short note on GitHub](https://github.com/Kcspaceman/oboe/issues) is welcome. A public link, what you saw, and whether you used the Newton alone or with the helper are a good start. For connection problems, the model, network card, software versions and any error number help too. Leave personal details and local addresses out of screenshots.
