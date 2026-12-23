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
  glide({ 700, 960 }, { 745, 960 }, 60, 330)
  if f == 105 then
    local c, foe = {}, all(nil, false)
    for _, u in ipairs(all("ARMCOM", true)) do if u.x < 830 then c[1] = u.id end end
    local best for _, e in ipairs(foe) do if e.x < 1000 and (not best or e.x < best.x) then best = e end end
    Order.give(c, 4, best.x, 0, best.z, best.id, false)
  end
  if f % 30 == 0 then local n = 0 for _, e in ipairs(all(nil, false)) do if e.x < 1100 and e.x > 600 then n = n + 1 end end Client.log("t" .. f .. "=" .. n) end
end)
