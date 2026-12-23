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
  glide({ 600, 930 }, { 630, 935 }, 60, 330)
  if f >= 40 and f % 45 == 40 then
    local foe = all(nil, false)
    for _, u in ipairs(all(nil, true)) do
      if u.name ~= "ARMCOM" then
        local best, far
        for _, e in ipairs(foe) do local d = (e.x - u.x) ^ 2 + (e.z - u.z) ^ 2 if e.x < 1200 and (not far or d < far) then best, far = e, d end end
        if best then Order.give({ u.id }, 3, best.x, 0, best.z, best.id, false) end
      end
    end
  end
end)
