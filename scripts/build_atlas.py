"""Capture and verify only the three public bundled Loadline experiments."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "web" / "atlas" / "data"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    records = []
    for name in ("night", "pools", "robust"):
        fixture = ROOT / "fixtures" / (name + ".json")
        receipt_path = OUT / (name + ".receipt.json")
        result = subprocess.run([str(ROOT / "bin/loadline"), "solve", str(fixture)], cwd=ROOT, capture_output=True, check=True, timeout=90)
        receipt_path.write_bytes(result.stdout)
        replay = subprocess.run([str(ROOT / "bin/loadline"), "verify", str(fixture), str(receipt_path)], cwd=ROOT, capture_output=True, check=True, timeout=30)
        receipt = json.loads(result.stdout)
        verified = json.loads(replay.stdout)
        if not verified.get("witness_verified") or receipt["result"]["status"] != "optimal":
            raise ValueError("Native optimum and independent replay required")
        shutil.copyfile(fixture, OUT / (name + ".input.json"))
        records.append(dict(id=name, input=json.loads(fixture.read_bytes()), receipt=receipt, verified=verified,
                            file_sha256=hashlib.sha256(result.stdout).hexdigest()))
    (OUT / "atlas.json").write_text(json.dumps(records, indent=2) + "\n")
    print("Three pinned native optima and feasibility receipts verified.")


if __name__ == "__main__":
    sys.exit(main())
