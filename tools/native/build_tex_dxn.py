#!/usr/bin/env python3
"""build_tex_dxn.py - build tools/native/tex_dxn.c, the native DXN -> DXT5 encoder of tex_convert.py.

usage:  python tools/native/build_tex_dxn.py [--windows] [--linux] [--docker] [--macos] [--out DIR] [--test]

  --windows  tex_dxn.dll with MSVC (vcvars64.bat of the newest Visual Studio with the C++ tools, found by vswhere,
             /Brepro: no time stamp, the same compiler gives the same bytes); the default on Windows
  --linux    tex_dxn.so (x86_64) with the gcc / cc on PATH; the default on Linux. On Windows (or with --docker) the .so
             is built in a throw-away Docker container (--rm) of the local image debian:12 (gcc from apt inside the
             container only; glibc 2.36 builds that need nothing newer than GLIBC_2.2.5, so they load on SteamOS too)
  --macos    tex_dxn.dylib (universal x86_64 + arm64) with clang (Xcode command line tools: xcode-select --install);
             the default on macOS. Elsewhere the clang command is printed and nothing is built
  --out DIR  where the library goes (default: tools/, next to tools/tex_convert.py; scripts/tex_convert.py looks in
             ../tools too; git-ignored)
  --test     after each build run tools/native/test_tex_dxn.py on it, with a second build of TEX_DXN_ABI=2 for the
             fallback case (Docker: inside the same container, with python3-numpy from apt)

The helpers (vswhere, run, describe) are those of build_mul_beam.py. Intermediate files (.obj, .exp, .lib, the ABI-2
test build) stay in a temporary folder. For every library built the script prints its path, size, md5 and SHA-256.
Without a compiler it says so and exits 2; tex_convert.py then encodes with numpy (same bytes, slower).
"""
import argparse
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import build_mul_beam as B  # noqa: E402

SRC = os.path.join(HERE, 'tex_dxn.c')
TEST = os.path.join(HERE, 'test_tex_dxn.py')
CFLAGS_GCC = ['-O2', '-fPIC', '-shared', '-Wall', '-Wextra', '-std=c99']
CFLAGS_MAC = ['-O2', '-fPIC', '-dynamiclib', '-Wall', '-Wextra', '-std=c99', '-arch', 'x86_64', '-arch', 'arm64',
              '-mmacosx-version-min=10.13']
ABI2 = '-DTEX_DXN_ABI=2'


def run_test(lib, wrong_abi):
    """test_tex_dxn.py with this Python on the library just built; returns the exit code"""
    code, _ = B.run([sys.executable, '-B', TEST, '--lib', lib, '--wrong-abi-lib', wrong_abi], timeout=600)
    print('test_tex_dxn on %s: exit %d' % (lib, code), flush=True)
    return code


def build_windows(out_dir, test):
    """tex_dxn.dll with MSVC; returns the exit code"""
    bat = B.vcvars()
    if bat is None:
        print('no MSVC found (vswhere / vcvars64.bat): install the Visual Studio C++ build tools or use the numpy path')
        return 2
    work = tempfile.mkdtemp(prefix='tex_dxn_build_')
    try:
        shutil.copy2(SRC, os.path.join(work, 'tex_dxn.c'))
        line = 'call "%s" >nul && cl /nologo /O2 /LD /W4 /Brepro tex_dxn.c /Fe:tex_dxn.dll /link /Brepro' % bat
        # /Brepro: no time stamp in the DLL, so the same compiler gives the same bytes (md5 in the installer log)
        code, _ = B.run('cmd /d /s /c "%s"' % line, cwd=work)
        dll = os.path.join(work, 'tex_dxn.dll')
        if code or not os.path.isfile(dll):
            print('MSVC build failed (exit %d)' % code)
            return code or 1
        B.run('cmd /d /s /c "call "%s" >nul && dumpbin /nologo /dependents tex_dxn.dll"' % bat, cwd=work)
        target = os.path.join(out_dir, 'tex_dxn.dll')
        shutil.copy2(dll, target)
        print('built ' + B.describe(target), flush=True)
        if not test:
            return 0
        B.run('cmd /d /s /c "call "%s" >nul && cl /nologo /O2 /LD %s tex_dxn.c /Fe:tex_dxn_abi2.dll"' % (
            bat, ABI2.replace('-', '/', 1)), cwd=work)
        return run_test(target, os.path.join(work, 'tex_dxn_abi2.dll'))
    finally:
        shutil.rmtree(work, ignore_errors=True)


def build_local(out_dir, test, cc, flags, name):
    """tex_dxn.so / .dylib with gcc, cc or clang of this machine; returns the exit code"""
    target = os.path.join(out_dir, name)
    code, _ = B.run([cc] + flags + ['-o', target, SRC])
    if code or not os.path.isfile(target):
        print('%s build failed (exit %d)' % (cc, code))
        return code or 1
    B.run([cc, '--version'])
    print('built ' + B.describe(target), flush=True)
    if not test:
        return 0
    work = tempfile.mkdtemp(prefix='tex_dxn_build_')
    try:
        abi2 = os.path.join(work, 'abi2_' + name)
        B.run([cc] + flags + [ABI2, '-o', abi2, SRC])
        return run_test(target, abi2)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def build_linux_here(out_dir, test):
    """tex_dxn.so with the gcc / cc on PATH; returns the exit code"""
    cc = shutil.which('gcc') or shutil.which('cc')
    if cc is None:
        print('no gcc / cc on PATH: install gcc, or build on Windows with --docker')
        return 2
    return build_local(out_dir, test, cc, CFLAGS_GCC, 'tex_dxn.so')


def build_linux_docker(out_dir, test):
    """tex_dxn.so in a throw-away container of the local image debian:12 (and the test there); returns the exit code"""
    if shutil.which('docker') is None:
        print('docker not found: start Docker Desktop or build the .so on Linux')
        return 2
    code, _ = B.run(['docker', 'image', 'inspect', '--format', '{{.Id}}', B.DOCKER_IMAGE], timeout=60)
    if code:
        print('the Docker image %s is not there locally (this script does not pull images)' % B.DOCKER_IMAGE)
        return 2
    flags = ' '.join(CFLAGS_GCC)
    pkgs = 'gcc libc6-dev binutils' + (' python3-numpy' if test else '')
    script = ('set -e; apt-get update -qq; apt-get install -y -qq --no-install-recommends %s | tail -n 1; '
              'gcc %s -o /out/tex_dxn.so /src/native/tex_dxn.c; gcc --version | head -n 1; ldd --version | head -n 1; '
              'objdump -T /out/tex_dxn.so | grep -o "GLIBC_[0-9.]*" | sort -u' % (pkgs, flags))
    if test:
        script += ('; mkdir -p /work; gcc %s %s -o /work/abi2.so /src/native/tex_dxn.c; '
                   'python3 -B /src/native/test_tex_dxn.py --lib /out/tex_dxn.so --wrong-abi-lib /work/abi2.so' % (
                       flags, ABI2))
    mounts = ['-v', TOOLS + ':' + '/src' + ':ro', '-v', os.path.abspath(out_dir) + ':' + '/out']
    code, _ = B.run(['docker', 'run', '--rm'] + mounts + [B.DOCKER_IMAGE, 'sh', '-c', script], timeout=1200)
    target = os.path.join(out_dir, 'tex_dxn.so')
    if code or not os.path.isfile(target):
        print('Docker build%s failed (exit %d)' % (' / test' if test else '', code))
        return code or 1
    print('built ' + B.describe(target), flush=True)
    return 0


def build_macos(out_dir, test):
    """tex_dxn.dylib with clang on macOS; elsewhere only the command; returns the exit code"""
    target = os.path.join(out_dir, 'tex_dxn.dylib')
    if sys.platform != 'darwin':
        print('macOS build (run on a Mac with the Xcode command line tools, not here):')
        print('  ' + ' '.join(['clang'] + CFLAGS_MAC + ['-o', 'tools/tex_dxn.dylib', 'tools/native/tex_dxn.c']))
        print('  or: python3 tools/native/build_tex_dxn.py --macos --test')
        return 0
    if shutil.which('clang') is None:
        print('no clang on PATH: xcode-select --install')
        return 2
    return build_local(out_dir, test, 'clang', CFLAGS_MAC, 'tex_dxn.dylib')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--windows', action='store_true', help='build tex_dxn.dll (MSVC)')
    ap.add_argument('--linux', action='store_true', help='build tex_dxn.so (gcc here, or Docker debian:12 on Windows)')
    ap.add_argument('--docker', action='store_true', help='build the .so in Docker even on Linux')
    ap.add_argument('--macos', action='store_true', help='build tex_dxn.dylib (clang on macOS; elsewhere print the command)')
    ap.add_argument('--out', default=TOOLS, help='output folder (default: tools/, next to tools/tex_convert.py)')
    ap.add_argument('--test', action='store_true', help='run test_tex_dxn.py on every library built')
    a = ap.parse_args(argv)
    if not (a.windows or a.linux or a.macos):
        a.windows, a.macos = os.name == 'nt', sys.platform == 'darwin'
        a.linux = not (a.windows or a.macos)
    os.makedirs(a.out, exist_ok=True)
    print('source ' + B.describe(SRC), flush=True)
    code = 0
    if a.windows:
        code = max(code, build_windows(a.out, a.test))
    if a.linux:
        docker = a.docker or os.name == 'nt'
        code = max(code, build_linux_docker(a.out, a.test) if docker else build_linux_here(a.out, a.test))
    if a.macos:
        code = max(code, build_macos(a.out, a.test))
    return code


if __name__ == '__main__':
    sys.exit(main())
