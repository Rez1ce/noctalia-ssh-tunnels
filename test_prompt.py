"""Exercise the Linux pipe interface used by Noctalia without a display."""
import json
import os
from pathlib import Path
import subprocess as sp
import tempfile
import time
import unittest


class Prompt(unittest.TestCase):
    def respond(self, text, reply, kind):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            with sp.Popen([Path(__file__).parent/'ssh-tunnels/askpass', text],
                          env={'TUNNEL_CANCEL':str(folder/'cancelled')},
                          stdout=sp.PIPE, stderr=sp.PIPE) as p:
                self.addCleanup(p.kill)
                try:
                    path = folder/'prompt.json'
                    deadline = time.monotonic()+3
                    while not path.exists() and p.poll() is None and time.monotonic()<deadline:
                        time.sleep(.02)
                    self.assertTrue(path.exists())
                    q = json.loads(path.read_text())
                    self.assertEqual(q['kind'],kind)
                    self.assertEqual(q['pid'],p.pid)
                    pipe = Path(f"/proc/{q['pid']}/fd/{q['fd']}")
                    self.assertTrue(pipe.is_fifo())
                    # Equivalent to noctalia.writeFile, no secrets in argv, files or env.
                    packet = q['id'] + (':' + reply if reply is not None else '') + '\n'
                    fd = os.open(pipe, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600)
                    os.write(fd, packet.encode())
                    os.close(fd)
                    out, err = p.communicate(timeout=3)
                    self.assertFalse(err)
                    self.assertEqual(p.returncode, int(reply is None))
                    self.assertEqual(out, (reply+'\n').encode() if reply is not None else b'')
                    self.assertFalse(path.exists())
                    self.assertEqual((folder/'cancelled').exists(), reply is None)
                finally:
                    if p.poll() is None: p.kill()

    def test_password(self):
        self.respond('Password:', 'пароль : fixture','secret')

    def test_fingerprint(self):
        self.respond('Are you sure (yes/no/[fingerprint])?', 'yes','confirm')

    def test_empty_response(self):
        self.respond('Press Enter to continue:', '', 'secret')

    def test_cancel(self):
        self.respond('Passphrase:', None, 'secret')
