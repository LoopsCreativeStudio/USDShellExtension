# USD Shell Extension - Copyright (C) 2025 Loops Creative Studio
# Licensed under the MIT License. See LICENSE.txt for details.
#
# Upgrades the deprecated crate files (older than 0.8.0) used by a stage,
# payloads included, with the OpenUSD usdupdatecrate tool. The files are
# listed and the user confirms before anything is written; usdupdatecrate
# replaces each file atomically and leaves it untouched on failure.
# argv layout: [script.py, usdupdatecrate, file.usd]

import os
import subprocess
import sys
import tempfile

import UsdCrateCheck

UsdCrateCheck.silence_crate_warnings()
os.environ.pop('PXR_PLUGINPATH_NAME', None)


def main():
    if len(sys.argv) < 3:
        print("Usage: UsdUpdateCrate.py <usdupdatecrate> <usd_file>")
        return 1

    usdupdatecrate_path, usd_path = sys.argv[1], sys.argv[2]

    print("USD Update Crate Version")
    print("=" * 72)
    print("File: %s" % usd_path)
    print()

    # Every layer of the stage, then only the deprecated crate files.
    deprecated = UsdCrateCheck.find_deprecated_crate_files(UsdCrateCheck.collect_layer_paths(usd_path))
    if not deprecated:
        print("All crate layers are up to date: nothing to do.")
        return 0

    print("%d deprecated crate file(s):" % len(deprecated))
    for file_path, version in deprecated:
        print("  %s  (version %d.%d.%d)" % ((file_path,) + version))
    print()

    # The files are rewritten in place: ask first.
    print("Update these files in place to the current crate version? [y/N] ", end='', flush=True)
    answer = sys.stdin.readline().strip().lower()
    if answer not in ('y', 'yes'):
        print("Nothing was changed.")
        return 0

    # usdupdatecrate reads its candidates from a work list, one path per line.
    work_list_file = tempfile.NamedTemporaryFile('w', suffix='.txt', delete=False, encoding='utf-8')
    try:
        with work_list_file:
            work_list_file.write('\n'.join(file_path for file_path, _ in deprecated) + '\n')
        print()
        return subprocess.call([sys.executable, usdupdatecrate_path,
                                '--fromWorkList', work_list_file.name, '--update'])
    finally:
        os.remove(work_list_file.name)


if __name__ == '__main__':
    sys.exit(main())
