local f, defs = 0, {}
for i = 1, 400 do local d = UnitDefs[i] if not d then break end defs[d.unitname:upper()] = i end
local function ease(t) t = math.max(0, math.min(1, t)) return t * t * (3 - 2 * t) end
-- the camera glides from one place to another between two frames
local function glide(a, b, from, to)
  local t = ease((f - from) / (to - from))
  UI.camera(math.floor(a[1] + (b[1] - a[1]) * t + 0.5), math.floor(a[2] + (b[2] - a[2]) * t + 0.5))
end
local function all(name, own)
  local out, u = {}, View.units({ "id", "type", "own", "x", "z" })
  for i = 1, u.n do
    if u.own[i] == own and (not name or UnitDefs[u.type[i]].unitname:upper() == name) then out[#out + 1] = { id = u.id[i], x = u.x[i], z = u.z[i], name = UnitDefs[u.type[i]].unitname:upper() } end
  end
  table.sort(out, function(a, b) return a.id < b.id end)
  return out
end
local function ids(list) local o = {} for i, u in ipairs(list) do o[i] = u.id end return o end
local function cell(x) return x // 16 end
Client.on("frame", function()
  f = f + 1
  glide({ 560, 1010 }, { 760, 1010 }, 70, 330)
  if f == 200 then local l = {} for _, u in ipairs(all(nil, true)) do if u.name ~= 'ARMCOM' then l[#l + 1] = u.id end end UI.select(l) end
  if f == 8 then
    for _, u in ipairs(all(nil, true)) do if u.name ~= "ARMCOM" then Order.give({ u.id }, 2, u.x + 560, 0, u.z - 30, nil, false) end end
  end
end)
