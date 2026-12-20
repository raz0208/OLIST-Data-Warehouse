"""Run all project scripts in order: python src/run.py"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Scripts to run, in order (paths relative to the project root)
STEPS = [
    "dataset.py",
    "src/etl.py",
]

for step in STEPS:
    print(f"=== Running {step} ===", flush=True)
    result = subprocess.run([sys.executable, str(ROOT / step)], cwd=ROOT)
    if result.returncode != 0:
        sys.exit(f"{step} failed (exit code {result.returncode})")

print("All steps finished.")
