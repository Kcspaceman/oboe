# Build beta 17 on Windows x64

Use Python 3.12, Git, and a Windows build of [tntk](https://github.com/ekoeppen/tntk/tree/60d90fdbf57386c6b96a988318655d4c385bda85). Follow upstream instructions including recursive submodules, CMake and cDCL. Bring your own Newton 2.1 NTK platform file. No ROM is needed for compilation.

Place tntk.exe in tooling/vendor/tntk/build-windows and the platform file named Newton 2.1 in tooling/vendor/tntk/examples/native. Compare both SHA-256 values with build-inputs.json. From the project root run

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements-helper.txt
.venv\Scripts\python tooling/scripts/build_oboe.py --release --no-publish
.venv\Scripts\python verify_build.py
```

The local package is newton/tntk/Oboe.pkg. The compiler timestamps each package. The verifier creates a separate Oboe.pkg at the project root only after restoring the recorded four timestamp bytes in memory and matching SHA256SUMS. A different compiler may produce a usable local package with a different identity. Never substitute a mismatching build for a published release.

## Optional helper

Run the [source setup](helper/Quickstart.md) or use the same environment to run tooling/scripts/package_helper.py for a source ZIP. For a portable development build install requirements-preview.txt, then run tooling/scripts/package_windows.py after the local Newton build. This requires the .NET Framework x64 C# compiler and a standard Windows Python installation. Outputs go in tooling/runs. ZIP timestamps and runtime files vary by environment. Review third-party notices before redistribution.

## Smoke test

Open the HTTP example on Home with the helper stopped. Start the helper, load Wikipedia over HTTPS and follow a link. Try Back and Forward, close and reopen a saved bookmark. Record the version and device when reporting differences.
