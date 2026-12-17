local pending = false
shortcut.setIcon("terminal-2")
shortcut.setLabel("SSH-туннели")
noctalia.setUpdateInterval(1500)

function update()
    if pending then return end
    pending = true
    local ok = noctalia.runAsync({"/usr/bin/systemctl", "--user", "list-units", "--state=active",
        "-o", "json", "noctalia-ssh-*.service"}, function(r)
        pending = false
        local units = r.exitCode == 0 and noctalia.json.decode(r.stdout) or {}
        shortcut.setActive(#units > 0)
        shortcut.setLabel(#units > 0 and ("SSH · " .. #units) or "SSH-туннели")
    end)
    if not ok then pending = false end
end

function onClick()
    noctalia.togglePanel("local/ssh-tunnels:panel")
end

update()
