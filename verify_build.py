"""Compare a rebuild with the release, allowing only the tntk timestamp to vary."""
import hashlib
import json
from pathlib import Path

def main():
    root = Path(__file__).resolve().parent
    expected = json.loads((root/'build-inputs.json').read_text())
    data = bytearray((root/'newton/tntk/Oboe.pkg').read_bytes())
    data[32:36] = bytes.fromhex(expected['timestampHex'])
    digest = hashlib.sha256(data).hexdigest()
    if digest != expected['sha256'] or digest != (root/'SHA256SUMS').read_text().split()[0]:
        raise SystemExit('Package differs beyond timestamp. Check compiler and platform hashes.')
    (root/'Oboe.pkg').write_bytes(data)
    print('Verified', digest)

if __name__ == '__main__':
    main()
