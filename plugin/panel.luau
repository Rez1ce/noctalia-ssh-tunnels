local rows, draft, deleting, message
local draw
local requestId = 0
local pending = false
local script = noctalia.pluginDir() .. "/tunnels.py"
local data = noctalia.pluginDataDir()

local function request(action, ...)
    if pending and action == "list" then return end
    if pending == "write" then return end
    requestId = requestId + 1
    local id = requestId
    pending = action == "list" and "read" or "write"
    local function done(result)
        if id ~= requestId then return end
        pending = false
        local dataOut = result.exitCode == 0 and noctalia.json.decode(result.stdout)
        if not dataOut or not dataOut.rows then
            message = dataOut and dataOut.error or "Не удалось прочитать состояние SSH"
        else
            rows, message = dataOut.rows, nil
            if action ~= "list" then draft, deleting = nil, nil end
            -- Let the OpenSSH prompt take keyboard focus.
            if action == "start" then panel.close(); return end
        end
        draw()
    end
    if not noctalia.runAsync({"/usr/bin/python3", script, data, action, ...}, done, 7000) then
        done({exitCode = -1})
    end
end

local function label(text, color, size)
    return ui.label({text=text, color=color or "on_surface_variant", fontSize=size or 13, maxLines=1, maxWidth=428})
end

local function button(text, fn, variant)
    return ui.button({text=text, onClick=fn, variant=variant or "ghost", controlSize="sm"})
end

local function cancel()
    draft, deleting, message = nil, nil, nil
    draw()
end

local function edit(p)
    draft = {id=p.id or "", host=p.host or "", ports=p.ports or "", user=p.user or "", key=p.key or ""}
    deleting, message = nil, nil
    draw()
end

local function form(body)
    local function field(key, title, hint)
        table.insert(body, ui.column({gap=4}, {
            label(title),
            ui.input({key=key, value=draft[key], focus=key=="host", placeholder=hint,
                controlSize="sm", onChange=function(v) if draft then draft[key]=v end end}),
        }))
    end
    field("host", "Хост или алиас · порт SSH необязателен", "server:22")
    field("ports", "Порты · локальный:удалённый или один для обоих", "8188, 8080:80")
    field("user", "Пользователь", "Из ~/.ssh/config или текущий")
    field("key", "Ключ · имя в ~/.ssh или путь", "Автоматически — config и стандартные ключи")
    table.insert(body, label("Пароль или фразу ключа запросит SSH при подключении."))
    table.insert(body, ui.row({gap=8, justify="end"}, {
        button("Отмена", cancel),
        button("Сохранить", function()
            request("save", draft.id, draft.host, draft.ports, draft.user, draft.key)
        end, "primary"),
    }))
end

local function card(p)
    local off, up = p.state == "off", p.state == "active"
    local title = (p.user ~= "" and (p.user .. "@") or "") .. p.host
    local status = off and "Отключён" or up and "Подключён" or
        (p.state == "deactivating" and "Отключение…" or "Подключение…")
    local color = off and "on_surface_variant" or up and "primary" or "tertiary"
    local actions = {ui.box({width=8,height=8,radius=4,fill=color}), label(status, color), ui.spacer({flexGrow=1})}
    if deleting == p.id then
        actions = {label("Удалить профиль?"), ui.spacer({flexGrow=1}), button("Отмена", cancel),
            button("Удалить", function() request("delete", p.id) end, "destructive")}
    else
        if off then
            table.insert(actions, ui.button({key="edit-"..p.id, glyph="pencil", tooltip="Изменить", variant="ghost",
                controlSize="sm", onClick=function() edit(p) end}))
            table.insert(actions, ui.button({key="delete-"..p.id, glyph="trash", tooltip="Удалить", variant="ghost",
                controlSize="sm", onClick=function() deleting=p.id; draw() end}))
        end
        if p.state ~= "deactivating" then
            table.insert(actions, button(off and "Подключить" or up and "Отключить" or "Отменить",
                function() request(off and "start" or "stop", p.id) end, off and "primary" or "outline"))
        end
    end
    return ui.column({key=p.id, gap=5, padding=12, radius=14, fill="surface_container_high",
        tooltip=title .. " · " .. p.ports}, {
        label(title, "on_surface", 16), label("127.0.0.1  ·  " .. p.ports),
        ui.row({gap=6, align="center"}, actions),
    })
end

draw = function()
    local title = draft and (draft.id == "" and "Новый туннель" or "Изменить туннель") or "SSH-туннели"
    local head = {ui.glyph({name="terminal-2", size=21, color="primary"}),
        ui.label({text=title, fontWeight="bold", fontSize=18, flexGrow=1})}
    if not draft then table.insert(head, button("Добавить", function() edit({}) end, "secondary")) end
    table.insert(head, ui.button({glyph="close", tooltip="Закрыть", variant="ghost", controlSize="sm",
        onClick=function() panel.close() end}))
    local nodes = {ui.row({gap=8, align="center"}, head)}
    if message then table.insert(nodes, label(message, "error")) end
    local body, live = {}, false
    if draft then
        form(body)
    elseif not rows then
        table.insert(body, label(message and "Проверь доступ к systemd --user" or "Загрузка…"))
    elseif #rows == 0 then
        table.insert(body, ui.column({padding=24, gap=10, align="center", fill="surface_container_high", radius=14}, {
            ui.glyph({name="key", size=30, color="primary"}), label("Здесь пока нет туннелей", "on_surface", 16),
            label("Добавь профиль, затем нажми «Подключить»."),
            label("Автоподключения нет."),
        }))
    else
        for _, p in ipairs(rows) do
            table.insert(body, card(p))
            if p.state ~= "off" then live = true end
        end
    end
    panel.setWantsSecondTicks(live and not deleting or false)
    table.insert(nodes, ui.scroll({key=draft and "form" or "list", gap=10, flexGrow=1}, body))
    panel.render(ui.column({gap=12, padding=16, flexGrow=1}, nodes))
end

function onOpen()
    rows, draft, deleting, message, pending = nil, nil, nil, nil, false
    draw()
    request("list")
end

function update()
    if not draft and not deleting then request("list") end
end

function onClose()
    requestId = requestId + 1
    pending = false
end
