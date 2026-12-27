"""Build the portable helper with the official embedded CPython and clean wheels."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from urllib.request import urlopen
from zipfile import ZipFile, ZIP_DEFLATED

import oboe_updates
from helper_state import VERSION
from package_helper import package, ROOT


PYTHON_ZIP = "python-3.14.11-embed-amd64.zip"
PYTHON_SHA = "52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964"


def distribution():
    archive = ROOT/"tooling/runs"/PYTHON_ZIP
    archive.parent.mkdir(parents=True,exist_ok=True)
    if not archive.is_file():
        with urlopen("https://www.python.org/ftp/python/3.14.11/"+PYTHON_ZIP,timeout=90) as response:
            data = response.read(16*1024*1024)
        if hashlib.sha256(data).hexdigest()!=PYTHON_SHA:
            raise ValueError("Unexpected Python distribution")
        oboe_updates.atomic_write(archive,data)
    if hashlib.sha256(archive.read_bytes()).hexdigest()!=PYTHON_SHA:
        raise ValueError("Unexpected Python distribution")
    return archive


def build():
    if sys.platform!="win32" or sys.maxsize<2**32 or sys.version_info<(3,11):
        raise RuntimeError("Build on Windows x64 with Python 3.11 or later")
    embedded = distribution()
    compiler = Path(os.environ["WINDIR"])/"Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    target = ROOT/"tooling/runs/Oboe-helper-Windows.zip"
    manifest = json.loads((ROOT/"newton/tntk/generated/manifest.json").read_text())
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        site = folder/"site-packages"
        subprocess.run([sys.executable,"-m","pip","install","--isolated","--disable-pip-version-check",
                        "--only-binary=:all:","--no-compile","--target",str(site),
                        "--platform","win_amd64","--python-version","3.14","--implementation","cp",
                        "--abi","cp314","--abi","abi3","--index-url","https://pypi.org/simple",
                        "-r",str(ROOT/"requirements-preview.txt"),"cffi==2.1.1","pycparser==3.12",
                        "pyee==14.0.0","typing_extensions==4.16.0"],check=True)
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
            # Keep the interpreter isolated from the build machine and the user's PATH.
            with ZipFile(embedded) as python:
                for name in python.namelist():
                    if name!="python314._pth":
                        out.writestr(runtime+name,python.read(name))
            out.writestr(runtime+"python314._pth", "python314.zip\n.\nLib/site-packages\n../tooling/scripts\n")
            for file in sorted(site.rglob("*")):
                rel = file.relative_to(site)
                if rel.parts[0] in ("bin","Scripts","include") or set(rel.parts) & {"__pycache__","tests","test"}:
                    continue
                if file.is_file() and file.suffix not in (".pyc",".pdb",".lib"):
                    out.write(file, runtime+"Lib/site-packages/"+rel.as_posix())
    print(target, target.stat().st_size, hashlib.sha256(target.read_bytes()).hexdigest())


if __name__ == "__main__":
    build()
