"""Read-only check for Invoke-TruConverter.ps1: Python version and whether each package of a requirements file imports.

usage: python -I tru_converter_imports.py <requirements.txt>
Prints one JSON line: {"python": "3.13.1", "executable": ..., "bits": 64, "packages": [{"name", "module", "ok",
"version", "error"}]}. Installs nothing, writes nothing. Kept free of newer syntax so an old Python still reports its
version instead of failing on a syntax error.
"""
import importlib
import json
import re
import struct
import sys

# distribution name (lower case) -> import name, where they differ
IMPORT_NAMES = {
    'pillow': 'PIL',
    'pyyaml': 'yaml',
    'opencv-python': 'cv2',
}


def read_requirements(path):
    names = []
    with open(path, 'r') as handle:
        for line in handle:
            text = line.split('#', 1)[0].strip()
            if not text or text.startswith('-'):
                continue
            name = re.split(r'[\s<>=!~;\[]', text, maxsplit=1)[0]
            if name:
                names.append(name)
    return names


def package_version(name, module):
    try:
        from importlib import metadata
        return metadata.version(name)
    except Exception:
        return str(getattr(module, '__version__', ''))


def check_package(name):
    module_name = IMPORT_NAMES.get(name.lower(), name)
    row = {'name': name, 'module': module_name, 'ok': False, 'version': '', 'error': ''}
    try:
        module = importlib.import_module(module_name)
    except Exception as error:
        row['error'] = '%s: %s' % (type(error).__name__, error)
        return row
    row['ok'] = True
    row['version'] = package_version(name, module)
    return row


def main(argv):
    result = {
        'python': '%d.%d.%d' % sys.version_info[:3],
        'executable': sys.executable,
        'bits': struct.calcsize('P') * 8,
        'packages': [],
        'error': '',
    }
    if len(argv) < 2:
        result['error'] = 'no requirements file given'
    else:
        try:
            result['packages'] = [check_package(name) for name in read_requirements(argv[1])]
        except Exception as error:
            result['error'] = '%s: %s' % (type(error).__name__, error)
    sys.stdout.write(json.dumps(result) + '\n')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
