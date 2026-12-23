"""Compile a Newton project with explicit failure and stale-output handling."""
from __future__ import annotations

import argparse
import ctypes
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def compile_project(project: Path, timeout=60) -> Path:
    project = project.resolve()
    if hasattr(ctypes, 'windll'):
        ctypes.windll.kernel32.SetErrorMode(3)
    exe = ROOT/'tooling/vendor/tntk/build-windows/tntk.exe'
    pkg = project.with_suffix('.pkg')
    pkg.unlink(missing_ok=True)
    result = subprocess.run([str(exe), '-c', '-P', str(ROOT/'tooling/vendor/tntk/examples/native'), project.name],
                            cwd=project.parent, capture_output=True, timeout=timeout)
    log = result.stdout.decode(errors='replace') + result.stderr.decode(errors='replace')
    (project.parent/'build.log').write_text(log, encoding='utf-8')
    if result.returncode or not pkg.exists() or 'error' in log.lower() or 'exception' in log.lower():
        pkg.unlink(missing_ok=True)
        raise RuntimeError(log+'\nCompiler exit: '+str(result.returncode))
    return pkg


def compile_probe(project: Path) -> Path:
    directory = ROOT/'tooling/runs'/('compile-'+project.stem)
    directory.mkdir(parents=True, exist_ok=True)
    for suffix in ('.nprj', '.newt'):
        shutil.copyfile(project.with_suffix(suffix), directory/project.with_suffix(suffix).name)
    return compile_project(directory/project.name)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('project', type=Path, help='Probe with matching .nprj and .newt basenames')
    args = parser.parse_args()
    print(compile_probe(args.project))
