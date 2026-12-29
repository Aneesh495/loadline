#!/usr/bin/env python3
"""Create a portable, deterministic source distribution without Git or runtime binaries."""
import argparse
import gzip
import io
from pathlib import Path
import tarfile
import tempfile
import os

ROOT = Path(__file__).resolve().parents[1]
# Explicit source-only directories and formats. Do not sweep up a checkout's
# untracked credentials, cached runtime, generated receipts, or VCS metadata.
# Fixed manifest intentionally excludes even untracked files with valid
# source extensions (e.g. private JSON ledger accidentally placed in fixtures).
MANIFEST = ('.github/workflows/native-atlas.yml', 'web/atlas/index.html', 'web/atlas/style.css', 'web/atlas/app.js', 'web/atlas/browser_test.py', 'scripts/build_atlas.py', '.github/workflows/native.yml', '.github/workflows/release.yml', 'release/preview.json', 'scripts/publish_preview.py', 'tests/test_release.py', '.gitignore', 'Makefile', 'README.md', 'bin/loadline', 'docs/architecture.md', 'docs/release-notes.md', 'fixtures/night.json', 'fixtures/pools.json', 'models/plan.mzn', 'models/pools.mzn', 'models/robust.mzn', 'models/robust_core.mzn', 'models/regret.mzn', 'models/frontier.mzn', 'models/capacity.mzn', 'models/overload.mzn', 'models/rolling.mzn', 'models/handover.mzn', 'models/robust_rolling.mzn', 'models/observed_prefix.mzn', 'models/stability.mzn', 'models/resolved_rolling.mzn', 'scripts/resolved_campaign.py', 'fixtures/resolved-campaign.json', 'fixtures/industrial-campaign.json', 'tests/test_scale_campaign.py', 'tests/test_resolved_campaign.py', 'scripts/stability_study.py', 'tests/test_stability.py', 'fixtures/stability.json', 'scripts/robust_rolling.py', 'tests/test_robust_rolling.py', 'fixtures/robust-rolling.json', 'scripts/rolling.py', 'scripts/rolling_campaign.py', 'tests/test_campaign.py', 'fixtures/campaign.json', 'tests/test_rolling.py', 'fixtures/rolling.json', 'scripts/overload_study.py', 'tests/test_overload.py', 'scripts/capacity_study.py', 'tests/test_capacity_study.py', 'scripts/frontier_study.py', 'tests/test_frontier.py', 'scripts/regret_study.py', 'tests/test_regret_study.py', 'scripts/robust_transport.py', 'tests/test_robust_plan.py', 'fixtures/robust.json', 'scripts/bootstrap.sh', 'scripts/instance.py', 'scripts/package_source.py', 'scripts/plan.py', 'scripts/pool_transport.py', 'scripts/sensitivity.py', 'scripts/transport.py', 'tests/test_cli.py', 'tests/test_instances.py', 'tests/test_oracle.py', 'tests/test_package.py', 'tests/test_plan.py', 'tests/test_pool_plan.py', 'tests/test_pool_transport.py', 'tests/test_sensitivity.py', 'tests/test_sensitivity_ties.py', 'tests/test_solver_transport.py')
EXECUTABLE = {"bin/loadline", "scripts/bootstrap.sh"}


def sources():
    for name in sorted(MANIFEST):
        path = ROOT / name
        if any(p.is_symlink() for p in (path, *path.parents) if p != ROOT and ROOT in p.parents):
            raise ValueError(f"Symlink in source distribution: {name}")
        if not path.is_file():
            raise ValueError(f"Missing regular source file: {name}")
        yield name, path.read_bytes()


def build(destination):
    # Capture all inputs before writing; reject invalid sources without leaving
    # a partial destination. USTAR metadata, member order and gzip header are fixed.
    members = list(sources())
    destination = destination.resolve()
    if ROOT == destination or (ROOT in destination.parents and destination.parent != ROOT / "dist"):
        raise ValueError("Use an external destination or the dist directory")
    destination.parent.mkdir(parents=True, exist_ok=True)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False) as raw:
            tmp = Path(raw.name)
            with gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0, compresslevel=9) as zipped:
                with tarfile.open(fileobj=zipped, mode="w", format=tarfile.USTAR_FORMAT) as tf:
                    for name, data in members:
                        info = tarfile.TarInfo("loadline/" + name)
                        info.size = len(data)
                        info.mode = 0o755 if name in EXECUTABLE else 0o644
                        tf.addfile(info, io.BytesIO(data))
        os.chmod(tmp, 0o644)
        os.replace(tmp, destination)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    try:
        build(args.destination)
    except (ValueError, OSError) as exc:
        parser.exit(2, f"Cannot package: {exc}\n")
