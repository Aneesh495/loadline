"""Deterministic source archive and relocatable CLI verification."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))


class PackageTests(unittest.TestCase):
    def test_all_standard_test_modules_are_in_source_manifest(self):
        from package_source import MANIFEST
        expected={p.relative_to(ROOT).as_posix() for p in (ROOT/"tests").glob("test_*.py")}
        self.assertEqual(expected,{p for p in MANIFEST if p.startswith("tests/test_") and p.endswith(".py")})
        self.assertIn("tests/test_sensitivity_ties.py",MANIFEST)

    def test_archive_from_fixed_manifest_is_deterministic(self):
        from package_source import build,MANIFEST
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            a,b=root/"a.tgz",root/"b.tgz"
            build(a);build(b)
            self.assertEqual(a.read_bytes(),b.read_bytes())
            with tarfile.open(a) as archive:
                self.assertEqual(archive.getnames(),["loadline/"+x for x in sorted(MANIFEST)])
                self.assertTrue(all(m.isfile() and m.mtime==0 and not m.uid and not m.gid for m in archive))
                archive.extractall(root,filter="data")
            install=root/"loadline"
            launcher=root/"linked"
            launcher.symlink_to(install/"bin/loadline")
            result=subprocess.run([str(launcher),"solve",str(install/"fixtures/night.json")],
                 cwd="/tmp",env=os.environ.copy(),capture_output=True,text=True,timeout=15)
            self.assertEqual(result.returncode,0,result.stderr)
            receipt=root/"receipt.json"; receipt.write_text(result.stdout)
            verified=subprocess.run([str(launcher),"verify",str(install/"fixtures/night.json"),str(receipt)],
                 cwd="/tmp",capture_output=True,text=True,timeout=15)
            self.assertEqual(verified.returncode,0,verified.stderr)
            self.assertTrue(json.loads(verified.stdout)["witness_verified"])
