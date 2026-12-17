import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock
import sys
sys.path.insert(0, str(Path(__file__).parent/'ssh-tunnels'))
import tunnels as t


class Profiles(unittest.TestCase):
    def test_ports_and_defaults(self):
        p = t.profile(' dev-box ', ' 8188, 8080:80 ', '', '')
        self.assertEqual(p['host'], 'dev-box')
        self.assertEqual(p['ports'], '8188, 8080:80')
        self.assertEqual(t.target(p), ['--', 'dev-box'])
        self.assertEqual(t.forwards(p), ['-L', '127.0.0.1:8188:127.0.0.1:8188',
                                         '-L', '127.0.0.1:8080:127.0.0.1:80'])
        p = t.profile('[::1]:2200', '5432', 'me', 'id_test')
        self.assertEqual(t.target(p), ['-p', '2200', '-l', 'me', '-i',
                         str(Path.home()/'.ssh/id_test'), '--', '::1'])

    def test_reject_bad_inputs(self):
        for host in ('', 'a:0', 'a:65536', 'a:', '-oFoo', 'user@host', 'a/b', 'a;id', 'x z', '[xyz]:22'):
            with self.assertRaises(ValueError, msg=host):
                t.profile(host, '22', '', '')
        for ports in ('', '65536', '1:0', '0:1', '123,123:4', 'a', '22:', '-1', '3:4:5', '12,'):
            with self.assertRaises(ValueError, msg=ports):
                t.profile('box', ports, '', '')
        with self.assertRaises(ValueError):
            t.profile('box', '22', 'x;date', '')

    def test_ipv6_zone_is_limited_to_interface_characters(self):
        p = t.profile('[fe80::1%lan-1.10_2]:22', '8080', '', '')
        self.assertEqual(t.target(p), ['-p', '22', '--', 'fe80::1%lan-1.10_2'])
        for zone in ('lo@other', 'lo other', 'lo;other', 'lo:other'):
            with self.subTest(zone=zone), self.assertRaises(ValueError):
                t.profile(f'[fe80::1%{zone}]:22', '8080', '', '')

    def test_persistence(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            self.assertEqual(t.manage(root, 'list'), [])
            args = ['dev', '5432', '', '']
            row, = t.manage(root, 'save', '', *args)
            self.assertEqual(row['state'], 'off')
            self.assertEqual(t.manage(root, 'list'), [row])
            self.assertEqual((root/'profiles.json').stat().st_mode & 0o777, 0o600)
            edited, = t.manage(root, 'save', row['id'], 'dev:222', *args[1:])
            self.assertEqual(edited['host'], 'dev:222')
            with self.assertRaises(ValueError):
                t.manage(root, 'start', '../x')
            self.assertEqual(t.manage(root, 'delete', row['id']), [])
            (root/'profiles.json').write_text('broken')
            with self.assertRaises(ValueError):
                t.manage(root, 'save', '', *args)
            self.assertEqual((root/'profiles.json').read_text(), 'broken')


class Connections(unittest.TestCase):
    def test_strict_host_key_policy_floor(self):
        real_popen = subprocess.Popen
        for configured, expected in (('yes', b'yes'), ('ask', b'ask'),
                                     ('no', b'ask'), ('accept-new', b'ask')):
            with self.subTest(configured=configured), tempfile.TemporaryDirectory() as d:
                folder = Path(d)
                config = folder/'ssh_config'
                config.write_text(f'Host fixture.invalid\n    StrictHostKeyChecking {configured}\n')
                ssh = ['/usr/bin/ssh', '-F', config]
                with (mock.patch.object(t, 'SSH', ssh), mock.patch.dict(os.environ, clear=True),
                      mock.patch.object(t.sp, 'Popen') as popen, mock.patch.object(t, 'notify')):
                    popen.return_value.__enter__.return_value.poll.return_value = 255

                    def launch(args, *rest, **kwargs):
                        if '-G' in args:
                            self.assertEqual(args[:len(ssh)+1], [*ssh, '-G'])
                            return real_popen(args, *rest, **kwargs)
                        return popen.return_value

                    popen.side_effect = launch
                    t.connect(t.profile('fixture.invalid', '8080', '', ''), folder)
                args = popen.call_args.args[0]
                self.assertEqual(args[:len(ssh)], ssh)
                output = subprocess.check_output([*ssh, '-G', *args[len(ssh):]],
                                                 stderr=subprocess.DEVNULL, timeout=5)
                policy = next(line.split()[1] for line in output.splitlines()
                              if line.startswith(b'stricthostkeychecking '))
                self.assertEqual(b'yes' if policy == b'true' else policy, expected)

    def test_cannot_connect_without_known_host_key_policy(self):
        for scenario, result in (
                ('probe error', subprocess.CalledProcessError(1, ['ssh', '-G'])),
                ('missing line', b'extrastricthostkeychecking yes\n'),
                ('bad value', b'stricthostkeychecking maybe\n'),
                ('duplicate line', b'stricthostkeychecking yes\nstricthostkeychecking ask\n')):
            with (self.subTest(scenario=scenario), tempfile.TemporaryDirectory() as d,
                  mock.patch.dict(os.environ, clear=True), mock.patch.object(t, 'notify'),
                  mock.patch.object(t.sp, 'check_output', side_effect=[result]),
                  mock.patch.object(t.sp, 'Popen') as popen):
                popen.return_value.__enter__.return_value.poll.return_value = 255
                t.connect(t.profile('fixture.invalid', '8080', '', ''), Path(d))
                self.assertFalse(popen.called, 'started SSH without a verified host-key policy')

    def test_cancel_stops_master_silently(self):
        for mux_exists in (False, True):
            with (self.subTest(mux_exists=mux_exists), tempfile.TemporaryDirectory() as d,
                  mock.patch.dict(os.environ, clear=True),
                  mock.patch.object(t.sp, 'check_output', return_value=b'stricthostkeychecking ask\n'),
                  mock.patch.object(t.sp, 'Popen') as popen,
                  mock.patch.object(t.sp, 'run') as forward,
                  mock.patch.object(t, 'ready') as ready,
                  mock.patch.object(t, 'notify') as notify,
                  mock.patch.object(t.time, 'sleep') as sleep):
                folder = Path(d)
                master = popen.return_value.__enter__.return_value
                # Bound the no-mux test even if the worker misses cancellation.
                master.poll.side_effect = lambda: 255 if sleep.called else None
                forward.return_value.returncode = 0

                def launch(*args, env, **kwargs):
                    Path(env['TUNNEL_CANCEL']).touch()
                    if mux_exists:
                        (folder/'master').touch()
                    return popen.return_value

                popen.side_effect = launch
                t.connect(t.profile('fixture.invalid', '8080', '', ''), folder)
                self.assertFalse(forward.called, 'requested a forward after cancellation')
                ready.assert_not_called()
                notify.assert_not_called()
                sleep.assert_not_called()
                master.terminate.assert_called_once_with()
