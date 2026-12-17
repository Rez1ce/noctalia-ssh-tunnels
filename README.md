# SSH Tunnels for Noctalia

Open local TCP forwards from **Control Center → Home**. Save a host once, then connect when you need it. Saving a profile, logging in, and losing a connection never trigger a new SSH connection.

The `community` branch uses native Noctalia prompts and ships English and Russian. It is separate from the [original Zenity version](https://github.com/Rez1ce/noctalia-ssh-tunnels/tree/main). [Инструкция на русском](#russian) · [MIT](LICENSE)

![SSH Tunnels on Sway with a loopback test server](screenshots/panel.png)

## Install

Tested on Noctalia 5.8.0 on Linux. Requires a graphical `systemd --user` session, OpenSSH `ssh`, `python3` (3.10+), `systemd-run`, `systemctl`, and `notify-send` in `/usr/bin`. No Python packages are needed. Requires access to `/proc` for your own processes.

This is a manual installation, not a store release. If `ssh-tunnels` is already installed, do not overwrite it. Review the [plugin files](ssh-tunnels/) first: Noctalia plugins run as your user.

```sh
git clone -b community https://github.com/Rez1ce/noctalia-ssh-tunnels.git
cd noctalia-ssh-tunnels
plugins="${XDG_DATA_HOME:-$HOME/.local/share}/noctalia/plugins"
mkdir -p "$plugins"
ln -sT "$PWD/ssh-tunnels" "$plugins/ssh-tunnels"
noctalia msg config-reload
noctalia msg plugins enable rez1ce/ssh-tunnels
```

Keep the checkout in place. In **Settings → Control Center**, add **SSH Tunnels** (`rez1ce/ssh-tunnels:ssh`) to the Home shortcuts. Alternatively, open the panel directly:

```sh
noctalia msg panel-toggle rez1ce/ssh-tunnels:panel
```

## Usage

1. Click **Добавить** (Add). Enter a host or SSH alias, e.g. `dev:2222`. Leave user and key blank to use OpenSSH defaults and `~/.ssh/config`. A key filename is relative to `~/.ssh`; an absolute path also works. Never paste key contents.
2. Enter `5432, 8080:80` to forward local port 5432 to the same port on the server and 8080 to port 80. Both ends use `127.0.0.1`. Click **Сохранить** (Save).
3. Click **Подключить** (Connect). Verify the host fingerprint on first use. Keep the panel open while authenticating. Prompts expire after 90 seconds. Answers go to the `askpass` helper through an anonymous pipe. An unencrypted key needs no passphrase. Direct login bypasses the agent; the plugin does not save credentials.
4. Reopen the panel to check status or click **Отключить** (Disconnect). A connected status means SSH and the listeners are up, not that the service behind them is healthy. Unexpected disconnects trigger a desktop notification. Network loss can take several keepalive intervals to detect.

## Privacy and removal

Profiles include host, ports, username and key path in `profiles.json` (0600) under Noctalia’s plugin data directory. Host and port information may appear in notifications. OpenSSH uses your trusted configuration and may update `known_hosts`. Each manual connection reads effective settings with `ssh -G` before starting SSH. This can run `Match exec` twice; the connection can also execute a configured `ProxyCommand`. Strict host key checking (`yes`) stays strict. For more permissive settings the plugin requests confirmation instead of silently trusting new keys. Configured forwards are cleared before the requested ports are added over a private control socket.

Connections run as transient user services, independent of the panel. **Disconnect before disabling or removing the plugin**. Check `systemctl --user list-units 'noctalia-tunnel-*.service'`, remove the shortcut, run `noctalia msg plugins disable rez1ce/ssh-tunnels`, then remove only the symlink you created. This does not erase your profiles.

## Russian

Установи плагин командами из раздела Install, затем добавь «SSH-туннели» в быстрые действия Control Center.

Control Center → Главная → значок терминала в быстрых действиях. Отдельная команда: `noctalia msg panel-toggle rez1ce/ssh-tunnels:panel`. Встроенная вкладка «Сеть» не имеет слота для плагинов.

Укажи хост или алиас OpenSSH, при необходимости с портом (`dev:2222`, `[::1]:22`). Порты: `8188, 8080:80` означает 127.0.0.1:8188 → 127.0.0.1:8188 и 127.0.0.1:8080 → 127.0.0.1:80 на стороне сервера. Это TCP. Логин и ключ можно не указывать. Для файла в ~/.ssh достаточно имени; для другого каталога — абсолютный путь. Вводится имя файла, не текст ключа.

«Сохранить» не подключает. После нажатия «Подключить» оставь панель открытой для ввода пароля или фразы ключа. Ответ передаётся по анонимному каналу. На ввод есть 90 секунд. При первом подключении сверь отпечаток сервера. Пароль и фраза не сохраняются; ключ без шифрования не требует ввода. Прямой вход не использует ssh-agent. Для работы нужен доверенный ~/.ssh/config: как и стандартный ssh, клиент может выполнять указанные там ProxyCommand и Match exec. Встроенные в конфиг пробросы не добавляются.

Статус «Подключён» означает, что SSH поднят и локальные порты открыты, а не что приложение на сервере отвечает. При потере сети keepalive выявляет обрыв не мгновенно. Отключение вручную — без уведомления. Повторных подключений нет. Данные профилей: profiles.json в noctalia.pluginDataDir(), права 0600. Отключи туннели перед удалением плагина: временные пользовательские службы живут независимо от панели. Проверка: `systemctl --user list-units 'noctalia-tunnel-*.service'`.

Проверки из каталога проекта:

    noctalia plugins lint ssh-tunnels
    lua test_ui.lua
    /usr/bin/python3 -B -m unittest -v
    /usr/bin/python3 -B smoke.py

Последний тест запускает изолированный непривилегированный sshd на loopback с временными ключами, на запросы SSH отвечает тест, уведомления перехватываются. Нужны Linux, OpenSSH, systemd --user; для рабочего интерфейса — notify-send и доступ к /proc для своих процессов.
