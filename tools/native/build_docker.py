#!/usr/bin/env python3
"""build_docker.py - tools/native/trufast.so for Linux / SteamOS (x86_64) built on any PC with Docker, by build.sh in a
throw-away container. SteamOS has no compiler, so a Steam Deck / Steam Machine gets its library from here.

usage:  python tools/native/build_docker.py [--image NAME]

  --image NAME  a local image (default debian:12; this script does not pull images). One with gcc is used without a
                network; without gcc the container installs gcc, libc6-dev and binutils with apt for itself
The output names the glibc versions the library asks for: nothing newer than the oldest system it has to run on (built
with glibc 2.36: 2.14 at most, so every SteamOS 3). Then the size, md5 and SHA-256 of the library.
"""
import argparse
import hashlib
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = ('set -e; command -v gcc > /dev/null || { apt-get update -qq; apt-get install -y -qq --no-install-recommends '
          'gcc libc6-dev binutils | tail -n 1; }; cp -r /src /build; CC=gcc sh /build/build.sh; cp /build/trufast.so /out/; '
          'gcc --version | head -n 1; ldd --version | head -n 1; '
          'objdump -T /out/trufast.so | grep -o "GLIBC_[0-9.]*" | sort -u -V | tr "\\n" " "')


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--image', default='debian:12')
    a = ap.parse_args()
    try:
        look = subprocess.run(['docker', 'run', '--rm', '--pull', 'never', '--network', 'none', '--entrypoint', 'sh', a.image,
                               '-c', 'command -v gcc'], capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired) as err:
        print('Docker does not run: %s' % err)
        return 2
    if look.returncode not in (0, 1, 127):
        print('the image %s cannot be used: %s' % (a.image, look.stderr.strip()[-300:]))
        return 2
    cmd = ['docker', 'run', '--rm', '--pull', 'never'] + (['--network', 'none'] if look.returncode == 0 else [])
    cmd += ['--entrypoint', 'sh', '--mount', 'type=bind,source=%s,target=/src,readonly' % HERE,
            '--mount', 'type=bind,source=%s,target=/out' % HERE, a.image, '-c', SCRIPT]
    code = subprocess.run(cmd, timeout=1200).returncode
    if code:
        print('the build in the container failed (exit %d)' % code)
        return code
    path = os.path.join(HERE, 'trufast.so')
    with open(path, 'rb') as fh:
        data = fh.read()
    print('\nbuilt %s  %d bytes  md5 %s  sha256 %s' % (path, len(data), hashlib.md5(data).hexdigest(), hashlib.sha256(data).hexdigest()))
    return 0


if __name__ == '__main__':
    sys.exit(main())
