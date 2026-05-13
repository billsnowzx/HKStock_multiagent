"""One-shot end-to-end refresh: pulls data, builds processed tables, renders charts and narratives."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"

STEPS = [
    "fetch_price_data.py",
    "fetch_snapshot_metrics.py",
    "export_income_trends.py",
    "build_charts.py",
    "render_narratives.py",
]


def main() -> int:
    for step in STEPS:
        print(f"\n=== Running {step} ===", flush=True)
        result = subprocess.run([sys.executable, str(SCRIPTS / step)], cwd=str(ROOT))
        if result.returncode != 0:
            print(f"\nStep {step} failed with exit code {result.returncode}. Aborting refresh.", flush=True)
            return result.returncode
    print("\nRefresh complete.", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
