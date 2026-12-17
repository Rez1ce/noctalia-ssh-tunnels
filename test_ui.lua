-- Exercise Noctalia entry callbacks without controlling the desktop.
local tree, args, reply, opened, active, closed, tick
ui = setmetatable({}, {__index = function(_, kind)
  return function(p, children) p.kind, p.children = kind, children; return p end
end})
local packet, pipe, q
noctalia = {
  readFile = function() return q end,
  tr = function(k) return k end,
  writeFile = function(path, value) pipe, packet = path, value; return true end,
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
  if (node.key == id and node.kind ~= "scroll") or (node.text == id and id ~= "host" and id ~= "ports") then return node end
  for _, c in ipairs(node.children or {}) do
    local found = find(id, c)
    if found then return found end
  end
end
reply = {}
dofile('ssh-tunnels/shortcut.luau')
assert(active == false)
reply = {{active='active'}}
update()
assert(active)
onClick()
assert(opened == 'rez1ce/ssh-tunnels:panel')
reply = {rows={}}
dofile('ssh-tunnels/panel.luau')
onOpen('')
assert(args[4]=='list')
find('add').onClick()
find('host').onChange('server')
find('ports').onChange('8000')
reply = {error='bad-host'}
find('save').onClick()
assert(find('bad-host') and args[4]=='save' and args[6]=='server' and args[7]=='8000')
local row = {host='server',ports='8000', user='', key='', state='off', id='abc'}
reply = {rows={row}}
find('save').onClick()
assert(not tick and not closed)
row.state = 'activating'
find('connect').onClick()
assert(args[4]=='start' and args[5]=='abc' and not closed and tick)
q = {pid=42,fd=4,id=string.rep('d',32),kind='secret',text='Password:'}
row.prompt = q
update()
assert(find(q.id).password)
find(q.id).onChange('fixture')
update()
find('submit').onClick()
assert(pipe=='/proc/42/fd/4' and packet==q.id..':fixture\n')
assert(not string.find(table.concat(args,' '),'fixture'))
update()
assert(not find(q.id))
q.id = string.rep('e',32)
update()
find('submit').onClick()
assert(packet==q.id..':\n')
q.id = string.rep('f',32)
update()
find('cancel').onClick()
assert(packet==q.id..'\n')
q.id, q.kind = string.rep('a',32), 'confirm'
update()
find('accept').onClick()
assert(packet==q.id..':yes\n')
q.id = string.rep('c',32)
update()
onClose()
assert(packet==q.id..'\n')
row.prompt = nil
row.state = 'active'
onOpen('')
assert(tick and find('up'))
row.state = 'off'
find('disconnect').onClick()
assert(args[4]=='stop')
find('edit-abc').onClick()
assert(find('host').value=='server')
find('cancel').onClick()
find('delete-abc').onClick()
reply = {rows={}}
find('delete').onClick()
assert(args[4]=='delete' and not find('edit-abc'))
print('shortcut, create, validation, manual start/stop, edit, delete OK')
