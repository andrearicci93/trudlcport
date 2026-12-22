#!/usr/bin/env python3
"""GOG tru.exe -> the Steamless output of the Steam exe (md5 56d1ce2d...), a build step of the installer.

A thin wrapper around gog_to_steamless() of scripts/install_dlc.py (it zeroes the DOS-stub area 0x40..0xFF and the
last 16 bytes of .text, file 0x43DFF0), so the installer can run it as a step of its own and keep the result in its
work folder. The result counts only with the md5 of the Steamless output. Never writes the input.

usage: python tru_converter_gog_exe.py GOG_TRU.exe OUT.exe
exit 0 = written and its md5 checked; 1 = not the GOG exe or a wrong result (nothing written); 2 = usage
"""
import hashlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))       # installer/windows -> repository root
sys.path.insert(0, os.path.join(REPO, 'scripts'))   # where install_dlc.py is
import install_dlc  # noqa: E402

STEAMLESS_MD5 = '56d1ce2dffa62f16354063da2df44d5a'


def main(argv):
    if len(argv) != 3:
        print(__doc__)
        return 2
    source, target = argv[1], argv[2]
    if os.path.abspath(source) == os.path.abspath(target):
        print('refused: OUT.exe must not be the input file')
        return 2
    with open(source, 'rb') as handle:
        data = handle.read()
    result = install_dlc.gog_to_steamless(data)
    if result is None:
        print('not the GOG tru.exe: md5 %s, expected %s' % (hashlib.md5(data).hexdigest(), install_dlc.GOG_EXE_MD5))
        return 1
    if hashlib.md5(result).hexdigest() != STEAMLESS_MD5:
        print('result md5 %s, expected %s: nothing written' % (hashlib.md5(result).hexdigest(), STEAMLESS_MD5))
        return 1
    with open(target, 'wb') as handle:
        handle.write(result)
    print('written %s (md5 %s)' % (target, STEAMLESS_MD5))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
