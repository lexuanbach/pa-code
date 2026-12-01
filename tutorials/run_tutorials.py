#!/usr/bin/env python3
"""Run the supplied tool tutorials; preserve commands, outputs, and scope."""
import datetime
import json
from pathlib import Path
import platform
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / 'build' / 'tutorials'
BUILD.mkdir(parents=True, exist_ok=True)
records = []


def run(args, expected=None):
    completed = subprocess.run(args, cwd=ROOT, text=True, capture_output=True,
                               timeout=60)
    row = {'command': args, 'returncode': completed.returncode,
           'stdout': completed.stdout, 'stderr': completed.stderr}
    records.append(row)
    if expected is not None and completed.returncode != expected:
        raise AssertionError(f'Unexpected return code: {args}')
    return completed


def main():
    run(['clang', '--version'], 0)
    for name in ('bad', 'fixed'):
        result = run(['clang', '--analyze', '-Xanalyzer', '-analyzer-output=text',
                      f'tutorials/clang/null_{name}.c'], 0)
        detected = 'Dereference of null pointer' in result.stderr
        assert detected == (name == 'bad'), result.stderr
    for name in ('bad', 'fixed'):
        target = f'build/tutorials/bounds_{name}'
        run(['clang', '-O1', '-g', '-fsanitize=address',
             '-fno-omit-frame-pointer', f'tutorials/asan/bounds_{name}.c',
             '-o', target], 0)
        clean = run([target, '3'], 0)
        assert 'ERROR: AddressSanitizer' not in clean.stderr
        outside = run([target, '4'])
        if name == 'bad':
            assert outside.returncode != 0
            assert 'heap-buffer-overflow' in outside.stderr
        else:
            assert outside.returncode == 1
            assert 'ERROR: AddressSanitizer' not in outside.stderr
    z3_result = run([sys.executable, 'tutorials/z3/reservation.py'], 0)
    cases = json.loads(z3_result.stdout)
    assert cases[0]['query_result'] == 'unsat'
    assert cases[1]['query_result'] == 'sat' and cases[1]['replayed_failure']


try:
    main()
finally:
    artifact = {'time_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
                'platform': platform.platform(), 'python': sys.version,
                'scope': 'Supplied examples only; no general tool-completeness or benchmark claim.',
                'runs': records}
    dest = ROOT / 'tutorials/results/tool-runs.json'
    dest.write_text(json.dumps(artifact, indent=2) + '\n')
print(f'Validated {len(records)} tutorial commands; transcript: tutorials/results/tool-runs.json')
