"""Content fingerprints for report packaging, never part of abstract states."""
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ANALYZER_CODE = ('analyzer.py', 'frontend.py', 'interval_analyzer.py',
                 'intervals.py', 'pebble.py', 'provenance.py')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def fingerprint(names, directory=None):
    directory = ROOT / 'examples' if directory is None else Path(directory)
    return {name: digest((directory / name).read_bytes()) for name in sorted(names)}
