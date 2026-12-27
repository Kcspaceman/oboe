# Building Oboe on Windows x64

If you just want to run the helper, skip the Newton tools and go straight to the [Python instructions](helper/Quickstart.md).

## A note about the compiler

The RC2 build uses local Windows versions of [tntk](https://github.com/ekoeppen/tntk) and [NEWT0](https://github.com/ekoeppen/NEWT0) with changes for NewtonScript compilation and packaging. Those changes aren't in this repository. The steps below assume you already have a compatible compiler. We haven't reproduced RC2 with the stock upstream tools.

You'll also need Python 3.12 and your own **Newton 2.1** platform file from the Newton Toolkit. You can build without a ROM.

## Make Oboe.pkg

From the top of the Oboe source tree, arrange these two files as follows.

| File | Where it goes |
| --- | --- |
| Windows compiler | `tooling/vendor/tntk/build-windows/tntk.exe` |
| NTK platform file | `tooling/vendor/tntk/examples/native/Newton 2.1` |

In PowerShell, run

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-helper.txt
.\.venv\Scripts\python.exe tooling/scripts/build_oboe.py --release --no-publish
```

Your package is in `newton/tntk/Oboe.pkg`. For a first run, try [setting up Oboe](https://kcspaceman.github.io/oboe/setup.html) on a fresh Einstein installation with 4 MiB of RAM. Keep any [existing copy on a MessagePad](SUPPORT.md) in place.

## Compare your build with RC2

[build-inputs.json](build-inputs.json) lists the SHA-256 hashes of the compiler, platform file and Newton package used here. A different compiler can change the result. To check your copy, run

```powershell
.\.venv\Scripts\python.exe verify_build.py
```

The compiler puts a timestamp in every package. The verifier restores the recorded four timestamp bytes in memory and checks the result against [SHA256SUMS](SHA256SUMS). If it matches, the verifier writes a separate `Oboe.pkg` at the top of the tree. It leaves your original build alone.

## Optional helper archives

For the Python helper ZIP, use the same environment and run

```powershell
.\.venv\Scripts\python.exe tooling/scripts/package_helper.py
```

For the portable Windows tray version, build the Newton package first. You'll need a standard 64-bit Windows Python 3.12 installation and the .NET Framework x64 C# compiler.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-preview.txt
.\.venv\Scripts\python.exe tooling/scripts/package_windows.py
```

Both archives go in `tooling/runs`. Their contents depend on your local runtime. Check the [third-party notices](NOTICES.md) before sharing a build.

## Give it a spin

With the helper stopped, open **The first website** on the Newton. Start the helper, choose **Auto**, look something up on Wikipedia and follow a link. Try Back and Forward, save a bookmark, then close Oboe and see if you can find your way back.
