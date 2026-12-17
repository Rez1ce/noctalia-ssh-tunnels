-- Exercise Noctalia entry callbacks without controlling the desktop.
local tree, args, reply, opened, active, closed, tick
ui = setmetatable({}, {__index = function(_, kind)
  return function(p, children) p.kind, p.children = kind, children; return p end
end})
noctalia = {
  pluginDir = function() return '/test' end, pluginDataDir = function() return '/state' end,
  json = {decode = function(x) return x end},
  runAsync = function(a, cb) args = a; cb({exitCode=0, stdout=reply}); return true end,
  setUpdateInterval = function() end, togglePanel = function(p) opened = p end,
}
shortcut = {setLabel=function() end, setIcon=function() end, setActive=function(b) active=b end}
panel = {render=function(t) tree=t end, close=function() closed=true end,
         setWantsSecondTicks=function(b) tick=b end}
local function find(id, node)
  node = node or tree
  if node.key == id or node.text == id then return node end
  for _, c in ipairs(node.children or {}) do
    local found = find(id, c)
    if found then return found end
  end
end
reply = {}
dofile('plugin/shortcut.luau')
assert(active == false)
reply = {{active='active'}}
update()
assert(active)
onClick()
assert(opened == 'local/ssh-tunnels:panel')
reply = {rows={}}
dofile('plugin/panel.luau')
onOpen('')
assert(args[4]=='list')
find('Добавить').onClick()
find('host').onChange('server')
find('ports').onChange('8000')
reply = {error='Ошибка'}
find('Сохранить').onClick()
assert(find('Ошибка') and args[4]=='save' and args[6]=='server' and args[7]=='8000')
local row = {host='server',ports='8000', user='', key='', state='off', id='abc'}
reply = {rows={row}}
find('Сохранить').onClick()
assert(not tick and not closed)
row.state = 'activating'
find('Подключить').onClick()
assert(args[4]=='start' and args[5]=='abc' and closed)
row.state = 'active'
onOpen('')
assert(tick and find('Подключён'))
row.state = 'off'
find('Отключить').onClick()
assert(args[4]=='stop')
find('edit-abc').onClick()
assert(find('host').value=='server')
find('Отмена').onClick()
find('delete-abc').onClick()
reply = {rows={}}
find('Удалить').onClick()
assert(args[4]=='delete' and not find('edit-abc'))
print('shortcut, create, validation, manual start/stop, edit, delete OK')
