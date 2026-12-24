"""Build a x64 portable helper using the active Windows helper venv."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED

import oboe_updates
from helper_state import VERSION
from package_helper import package, ROOT


def build():
    if sys.platform != "win32" or sys.maxsize < 2**32 or sys.version_info[:2] != (3, 12):
        raise RuntimeError("Build with the Windows x64 Python 3.12 helper environment")
    base = Path(sys.base_prefix)
    site = Path(sys.prefix)/"Lib/site-packages"
    compiler = Path(os.environ["WINDIR"])/"Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    target = ROOT/"tooling/runs/Oboe-helper-Windows.zip"
    manifest = json.loads((ROOT/"newton/tntk/generated/manifest.json").read_text())
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        metadata = folder/"Version.cs"
        metadata.write_text(f'[assembly: System.Reflection.AssemblyVersion("{VERSION}.0")]\n'
                            f'[assembly: System.Reflection.AssemblyInformationalVersion("{VERSION}")]\n',
                            encoding="ascii")
        exe = folder/"Oboe Helper.exe"
        subprocess.run([str(compiler), "/nologo", "/target:winexe", "/platform:x64",
                        "/optimize+", "/out:"+str(exe), str(metadata), str(ROOT/"helper/Tray.cs")], check=True)
        listener = folder/"runtime"/"Oboe Helper.exe"
        listener.parent.mkdir()
        subprocess.run([str(compiler), "/nologo", "/target:exe", "/platform:x64",
                        "/optimize+", "/out:"+str(listener), str(metadata), str(ROOT/"helper/Server.cs")], check=True)
        oboe_updates.publish(folder, manifest, Path(manifest["package"]).read_bytes())
        source = package(folder)
        with ZipFile(source["file"]) as src, ZipFile(target, "w", ZIP_DEFLATED) as out:
            for name in src.namelist():
                out.writestr(name, src.read(name))
            out.write(exe, "Oboe-helper/"+exe.name)
            runtime = "Oboe-helper/runtime/"
            out.write(listener, runtime+listener.name)
            out.writestr(runtime+"python312._pth", "Lib\nDLLs\n.\nLib/site-packages\n../tooling/scripts\n")
            for name in ("LICENSE.txt","python.exe","python312.dll","python3.dll","vcruntime140.dll","vcruntime140_1.dll"):
                out.write(base/name, runtime+name)
            def include(path, root, prefix):
                for file in ([path] if path.is_file() else path.rglob("*")):
                    rel = file.relative_to(root)
                    if set(rel.parts) & {"__pycache__", "test", "tests", "idlelib", "tkinter", "ensurepip", "turtledemo"}:
                        continue
                    if file.is_file() and file.suffix not in (".pyc",".pdb",".lib") and not file.name.startswith(("tcl86","tk86","_tkinter","_test")):
                        out.write(file, runtime+prefix+rel.as_posix())
            for path in (base/"Lib").iterdir():
                if path.name != "site-packages":
                    include(path, base, "")
            include(base/"DLLs", base, "")
            include(next(site.glob("_cffi_backend*.pyd")),site,"Lib/site-packages/")
            for name in ("cryptography","cffi","pycparser","PIL","playwright","greenlet","pyee","typing_extensions.py"):
                include(site/name,site,"Lib/site-packages/")
                dist = {"PIL":"pillow","typing_extensions.py":"typing_extensions"}.get(name,name)
                info, = site.glob(dist+"-*.dist-info")
                include(info,site,"Lib/site-packages/")
    print(target, target.stat().st_size, hashlib.sha256(target.read_bytes()).hexdigest())


if __name__ == "__main__":
    build()
