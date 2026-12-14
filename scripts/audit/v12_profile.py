"""Measure Windows host paging while a pinned backend check runs."""
import argparse
import ctypes as ct
import json
from pathlib import Path
import re
import subprocess
import sys
import time

import psutil


class CounterValue(ct.Structure):
    _fields_ = [('status', ct.c_uint32), ('value', ct.c_double)]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--label', required=True)
    args, rest = parser.parse_known_args()
    if not re.fullmatch('v12-[a-z0-9-]+', args.label):
        parser.error('Use a V12 evidence label')
    root = Path(__file__).resolve().parents[2]
    path = root/'docs/launch/evidence'/(args.label+'-host.jsonl')
    pdh = ct.WinDLL('pdh')
    query, counter = ct.c_void_p(), ct.c_void_p()
    if pdh.PdhOpenQueryW(None, 0, ct.byref(query)):
        raise RuntimeError('Cannot open Windows counter query')
    try:
        if pdh.PdhAddEnglishCounterW(query, r'\Memory\Pages Input/sec', 0, ct.byref(counter)):
            raise RuntimeError('Cannot read Windows paging rate')
        with path.open('x') as out:
            cmd = [sys.executable, str(root/'scripts/research/v6_runtime/run_container_checks.py'),
                   '--label', args.label, '--source-storage', 'native-volume', *rest]
            with subprocess.Popen(cmd, cwd=root) as process:
                while process.poll() is None:
                    value = CounterValue()
                    ok = not pdh.PdhCollectQueryData(query) and not pdh.PdhGetFormattedCounterValue(
                        counter, 0x200, None, ct.byref(value))
                    print(json.dumps(dict(epoch=time.time(), available=psutil.virtual_memory().available,
                        cpu_percent=psutil.cpu_percent(), pages_input_sec=value.value
                        if ok and value.status in (0, 1) else None)), file=out, flush=True)
                    try:
                        process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        continue
                return process.returncode
    finally:
        pdh.PdhCloseQuery(query)


if __name__ == '__main__':
    raise SystemExit(main())
