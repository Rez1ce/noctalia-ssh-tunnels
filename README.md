# SSH Tunnels for Noctalia

Open local TCP forwards from **Control Center → Home**. Save a host once, then connect when you need it. Saving a profile, logging in, and losing a connection never trigger a new SSH connection.

The panel is in **Russian**. [Инструкция на русском](#по-русски) · [MIT](LICENSE)

## Install

Tested on Noctalia 5.8.0 on Linux. Requires a graphical `systemd --user` session, OpenSSH `ssh`, `python3`, `systemd-run`, `systemctl`, `zenity` and `notify-send` in `/usr/bin`. No Python packages are needed. The user manager needs access to the display and session bus.

This is a manual installation, not a store release. Review the [plugin files](plugin/) first: Noctalia plugins run as your user.

```sh
git clone https://github.com/Rez1ce/noctalia-ssh-tunnels.git
cd noctalia-ssh-tunnels
plugins="${XDG_DATA_HOME:-$HOME/.local/share}/noctalia/plugins"
mkdir -p "$plugins"
ln -sT "$PWD/plugin" "$plugins/ssh-tunnels"
noctalia msg config-reload
noctalia msg plugins enable local/ssh-tunnels
```

Keep the checkout in place. In **Settings → Control Center**, add **SSH-туннели** (`local/ssh-tunnels:ssh`) to the Home shortcuts. Alternatively, open the panel directly:

```sh
noctalia msg panel-toggle local/ssh-tunnels:panel
```

## Usage

1. Click **Добавить** (Add). Enter a host or SSH alias, e.g. `dev:2222`. Leave user and key blank to use OpenSSH defaults and `~/.ssh/config`. A key filename is relative to `~/.ssh`; an absolute path also works. Never paste key contents.
2. Enter `5432, 8080:80` to forward local port 5432 to the same port on the server and 8080 to port 80. Both ends use `127.0.0.1`. Click **Сохранить** (Save).
3. Click **Подключить** (Connect). Verify the host fingerprint on first use. OpenSSH prompts through Zenity for a password or key passphrase when required. An unencrypted key needs no passphrase. Direct login bypasses the agent; the plugin does not save credentials.
4. Reopen the panel to check status or click **Отключить** (Disconnect). A connected status means SSH and the listeners are up, not that the service behind them is healthy. Unexpected disconnects trigger a desktop notification. Network loss can take several keepalive intervals to detect.

## Privacy and removal

Profiles include host, ports, username and key path in `profiles.json` (0600) under Noctalia’s plugin data directory. Host and port information may appear in notifications. OpenSSH uses your trusted configuration and may update `known_hosts`. Each manual connection reads effective settings with `ssh -G` before starting SSH. This can run `Match exec` twice; the connection can also execute a configured `ProxyCommand`. Strict host key checking (`yes`) stays strict. For more permissive settings the plugin requests confirmation instead of silently trusting new keys. Configured forwards are cleared before the requested ports are added over a private control socket.

Connections run as transient user services, independent of the panel. **Disconnect before disabling or removing the plugin**. Check `systemctl --user list-units 'noctalia-ssh-*.service'`, remove the shortcut, run `noctalia msg plugins disable local/ssh-tunnels`, then remove only the symlink you created. This does not erase your profiles.

## По-русски

Установи плагин командами из раздела Install, затем добавь «SSH-туннели» в быстрые действия Control Center.

Control Center → Главная → значок терминала в быстрых действиях. Отдельная команда: `noctalia msg panel-toggle local/ssh-tunnels:panel`. Встроенная вкладка «Сеть» не имеет слота для плагинов.

Укажи хост или алиас OpenSSH, при необходимости с портом (`dev:2222`, `[::1]:22`). Порты: `8188, 8080:80` означает 127.0.0.1:8188 → 127.0.0.1:8188 и 127.0.0.1:8080 → 127.0.0.1:80 на стороне сервера. Это TCP. Логин и ключ можно не указывать. Для файла в ~/.ssh достаточно имени; для другого каталога — абсолютный путь. Вводится имя файла, не текст ключа.

«Сохранить» не подключает. «Подключить» закрывает панель для системного запроса OpenSSH через Zenity. При первом подключении сверь отпечаток сервера. Пароль и фраза не сохраняются; ключ без шифрования не требует ввода. Прямой вход не использует ssh-agent. Для работы нужен доверенный ~/.ssh/config: как и стандартный ssh, клиент может выполнять указанные там ProxyCommand и Match exec. Встроенные в конфиг пробросы не добавляются.

Статус «Подключён» означает, что SSH поднят и локальные порты открыты, а не что приложение на сервере отвечает. При потере сети keepalive выявляет обрыв не мгновенно. Отключение вручную — без уведомления. Повторных подключений нет. Данные профилей: profiles.json в noctalia.pluginDataDir(), права 0600. Отключи туннели перед удалением плагина: временные пользовательские службы живут независимо от панели. Проверка: `systemctl --user list-units 'noctalia-ssh-*.service'`.

Проверки из каталога проекта:

    noctalia plugins lint plugin
    lua test_ui.lua
    /usr/bin/python3 -B -m unittest -v
    /usr/bin/python3 -B smoke.py

Последний тест запускает изолированный непривилегированный sshd на loopback с временными ключами, диалоги и уведомления заменены тестовыми обработчиками. Нужны Linux, OpenSSH, systemd --user; для рабочего интерфейса — Zenity и notify-send.
