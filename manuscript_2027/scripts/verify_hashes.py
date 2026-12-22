"""Check the packaged and repository checksum manifests."""
import hashlib
import json
from pathlib import Path

package = Path(__file__).resolve().parents[1]
repo = package.parent
for root, manifest in ((package, package / "SHA256SUMS.json"), (repo, repo / "docs/SHA256SUMS.json")):
    entries = json.loads(manifest.read_text(encoding="utf8"))
    for name, expected in entries.items():
        path = root / name
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise SystemExit("Checksum mismatch: " + name)
    print(f"PASS: {len(entries)} checksums in {manifest.name}")
