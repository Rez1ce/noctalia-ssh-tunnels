"""Local-only forwards, one transient user unit per manual connection."""
import fcntl
import ipaddress
import json
import os
import re
import secrets
import socket
import time
import subprocess as sp
import sys
import tempfile
from pathlib import Path


def port(s):
    if not re.fullmatch(r'[0-9]{1,5}', s) or not 1 <= int(s) <= 65535:
        raise ValueError('Порт должен быть числом от 1 до 65535')
    return str(int(s))


def endpoint(value):
    m = re.fullmatch(r'(\[[^]]+\]|[\w][\w.-]*)(?::([^:]*))?', value)
    if not m:
        raise ValueError('Укажи хост или алиас, например dev:22 или [::1]:22')
    host, number = m.groups()
    if host.startswith('['):
        try:
            address = ipaddress.IPv6Address(host[1:-1])
        except ValueError:
            raise ValueError('Проверь IPv6-адрес') from None
        if address.scope_id is not None and not re.fullmatch(r'[A-Za-z0-9_.-]+', address.scope_id):
            raise ValueError('Проверь зону IPv6-адреса')
        host = str(address)
    return host, port(number) if number is not None else None


def profile(host, ports, user, key):
    host, user, key = host.strip(), user.strip(), key.strip()
    endpoint(host)
    if user and not re.fullmatch(r'[\w.][\w.@-]*', user):
        raise ValueError('Проверь имя пользователя')
    if any(c in key for c in ('\x00', '\n', '\r', '%', '${')) or key.startswith('-----BEGIN'):
        raise ValueError('Нужен путь к ключу, а не содержимое')
    pairs = {}
    for item in ports.split(','):
        left, sep, right = item.partition(':')
        local = port(left.strip())
        if local in pairs:
            raise ValueError('Повторяется локальный порт ' + local)
        pairs[local] = port(right.strip()) if sep else local
    ports = ', '.join(a if a == b else f'{a}:{b}' for a, b in pairs.items())
    return dict(host=host, ports=ports, user=user, key=key)


def identity(p):
    return Path.home()/'.ssh'/Path(p['key']).expanduser()


def target(p):
    host, number = endpoint(p['host'])
    args = ['-p', number] if number else []
    if p['user']:
        args += ['-l', p['user']]
    if p['key']:
        args += ['-i', str(identity(p))]
    return args + ['--', host]


def forwards(p):
    args = []
    for pair in p['ports'].split(', '):
        local, _, remote = pair.partition(':')
        args += ['-L', f'127.0.0.1:{local}:127.0.0.1:{remote or local}']
    return args


PREFIX = 'noctalia-ssh-'
SCRIPT = Path(__file__).resolve()


def states():
    out = sp.check_output(['/usr/bin/systemctl', '--user', 'list-units', '--all',
                           '-o', 'json', PREFIX + '*.service'], timeout=3)
    return {u['unit']: u['active'] for u in json.loads(out)
            if u['active'] not in ('failed', 'inactive')}


def unit(uid):
    return PREFIX + uid + '.service'


def load(path):
    if not path.exists():
        return {}
    data = json.loads(path.read_text())
    if not isinstance(data, dict) or not all(re.fullmatch('[a-f0-9]{16}', i) for i in data):
        raise ValueError('Повреждён список профилей')
    return {i: profile(**p) for i, p in data.items()}


SSH = ['/usr/bin/ssh']
OPTIONS = ('ControlMaster=yes', 'ControlPersist=no', 'ForkAfterAuthentication=no',
           'ClearAllForwardings=yes', 'ForwardAgent=no', 'PermitLocalCommand=no',
           'RemoteCommand=none', 'BatchMode=no', 'ConnectionAttempts=1',
           'NumberOfPasswordPrompts=1', 'ConnectTimeout=12', 'ServerAliveInterval=15',
           'ServerAliveCountMax=2', 'IdentityAgent=none', 'IdentitiesOnly=yes',
           'AddKeysToAgent=no', 'ExitOnForwardFailure=yes')


def notify(title, p, reason=''):
    sp.run(['/usr/bin/notify-send', '-a', 'SSH-туннели', '-i', 'network-vpn', title,
            f"{p['host']} · {p['ports']}\n{reason}".strip()], timeout=4)


def ready():
    addr = os.environ['NOTIFY_SOCKET']
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
        sock.sendto(b'READY=1', '\0' + addr[1:] if addr.startswith('@') else addr)


def connect(p, folder):
    control = folder/'master'
    cancel = folder/'cancelled'
    env = dict(os.environ, SSH_ASKPASS=str(SCRIPT.with_name('askpass')),
               SSH_ASKPASS_REQUIRE='force', TUNNEL_CANCEL=str(cancel), LC_ALL='C.UTF-8')
    env.pop('NOTIFY_SOCKET', None)
    opts = ['-NT', '-S', control] + [arg for option in OPTIONS for arg in ('-o', option)]
    dest = target(p)
    try:
        config = sp.check_output(SSH + ['-G'] + opts + dest, env=env,
                                 stdin=sp.DEVNULL, stderr=sp.DEVNULL, timeout=5)
        fields, = (line for line in map(bytes.split, config.splitlines())
                   if line[:1] == [b'stricthostkeychecking'])
        _, policy = fields
        if policy not in (b'yes', b'true', b'ask', b'no', b'false', b'accept-new', b'off'):
            raise ValueError
    except (OSError, sp.SubprocessError, ValueError):
        notify('Ошибка запуска SSH', p, 'Не удалось определить политику проверки ключа сервера.')
        return
    strict = 'yes' if policy in (b'yes', b'true') else 'ask'
    # Ignore all inherited forwards first. Add only the requested listeners over the private mux.
    args = SSH + opts + ['-o', 'StrictHostKeyChecking=' + strict] + dest
    with sp.Popen(args, env=env, stdin=sp.DEVNULL, stdout=sp.DEVNULL) as master:
        try:
            while not control.exists() and not cancel.exists():
                if master.poll() is not None:
                    if not cancel.exists():
                        notify('SSH: подключение не удалось', p, 'Проверь адрес, ключ и авторизацию.')
                    return
                time.sleep(.08)
            # Another identity can authenticate after a cancelled askpass prompt.
            if cancel.exists():
                return
            result = sp.run(['/usr/bin/ssh', '-F', 'none', '-S', control, '-O', 'forward',
                             '-o', 'ExitOnForwardFailure=yes', *forwards(p), 'localhost'],
                            timeout=5, env=env)
            if result.returncode:
                notify('SSH: проброс не удался', p, 'Проверь, свободны ли локальные порты.')
                return
            ready()
            master.wait()
            notify('SSH-туннель оборван', p)
        finally:
            if master.poll() is None:
                master.terminate()


def start(path, uid, p):
    if p['key'] and not identity(p).is_file():
        raise ValueError('Файл ключа не найден')
    for pair in p['ports'].split(', '):
        local = int(pair.partition(':')[0])
        with socket.socket() as test:
            test.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                test.bind(('127.0.0.1', local))
            except OSError:
                raise ValueError(f'Локальный порт {local} занят или недоступен') from None
    sp.run(['/usr/bin/systemd-run', '--user', '--quiet', '--no-block', '--collect',
            '--unit=' + unit(uid), '--property=Type=notify', '--property=Restart=no',
            '--property=TimeoutStartSec=180', '--property=TimeoutStopSec=3',
            '--property=PartOf=graphical-session.target', '--property=RuntimeDirectory=' + PREFIX + uid,
            '/usr/bin/python3', SCRIPT, path.parent, 'worker', uid], check=True, timeout=3)


def manage(root, action, uid='', *fields):
    path = root/'profiles.json'
    with (root/'.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        profiles = load(path)
        active = states() if profiles else {}
        if action != 'list':
            if not (action == 'save' and not uid) and uid not in profiles:
                raise ValueError('Профиль не найден')
            if unit(uid) in active and action != 'stop':
                raise ValueError('Сначала отключи туннель')
            if action in ('save', 'delete'):
                if action == 'save':
                    profiles[uid or secrets.token_hex(8)] = profile(*fields)
                else:
                    del profiles[uid]
                with tempfile.NamedTemporaryFile(dir=root, mode='w', delete=False) as f:
                    json.dump(profiles, f, ensure_ascii=False)
                os.replace(f.name, path)
            elif action == 'start':
                start(path, uid, profiles[uid])
                active[unit(uid)] = 'activating'
            elif action == 'stop':
                if unit(uid) in active:
                    sp.run(['/usr/bin/systemctl', '--user', 'stop', '--no-block', unit(uid)],
                           check=True, timeout=3)
                    active[unit(uid)] = 'deactivating'
            else:
                raise ValueError('Неизвестная команда')
        return [dict(p, id=i, state=active.get(unit(i), 'off')) for i, p in profiles.items()]


if __name__ == '__main__':
    if sys.argv[2] == 'worker':
        p = load(Path(sys.argv[1])/'profiles.json')[sys.argv[3]]
        try:
            connect(p, Path(os.environ['RUNTIME_DIRECTORY']))
        except (OSError, sp.SubprocessError):
            notify('Ошибка запуска SSH', p)
            raise
        sys.exit(0)
    try:
        print(json.dumps({'rows': manage(Path(sys.argv[1]), *sys.argv[2:])}, ensure_ascii=False))
    except (ValueError, KeyError, TypeError, OSError, sp.SubprocessError) as e:
        print(json.dumps({'error': str(e) if isinstance(e, ValueError) else 'Не удалось выполнить операцию. Проверь профили и systemd --user.'}, ensure_ascii=False))
