import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
DATA = json.loads((ROOT / "fixtures/night.json").read_text())


class InstanceTests(unittest.TestCase):
    def test_duplicate_fields_wrong_types_and_shape(self):
        from instance import parse_instance, validate
        for text in ('{"n":1,"n":2}', '{"n":NaN}', '{"n":true}', '[]'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_instance(text)
        for patch in ({"n": True}, {"cpu": [1.] * 4}, {"duration": [1]}, {"unknown": 1},
                      {"edges": 2, "predecessor": [1, 1], "successor": [2, 2]},
                      {"deadline": [1, 9, 9, 9]}, {"power_capacity": [-1]*8},
                      {"release": [0, 1, 2, 1]}, {"successor": [5, 4]}):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                validate(DATA | patch)
        self.assertEqual(validate(DATA), DATA)

    def test_utf8_input_bounds_and_nonregular_paths(self):
        from instance import read_instance, MAX_BYTES
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "instance.json"
            path.write_bytes(b"{}" + b" " * MAX_BYTES)
            with self.assertRaises(ValueError):
                read_instance(path)
            path.write_bytes(b"\xff")
            with self.assertRaises(ValueError):
                read_instance(path)
            path.write_text(json.dumps(DATA))
            self.assertEqual(read_instance(path), DATA)
            if hasattr(os, "mkfifo"):
                fifo = Path(root) / "fifo"
                os.mkfifo(fifo)
                q = subprocess.run([sys.executable, "-c",
                    "from instance import read_instance; import sys\ntry: read_instance(sys.argv[1])\nexcept ValueError: sys.exit(0)\nsys.exit(2)", str(fifo)], cwd=ROOT/"scripts", timeout=2)
                self.assertEqual(q.returncode, 0)

    def test_objective_preflight_and_horizon_bound(self):
        from instance import validate
        horizon=96
        data=dict(n=1,horizon=horizon,edges=0,duration=[1],release=[1],deadline=[97],
                  cpu=[1],memory=[1],power=[1],cpu_capacity=[1000]*horizon,
                  memory_capacity=[1000]*horizon,power_capacity=[1000]*horizon,
                  tariff=[1000]*horizon,predecessor=[],successor=[])
        with self.assertRaisesRegex(ValueError, "objective"):
            validate(data)
        self.assertEqual(validate(data | {"tariff": [0]*horizon})["horizon"], horizon)
