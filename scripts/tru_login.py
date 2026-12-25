#!/usr/bin/env python3
"""First login to a device over ssh: with a password, and a key of its own so that the password is needed only once.

  options(password), environment(password)   what ssh gets for a password login (tru_remote.Target uses them)
  connect(target, run, ...)                  new device: show its fingerprint, log in, set up the key

The password is only in the memory of this process and in the environment of its own ssh: never on a command line, in a
file or in a log. ssh asks tru_askpass.cmd / tru_askpass.sh for it. Only the method "password" is allowed: its question
comes from the ssh on this side, not from the device. A device that this PC has never seen is not trusted by itself, and
a device whose key has changed is refused.

  python -I scripts/tru_login.py --selftest       made-up programs, no device, nothing written outside a test folder
"""
from __future__ import annotations

import base64
import hashlib
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Callable

HERE = Path(__file__).resolve().parent
ENV_PASSWORD, ENV_PYTHON = 'TRU_ASKPASS_PASSWORD', 'TRU_ASKPASS_PYTHON'
KEY_NAME = 'trudlcport_ed25519'
REASONS = (('changed', re.compile(r'IDENTIFICATION HAS CHANGED|Host key verification failed', re.I)),
           ('denied', re.compile(r'Permission denied|Too many authentication failures', re.I)),
           ('unreachable', re.compile(r'timed out|refused|resolve|No route|unreachable|no end after', re.I)))


def options(password: str | None) -> list[str]:
    """the login options of the ssh command line: a key without any question, or the one password"""
    if password is None:
        return ['-o', 'BatchMode=yes']
    return ['-o', 'PubkeyAuthentication=no', '-o', 'PreferredAuthentications=password', '-o', 'NumberOfPasswordPrompts=1',
            '-o', 'StrictHostKeyChecking=yes']


def helper() -> str:
    """the program ssh asks for the password"""
    if os.name == 'nt':
        return str(HERE / 'tru_askpass.cmd')
    script = HERE / 'tru_askpass.sh'
    if os.access(script, os.X_OK):
        return str(script)
    copy = Path(tempfile.mkdtemp(prefix='trudlc_ask_')) / 'ask.sh'       # unpacked from a zip: not executable
    copy.write_text('#!/bin/sh\nexec "$%s" -I %s\n' % (ENV_PYTHON, shlex.quote(str(HERE / 'tru_askpass.py'))), encoding='utf-8')
    copy.chmod(stat.S_IRWXU)
    return str(copy)


def environment(password: str | None) -> dict[str, str] | None:
    """the environment of one ssh; None = unchanged (login with a key)"""
    if password is None:
        return None
    return dict(os.environ, SSH_ASKPASS=helper(), SSH_ASKPASS_REQUIRE='force', DISPLAY=os.environ.get('DISPLAY') or ':0',
                **{ENV_PASSWORD: password, ENV_PYTHON: sys.executable})


def program(name: str) -> str:
    """ssh / ssh-keygen: on Windows the ones of the system"""
    system = Path(os.environ.get('SystemRoot', 'C:\\Windows')) / 'System32' / 'OpenSSH' / (name + '.exe')
    return str(system) if os.name == 'nt' and system.is_file() else shutil.which(name) or name


def call(argv: list[str], timeout: int = 20) -> tuple[int, str, str]:
    """one program without input: (exit code, output, errors)"""
    try:
        done = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 99, '', str(exc)
    return done.returncode, done.stdout.decode('utf-8', 'replace'), done.stderr.decode('utf-8', 'replace')


def address(target: object) -> tuple[str, int]:
    """(host without the user, port)"""
    return target.host.rpartition('@')[2], target.port or 22


def known_name(target: object) -> str:
    """how known_hosts names the device"""
    host, port = address(target)
    return host if port == 22 else '[%s]:%d' % (host, port)


def ssh_folder() -> Path:
    """the player's .ssh"""
    return Path.home() / '.ssh'


def is_known(target: object) -> bool:
    """this PC has a key of the device already"""
    file = ssh_folder() / 'known_hosts'
    return file.is_file() and call([program('ssh-keygen'), '-F', known_name(target), '-f', str(file)])[0] == 0


def scan(target: object) -> list[str]:
    """the known_hosts lines of a device that this PC has not seen yet; [] = no answer. ssh itself reads them, into a file
    of its own and without a login: the ssh-keyscan of Windows 10 cannot talk to a new OpenSSH"""
    host, port = address(target)
    with tempfile.TemporaryDirectory(prefix='trudlc_host_') as folder:
        file = Path(folder) / 'hosts'
        call([program('ssh'), '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=accept-new', '-o', 'HashKnownHosts=no', '-o',
              'UserKnownHostsFile="%s"' % file.as_posix(), '-o', 'GlobalKnownHostsFile=none', '-o', 'PreferredAuthentications=none', '-o',
              'ConnectTimeout=10', '-p', str(port), 'nobody@' + host, 'true'])
        text = file.read_text(encoding='utf-8') if file.is_file() else ''
    return [line.strip() for line in text.splitlines() if len(line.split()) == 3 and not line.startswith('#')]


def fingerprint(lines: list[str]) -> str:
    """SHA256:... as ssh shows it, of the ed25519 key when there is one"""
    best = next((line for line in lines if ' ssh-ed25519 ' in line), lines[0])
    digest = hashlib.sha256(base64.b64decode(best.split()[2])).digest()
    return 'SHA256:' + base64.b64encode(digest).decode('ascii').rstrip('=')


def append_lines(file: Path, lines: list[str]) -> None:
    """lines at the end of a file; what is there stays, also when its last line has no line end"""
    file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    before = file.read_bytes() if file.is_file() else b''
    with open(file, 'ab') as handle:
        handle.write((b'\n' if before and not before.endswith(b'\n') else b'') + ('\n'.join(lines) + '\n').encode('utf-8'))


def reason(error: str) -> str:
    """changed / denied / unreachable / other, from what ssh said"""
    return next((name for name, pattern in REASONS if pattern.search(error)), 'other')


def own_key() -> Path:
    """the installer's key in the player's .ssh, made when it is not there; raises OSError"""
    key = ssh_folder() / KEY_NAME
    if key.is_file() and key.with_name(KEY_NAME + '.pub').is_file():
        return key
    if key.exists():
        raise OSError('%s has no .pub next to it' % key)
    key.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    code, _out, err = call([program('ssh-keygen'), '-q', '-t', 'ed25519', '-N', '', '-C', 'trudlcport', '-f', str(key)])
    if code or not key.is_file():
        raise OSError('ssh-keygen: %s' % (err.strip() or code))
    return key


def key_command(public: str) -> str:
    """the shell line that adds a public key on the device, once; everything else in the file stays"""
    line = shlex.quote(public.strip())
    return ('umask 077; mkdir -p ~/.ssh && F=~/.ssh/authorized_keys && touch "$F" && { grep -qxF %s "$F" || '
            '{ [ -z "$(tail -c 1 "$F")" ] || echo >> "$F"; printf "%%s\\n" %s >> "$F"; }; }' % (line, line))


def set_up_key(target: object, run: Callable, with_key: Callable[[str], object]) -> tuple[str, str]:
    """(path of the key that logs in now, '') or ('', why not)"""
    try:
        key = own_key()
        public = key.with_name(KEY_NAME + '.pub').read_text(encoding='utf-8')
    except OSError as exc:
        return '', str(exc)
    done = run(target, key_command(public), 30)
    if done['rc'] == 0:
        done = run(with_key(str(key)), 'true', 30)
    return (str(key), '') if done['rc'] == 0 else ('', done['err'].strip()[-200:] or 'exit %s' % done['rc'])


def connect(target: object, run: Callable, trust: Callable[[str], bool], with_key: Callable[[str], object] | None = None) -> dict:
    """log in once: dict(ok, reason, error, key, key_error). trust(fingerprint) is asked for a device this PC has not
    seen; with_key(path) gives the same device with a key: then the installer's key is set up"""
    out = dict(ok=False, reason='', error='', key='', key_error='')
    if not is_known(target):
        lines = scan(target)
        if not lines:
            return dict(out, reason='unreachable')
        if not trust(fingerprint(lines)):
            return dict(out, reason='not_trusted')
        try:
            append_lines(ssh_folder() / 'known_hosts', lines)
        except OSError as exc:
            return dict(out, reason='other', error=str(exc))
    done = run(target, 'true', 30)
    if done['rc'] != 0:
        return dict(out, reason=reason(done['err']), error=done['err'].strip()[-200:])
    out['ok'] = True
    if with_key is not None:
        out['key'], out['key_error'] = set_up_key(target, run, with_key)
    return out


def selftest() -> int:
    """the parts with made-up programs in a test folder"""
    failed: list[str] = []

    def ok(good: object, what: str) -> None:
        """one check"""
        print('%s %s' % ('ok  ' if good else 'FAIL', what))
        if not good:
            failed.append(what)

    class Device:
        """as much of tru_remote.Target as this file reads"""
        def __init__(self, host: str, port: int | None = None, password: str | None = 'pä ss"&%x%') -> None:
            self.host, self.port, self.password = host, port, password
    secret = Device('u@h').password
    env = environment(secret)
    done = subprocess.run([env['SSH_ASKPASS'], "u@h's password: "], env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
    ok(done.stdout.rstrip(b'\r\n').decode('utf-8') == secret, 'the helper gives ssh the password, also with special characters')
    ok(secret not in ' '.join(options(secret)) and environment(None) is None and options(None) == ['-o', 'BatchMode=yes'],
       'the password is not on the command line; with a key nothing changes')
    ok(known_name(Device('u@h')) == 'h' and known_name(Device('h', 2222)) == '[h]:2222', 'names in known_hosts')
    kinds = [reason(t) for t in ('u@h: Permission denied (publickey,password).', 'WARNING: REMOTE HOST IDENTIFICATION HAS CHANGED!',
                                 'connect to host h port 22: Connection timed out', 'something')]
    ok(kinds == ['denied', 'changed', 'unreachable', 'other'], 'why a login failed: %s' % kinds)
    blob = base64.b64encode(b'key').decode()
    want = 'SHA256:' + base64.b64encode(hashlib.sha256(b'key').digest()).decode().rstrip('=')
    ok(fingerprint(['h ssh-rsa AAAA', 'h ssh-ed25519 ' + blob]) == want, 'fingerprint of the ed25519 key')
    real = globals()['ssh_folder'], globals()['scan']
    with tempfile.TemporaryDirectory(prefix='trudlc_login_') as name:
        home = Path(name) / 'my home'
        globals()['ssh_folder'] = lambda: home / '.ssh'
        try:
            line = 'h ssh-ed25519 ' + blob
            globals()['scan'] = lambda _t: [line]
            asked, ran = [], []

            def run(target: object, command: str, _limit: int) -> dict:
                """a device that takes the password, and the key once it was sent"""
                ran.append(command)
                good = target.password == secret or any('authorized_keys' in c for c in ran)
                return dict(rc=0 if good else 255, err='' if good else 'Permission denied')
            got = connect(Device('u@h'), run, lambda f: asked.append(f) or False)
            ok(got['reason'] == 'not_trusted' and not ran and not (home / '.ssh').exists(), 'a new device refused: no login, nothing written')
            (home / '.ssh').mkdir(parents=True)
            (home / '.ssh' / 'known_hosts').write_bytes(b'other ssh-ed25519 AAAA')
            got = connect(Device('u@h'), run, lambda f: asked.append(f) or True, lambda key: Device('u@h', password=None))
            text = (home / '.ssh' / 'known_hosts').read_text()
            ok(got['ok'] and asked == [want, want] and text == 'other ssh-ed25519 AAAA\n%s\n' % line,
               'a new device accepted: its key added, the other line whole')
            public = home / '.ssh' / (KEY_NAME + '.pub')
            ok(got['key'] == str(home / '.ssh' / KEY_NAME) and public.is_file() and 'trudlcport' in public.read_text(),
               'the key is made and logs in: %s' % (got['key_error'] or 'yes'))
            ok(secret not in ' '.join(ran), 'the password is in no command for the device')
            before = public.read_bytes()
            ok(own_key().is_file() and public.read_bytes() == before, 'a key that is there is used again')
            got = connect(Device('u@h', password='wrong'), lambda *_a: dict(rc=255, err='Permission denied'), lambda _f: True)
            ok(not got['ok'] and got['reason'] == 'denied', 'a wrong password is named')
            shell = shutil.which('bash') if os.name != 'nt' else None
            if shell:
                keys = home / '.ssh' / 'authorized_keys'
                keys.write_text('ssh-rsa AAAA mine')
                for _ in range(2):
                    subprocess.run([shell, '-c', key_command('ssh-ed25519 BBBB trudlcport\n')], env=dict(os.environ, HOME=str(home)), check=True)
                ok(keys.read_text() == 'ssh-rsa AAAA mine\nssh-ed25519 BBBB trudlcport\n', 'the key is added once, the others stay')
        finally:
            globals()['ssh_folder'], globals()['scan'] = real
    globals()['scan'] = lambda _t: []
    try:
        ok(connect(Device('u@h.invalid'), lambda *_a: dict(rc=0, err=''), lambda _f: True)['reason'] == 'unreachable', 'no answer: unreachable')
    finally:
        globals()['scan'] = real[1]
    print('tru_login selftest: %s' % ('FAIL %d' % len(failed) if failed else 'pass'))
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(selftest() if '--selftest' in sys.argv else __doc__)
