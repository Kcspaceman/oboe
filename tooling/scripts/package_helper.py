"""Make a portable source bundle, without emulator state or browser binaries."""
import hashlib
import json
from pathlib import Path
import zipfile
import oboe_updates
from helper_state import VERSION

ROOT = Path(__file__).resolve().parents[2]


def package(updates_dir=None):
    names = ['serve_oboe_helper.py','fetch_document.py','reduce_fixture.py','wire_v2.py',
             'export_newton_wire.py','oboe_limits.py','oboe_updates.py','update_alerts.py','release_feed.py','network_policy.py','helper_state.py','helper_discovery.py','helper_user_agent.py',
             'browser_reader.py','browser_reader_worker.py','preview_renderer.py','preview_worker.py','reader_document.py','helper_images.py','helper_dashboard.html']
    files = [ROOT/'tooling/scripts'/name for name in names]
    files += [ROOT/'requirements-helper.txt', ROOT/'requirements-preview.txt', ROOT/'helper/Quickstart.md']
    files += sorted((ROOT/'helper/assets').glob('*.png'))
    destination = ROOT/'tooling/runs/Oboe-helper.zip'
    destination.parent.mkdir(parents=True, exist_ok=True)
    release_files = {}
    if updates_dir and (updates_dir/oboe_updates.LATEST).is_file():
        record = oboe_updates.load(updates_dir, oboe_updates.LATEST)
        stem = f"Oboe-update-{record['releaseNumber']}"
        if record != oboe_updates.load(updates_dir, stem+'.json'):
            raise ValueError('Latest release differs from its pinned record')
        manifest = (json.dumps(record, indent=2)+'\n').encode()
        release_files = {oboe_updates.LATEST:manifest, stem+'.json':manifest,
                         stem+'.pkg':oboe_updates.verified_package(updates_dir, record)}
    with zipfile.ZipFile(destination, 'w', zipfile.ZIP_DEFLATED) as archive:
        notices = ROOT if (ROOT/'NOTICES.md').is_file() else ROOT/'docs/public'
        for name in ('LICENSE','NOTICES.md'):
            archive.write(notices/name, 'Oboe-helper/'+name)
        for path in files:
            archive.write(path, 'Oboe-helper/'+('README.md' if path.name=='Quickstart.md' else path.relative_to(ROOT).as_posix()))
        for name, body in release_files.items():
            archive.writestr('Oboe-helper/releases/'+name, body)
    report = dict(version=VERSION,file=str(destination), bytes=destination.stat().st_size,
                  sha256=hashlib.sha256(destination.read_bytes()).hexdigest(),
                  files=['LICENSE','NOTICES.md']+['README.md' if p.name=='Quickstart.md' else p.relative_to(ROOT).as_posix() for p in files]+['releases/'+name for name in release_files])
    destination.with_suffix('.json').write_text(json.dumps(report,indent=2))
    print(json.dumps(report))
    return report


if __name__ == '__main__':
    package()
