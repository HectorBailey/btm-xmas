-- Snow settling on the ground, under the units and the trees: a dusting at first, deeper over the first minutes of a match.
-- It keeps off the water and thins out on steep rock. Where it lies follows from the map alone, so it stays put as the
-- camera moves. The pictures are made by xmas/features/settle.py: four shapes in twelve depths.

-- The ticks (30 a second) until the snow is at its deepest, and how far it reaches at the start and then (0 to 255).
local LONG, FIRST, DEEP = 30 * 240, 105, 190
-- Patches lie this far apart on the map.
local APART = 32
-- The patches worked out in one frame, so that a jump of the camera is spread over a few.
local FRESH = 1200

local floor, min, max, abs = math.floor, math.min, math.max, math.abs
local width, depth, sea
local kept, count = {}, 0
local names = {}
for shape = 1, 4 do
  for level = 1, 12 do names[shape * 16 + level] = ("anims/xmassnow.gaf:snow%d:%d"):format(shape, level - 1) end
end

local function hash(x, z)
  local h = x * 374761393 + z * 668265263
  h = (h ~ (h >> 13)) * 1274126177
  return ((h ~ (h >> 16)) >> 4) & 255
end

-- smooth noise from 0 to 255, a lattice point every n patches: it gathers the snow into drifts
local function drift(x, z, n)
  local a, b = x // n, z // n
  local u, v = (x % n) / n, (z % n) / n
  u, v = u * u * (3 - 2 * u), v * v * (3 - 2 * v)
  local top = hash(a, b) * (1 - u) + hash(a + 1, b) * u
  local low = hash(a, b + 1) * (1 - u) + hash(a + 1, b + 1) * u
  return top * (1 - v) + low * v
end

-- A patch in one integer: its place in the map's picture, how much snow it takes to show, and its shape. 0: never.
local function patch(i, j)
  local r = hash(i + 911, j + 353)
  local x, z = i * APART + 8 + (r & 15), j * APART + 8 + (r >> 4)
  local h = Ground.height(x, z)
  if not h then return 0 end
  local low, high = h, h
  for k = 0, 3 do
    local n = Ground.height(x + (k == 0 and 32 or k == 1 and -32 or 0), z + (k == 2 and 32 or k == 3 and -32 or 0)) or h
    low, high = min(low, n), max(high, n)
  end
  -- a patch reaches over its neighbours, so one beside the water stays away too
  if low < sea then return 0 end
  local need = floor(0.7 * drift(i, j, 7) + 0.3 * drift(i + 77, j + 31, 2) + 3 * max(0, high - low - 10))
  if need > 255 then return 0 end
  return 1 | x << 1 | (z - h // 2 + 256) << 17 | need << 33 | (r % 4 + 1) << 41
end

Mod.on("DrawGround", function(view)
  if not width then
    width, depth = Ground.size()
    sea = Ground.sea()
  end
  local cover = FIRST + (DEEP - FIRST) * min(1, view.tick / LONG)
  local vx, vy = view.left - view.x, view.top - view.y
  local w, h = view.right - view.left, view.bottom - view.top
  local i0, i1 = max(0, (view.x - 48) // APART), min(width // APART - 1, (view.x + w + 48) // APART)
  -- high ground is drawn up to 127 pixels further up
  local j0, j1 = max(0, (view.y - 48) // APART), min(depth // APART - 1, (view.y + h + 176) // APART)

  if count > 24000 then
    kept, count = {}, 0
    collectgarbage()
  end
  local fresh, sprite = 0, Draw.sprite
  for j = j0, j1 do
    local row = j * 4096
    for i = i0, i1 do
      local p = kept[row + i]
      if not p and fresh < FRESH then
        p = patch(i, j)
        kept[row + i] = p
        fresh, count = fresh + 1, count + 1
      end
      if p and p ~= 0 then
        local level = min(12, (cover - (p >> 33 & 255)) // 9 + 1)
        if level > 0 then
          sprite(names[(p >> 41) * 16 + floor(level)], (p >> 1 & 65535) + vx, (p >> 17 & 65535) - 256 + vy)
        end
      end
    end
  end
end)
