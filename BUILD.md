# Building Oboe on Windows x64

If you just want to run the helper, skip the Newton tools and go straight to the [Python instructions](helper/Quickstart.md).

## A note about the compiler

The 1.0 build uses local Windows versions of [tntk](https://github.com/ekoeppen/tntk) and [NEWT0](https://github.com/ekoeppen/NEWT0) with changes for NewtonScript compilation and packaging. Those changes aren't in this repository. The steps below assume you already have a compatible compiler. We haven't reproduced 1.0 with the stock upstream tools.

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

The build produces `newton/tntk/Oboe.pkg`, which you can [install on a MessagePad 2100 or in Einstein](https://kcspaceman.github.io/oboe/setup.html).

## Compare your build with 1.0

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

For the portable Windows tray version, build the Newton package first. You'll need the .NET Framework x64 C# compiler. The packaging script downloads the [64-bit Python 3.14.11 embeddable distribution](https://www.python.org/downloads/release/python-31411/) from Python.org, checks its SHA-256 hash and installs the Windows dependencies into a temporary folder.

```powershell
.\.venv\Scripts\python.exe tooling/scripts/package_windows.py
```

Both archives go in `tooling/runs`. Their contents depend on your local runtime. Check the [third-party notices](NOTICES.md) before sharing a build.

## Testing the build

You can check direct HTTP by opening **The first website** with the helper stopped. To test HTTPS, start the helper, choose **Auto** and follow a link from a Wikipedia article. Check that Back returns you to the same place in the article and that a bookmark you save is still there after closing and reopening Oboe.
