"""Loopback only: real OpenSSH + user systemd, isolated client config and dialog/notification fixtures."""
import getpass
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess as sp
import tempfile
import time


def wait_for(fn):
    until = time.monotonic() + 8
    while time.monotonic() < until:
        if fn():
            return
        time.sleep(.08)
    raise AssertionError('timeout: ' + str(fn))


def ephemeral():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def check(d, echo):
    src = Path(__file__).parent/'ssh-tunnels'
    sshport, local, extra, unwanted = (ephemeral() for _ in range(4))
    target = echo.getsockname()[1]
    for key in ('server', 'client', 'fallback'):
        sp.run(['ssh-keygen', '-q', '-t', 'ed25519', '-N', 'fixture' if key == 'client' else '',
                '-f', d/key], check=True)
    (d/'auth').write_text(''.join('restrict,port-forwarding,command="/usr/bin/false" ' +
                                  (d/name).read_text() for name in ('client.pub', 'fallback.pub')))
    shutil.copytree(src/'translations', d/'translations')
    (d/'sshd_config').write_text(f'''ListenAddress 127.0.0.1
Port {sshport}
HostKey {d}/server
PidFile {d}/pid
AuthorizedKeysFile {d}/auth
AllowUsers {getpass.getuser()}
PasswordAuthentication no
KbdInteractiveAuthentication no
UsePAM no
AllowTcpForwarding local
PermitOpen 127.0.0.1:{target}
MaxSessions 0
''')
    (d/'config').write_text(f'Host looptest\n  HostName 127.0.0.1\n  Port {sshport}\n  StrictHostKeyChecking accept-new\n  UserKnownHostsFile {d}/hosts\n  IdentityFile {d}/client\n  LocalForward {unwanted} 127.0.0.1:{target}\n')
    # Only the test copy uses the isolated SSH config and fake desktop endpoints.
    for name in ('tunnels.py', 'askpass'):
        s = (src/name).read_text().replace("SSH = ['/usr/bin/ssh']", f"SSH = ['/usr/bin/ssh', '-F', '{d}/config']")
        assert name != 'tunnels.py' or str(d/'config') in s
        (d/name).write_text(s.replace('/usr/bin/notify-send', str(d/'notify')).replace(
            "'--property=Type=notify'", "'--setenv=LC_ALL=C', '--property=Type=notify'"))
    (d/'notify').write_text(f'#!/bin/sh\necho "$@" >> {d}/events\n')
    for name in ('notify', 'askpass'):
        (d/name).chmod(0o700)
    def call(*args):
        return json.loads(sp.check_output(['/usr/bin/python3', d/'tunnels.py', d, *args]))
    def state():
        return call('list')['rows'][0]['state']
    def answer(kind, value):
        def pending():
            nonlocal q
            q = call('list')['rows'][0].get('prompt')
            return q and q['id'] not in seen
        q = None
        wait_for(pending)
        assert q is not None and q['kind'] == kind
        if kind == 'confirm':
            assert 'SHA256:' in q['text']
        seen.add(q['id'])
        packet = q['id'] + (':' + value if value is not None else '') + '\n'
        Path(f"/proc/{q['pid']}/fd/{q['fd']}").write_text(packet)
    seen = set()
    daemon = sp.Popen(['/usr/bin/sshd', '-D', '-e', '-f', d/'sshd_config'], start_new_session=True)
    uid = None
    try:
        wait_for(lambda: (d/'pid').exists() or daemon.poll() is not None)
        assert daemon.poll() is None
        row, = call('save', '', 'looptest', f'{local}:{target}, {extra}:{target}', '', '')['rows']
        uid = row['id']
        with socket.socket() as busy:
            busy.bind(('127.0.0.1', extra))
            busy.listen()
            result = call('start', uid)
            assert str(extra) in result.get('error', '') and state() == 'off', result
            assert not seen
            print('occupied port prevented SSH before auth OK')
        # A second valid identity must not turn a cancelled passphrase into a live tunnel.
        original = (d/'config').read_text()
        (d/'config').write_text(original + f'  IdentityFile {d}/fallback\n')
        assert 'rows' in call('start', uid)
        answer('confirm', 'yes')
        answer('secret', None)
        wait_for(lambda: state() in ('active', 'off'))
        assert state() == 'off', 'cancelled passphrase created a tunnel via the fallback identity'
        assert not (d/'events').exists()
        (d/'config').write_text(original)
        print('cancel with valid fallback identity stayed offline OK')
        for n in (1, 2):
            start = call('start', uid)
            assert 'rows' in start, start
            answer('secret', 'fixture')
            wait_for(lambda: state() == 'active' or (d/'events').exists())
            assert state() == 'active', (d/'events').read_text()
            assert 'error' in call('start', uid) and 'error' in call('delete', uid)
            for port in (local, extra):
                with socket.create_connection(('127.0.0.1', port), 2) as c:
                    c.sendall(b'ping')
                    with echo.accept()[0] as peer:
                        peer.settimeout(2)
                        assert peer.recv(4) == b'ping'
                        peer.sendall(b'pong')
                        assert c.recv(4) == b'pong'
            with socket.socket() as s:
                s.bind(('127.0.0.1', unwanted))
            assert len(seen) == n + 2
            print('active, two forwards, encrypted key prompt', n, 'OK')
            if n == 1:
                assert 'rows' in call('stop', uid)
                wait_for(lambda: state() == 'off')
                assert not (d/'events').exists()
                print('manual disconnect silent OK')
            else:
                main = sp.check_output(['systemctl', '--user', 'show', '-p', 'MainPID', '--value', f'noctalia-tunnel-{uid}.service'], text=True).strip()
                children = Path(f'/proc/{main}/task/{main}/children').read_text().split()
                assert len(children) == 1 and Path(f'/proc/{children[0]}/exe').resolve() == Path('/usr/bin/ssh')
                os.kill(int(children[0]), 9)
                wait_for(lambda: state() == 'off')
                assert (d/'events').read_text().count('SSH tunnel dropped') == 1
                time.sleep(.4)
                assert state() == 'off' and len(seen) == n + 2
                print('SSH crash, one notification, no reconnect OK')
    finally:
        if uid:
            call('stop', uid)
        daemon.terminate()
        daemon.wait(timeout=3)


with tempfile.TemporaryDirectory() as tmp, socket.socket() as echo:
    echo.bind(('127.0.0.1', 0))
    echo.listen()
    echo.settimeout(3)
    check(Path(tmp), echo)
