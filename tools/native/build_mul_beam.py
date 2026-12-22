#!/usr/bin/env python3
"""build_mul_beam.py - build tools/native/mul_beam.c, the native beam search of tools/mul_audio_nch.py.

usage:  python tools/native/build_mul_beam.py [--windows] [--linux] [--docker] [--out DIR]

  --windows  mul_beam.dll with MSVC (vcvars64.bat of the newest Visual Studio with the C++ tools, found by vswhere);
             the default on Windows
  --linux    mul_beam.so (x86_64) with the gcc / cc on PATH; the default on Linux. On Windows (or with --docker) the
             .so is built in a throw-away Docker container of the local image debian:12 (gcc from apt inside the
             container only; glibc 2.36 builds that need nothing newer than GLIBC_2.2.5, so they load on SteamOS too)
  --out DIR  where the library goes (default: tools/, next to mul_audio_nch.py, where it looks first; git-ignored)

The intermediate files (.obj, .exp, .lib) stay in a temporary folder. For every library built the script prints its
path, size, md5 and SHA-256. Without a compiler it says so and exits 2; mul_audio_nch.py then encodes with numpy
(same bytes, slower). Check after a build:  python tools/native/test_mul_beam.py
"""
import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
SRC = os.path.join(HERE, 'mul_beam.c')
VSWHERE = os.path.join(os.environ.get('ProgramFiles(x86)', ''), 'Microsoft Visual Studio', 'Installer', 'vswhere.exe')
DOCKER_IMAGE = 'debian:12'
CFLAGS_GCC = ['-O2', '-fPIC', '-shared', '-Wall', '-Wextra']


def run(cmd, cwd=None, timeout=900):
    """(exit code, output text) of a command; the command and its output are printed"""
    print('$ ' + (cmd if isinstance(cmd, str) else ' '.join(cmd)), flush=True)
    env = dict(os.environ)
    env['PATH'] = os.path.dirname(VSWHERE) + os.pathsep + env.get('PATH', '')   # vcvars64.bat calls vswhere too
    try:
        pr = subprocess.run(cmd, cwd=cwd, capture_output=True, timeout=timeout, env=env)
    except (OSError, subprocess.TimeoutExpired) as err:
        print('  failed: %s' % err, flush=True)
        return 127, str(err)
    out = (pr.stdout + pr.stderr).decode('utf-8', 'replace').replace('\x00', '').rstrip()
    if out:
        print(out, flush=True)
    return pr.returncode, out


def describe(path):
    """one line: path, size, md5, sha256"""
    data = open(path, 'rb').read()
    return '%s  %d bytes  md5 %s  sha256 %s' % (path, len(data), hashlib.md5(data).hexdigest(),
                                                hashlib.sha256(data).hexdigest())


def vcvars():
    """vcvars64.bat of the newest Visual Studio with the C++ x64 tools, or None"""
    if not os.path.isfile(VSWHERE):
        return None
    code, out = run([VSWHERE, '-latest', '-products', '*', '-requires',
                     'Microsoft.VisualStudio.Component.VC.Tools.x86.x64', '-property', 'installationPath'], timeout=60)
    roots = [line.strip() for line in out.splitlines() if line.strip()] if code == 0 else []
    if not roots:
        return None
    bat = os.path.join(roots[0], 'VC', 'Auxiliary', 'Build', 'vcvars64.bat')
    return bat if os.path.isfile(bat) else None


def build_windows(out_dir):
    """mul_beam.dll with MSVC; returns the exit code"""
    bat = vcvars()
    if bat is None:
        print('no MSVC found (vswhere / vcvars64.bat): install the Visual Studio C++ build tools or use the numpy path')
        return 2
    work = tempfile.mkdtemp(prefix='mul_beam_build_')
    try:
        shutil.copy2(SRC, os.path.join(work, 'mul_beam.c'))
        line = 'call "%s" >nul && cl /nologo /O2 /LD /W4 /Brepro mul_beam.c /Fe:mul_beam.dll /link /Brepro' % bat
        # /Brepro: no time stamp in the DLL, so the same compiler gives the same bytes (md5 in the installer log)
        code, _ = run('cmd /d /s /c "%s"' % line, cwd=work)
        dll = os.path.join(work, 'mul_beam.dll')
        if code or not os.path.isfile(dll):
            print('MSVC build failed (exit %d)' % code)
            return code or 1
        run('cmd /d /s /c "call "%s" >nul && dumpbin /nologo /dependents mul_beam.dll"' % bat, cwd=work)
        target = os.path.join(out_dir, 'mul_beam.dll')
        shutil.copy2(dll, target)
        print('built ' + describe(target), flush=True)
        return 0
    finally:
        shutil.rmtree(work, ignore_errors=True)


def build_linux_here(out_dir):
    """mul_beam.so with the gcc / cc on PATH; returns the exit code"""
    cc = shutil.which('gcc') or shutil.which('cc')
    if cc is None:
        print('no gcc / cc on PATH: install gcc, or build on Windows with --docker')
        return 2
    target = os.path.join(out_dir, 'mul_beam.so')
    code, _ = run([cc] + CFLAGS_GCC + ['-o', target, SRC])
    if code or not os.path.isfile(target):
        print('gcc build failed (exit %d)' % code)
        return code or 1
    run([cc, '--version'])
    print('built ' + describe(target), flush=True)
    return 0


def build_linux_docker(out_dir):
    """mul_beam.so in a throw-away container of the local image debian:12; returns the exit code"""
    if shutil.which('docker') is None:
        print('docker not found: start Docker Desktop or build the .so on Linux')
        return 2
    code, _ = run(['docker', 'image', 'inspect', '--format', '{{.Id}}', DOCKER_IMAGE], timeout=60)
    if code:
        print('the Docker image %s is not there locally (this script does not pull images)' % DOCKER_IMAGE)
        return 2
    script = ('set -e; apt-get update -qq; apt-get install -y -qq --no-install-recommends gcc libc6-dev binutils '
              '| tail -n 1; gcc %s -o /out/mul_beam.so /src/mul_beam.c; gcc --version | head -n 1; '
              'ldd --version | head -n 1; objdump -T /out/mul_beam.so | grep -o "GLIBC_[0-9.]*" | sort -u' %
              ' '.join(CFLAGS_GCC))
    mounts = ['-v', HERE + ':' + '/src' + ':ro', '-v', os.path.abspath(out_dir) + ':' + '/out']
    code, _ = run(['docker', 'run', '--rm'] + mounts + [DOCKER_IMAGE, 'sh', '-c', script], timeout=1200)
    target = os.path.join(out_dir, 'mul_beam.so')
    if code or not os.path.isfile(target):
        print('Docker build failed (exit %d)' % code)
        return code or 1
    print('built ' + describe(target), flush=True)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--windows', action='store_true', help='build mul_beam.dll (MSVC)')
    ap.add_argument('--linux', action='store_true', help='build mul_beam.so (gcc here, or Docker debian:12 on Windows)')
    ap.add_argument('--docker', action='store_true', help='build the .so in Docker even on Linux')
    ap.add_argument('--out', default=TOOLS, help='output folder (default: tools/, next to mul_audio_nch.py)')
    a = ap.parse_args(argv)
    if not (a.windows or a.linux):
        a.windows, a.linux = os.name == 'nt', os.name != 'nt'
    os.makedirs(a.out, exist_ok=True)
    print('source ' + describe(SRC), flush=True)
    code = 0
    if a.windows:
        code = max(code, build_windows(a.out))
    if a.linux:
        docker = a.docker or os.name == 'nt'
        code = max(code, build_linux_docker(a.out) if docker else build_linux_here(a.out))
    return code


if __name__ == '__main__':
    sys.exit(main())
