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
local images = {}
for shape = 1, 4 do
  for level = 1, 12 do images[shape * 16 + level] = Image.gaf("anims/xmassnow.gaf", "snow" .. shape, level - 1) end
end
local half_w, half_h = Image.size(images[17])
half_w, half_h = half_w // 2, half_h // 2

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
  if x >= width or z >= depth then return 0 end
  local h = Map.height(x, z)
  local low, high = h, h
  for k = 0, 3 do
    -- a place off the map has the height of its edge
    local n = Map.height(x + (k == 0 and 32 or k == 1 and -32 or 0), z + (k == 2 and 32 or k == 3 and -32 or 0))
    low, high = min(low, n), max(high, n)
  end
  -- a patch reaches over its neighbours, so one beside the water stays away too
  if low < sea then return 0 end
  local need = floor(0.7 * drift(i, j, 7) + 0.3 * drift(i + 77, j + 31, 2) + 3 * max(0, high - low - 10))
  if need > 255 then return 0 end
  return 1 | x << 1 | (z - h // 2 + 256) << 17 | need << 33 | (r % 4 + 1) << 41
end

-- The pictures' own pixels, to know where there is snow and where the ground shows through: where each picture's begin in the file.
local file, pixels = Client.file("anims/xmassnow.gaf"), {}
for shape = 1, 4 do
  local entry = string.unpack("<I4", file, 13 + 4 * (shape - 1))
  for level = 1, 12 do
    local frame = string.unpack("<I4", file, entry + 41 + 8 * (level - 1))
    pixels[shape * 16 + level] = string.unpack("<I4", file, frame + 17) + 1
  end
end
local full_w, full_h = 2 * half_w, 2 * half_h
local CLEAR = 9

-- whether snow lies on a pixel of the map's flat picture, where the ground is this high
local cover = 0
local function snow(x, y, high)
  -- a patch reaches this far around its middle, which is 8 to 23 pixels into its square
  local i0, i1 = max(0, (x - half_w - 23) // APART), (x + half_w - 8) // APART
  -- and is drawn further up by half the ground's height, which is much the same all over it
  local down = y + high // 2
  local j0, j1 = max(0, (down - half_h - 31) // APART), (down + half_h) // APART
  for j = j0, j1 do
    for i = i0, i1 do
      local p = kept[j * 4096 + i]
      if p and p ~= 0 then
        local u, v = x - (p >> 1 & 65535) + half_w, y - (p >> 17 & 65535) + 256 + half_h
        if u >= 0 and u < full_w and v >= 0 and v < full_h then
          local level = floor(min(12, (cover - (p >> 33 & 255)) // 9 + 1))
          if level > 0 and file:byte(pixels[(p >> 41) * 16 + level] + v * full_w + u) ~= CLEAR then return true end
        end
      end
    end
  end
  return false
end

Client.on("drawground", function()
  local view = UI.state()
  if not width then
    width, depth, sea = Map.size()
    width, depth = 16 * width, 16 * depth
  end
  cover = FIRST + (DEEP - FIRST) * min(1, Client.tick() / LONG)
  local vx, vy = view.viewX - view.scrollX - half_w, view.viewY - view.scrollZ - half_h
  local w, h = view.viewW, view.viewH
  local i0, i1 = max(0, (view.scrollX - 48) // APART), min(width // APART - 1, (view.scrollX + w + 48) // APART)
  -- high ground is drawn up to 127 pixels further up
  local j0, j1 = max(0, (view.scrollZ - 48) // APART), min(depth // APART - 1, (view.scrollZ + h + 176) // APART)

  if count > 24000 then
    kept, count = {}, 0
    collectgarbage()
  end
  local fresh = 0
  -- where each picture goes, so that one call lays all of its patches
  local xs, ys = {}, {}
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
          local k = (p >> 41) * 16 + floor(level)
          local x = xs[k]
          if not x then
            x = {}
            xs[k], ys[k] = x, {}
          end
          local n = #x + 1
          x[n], ys[k][n] = (p >> 1 & 65535) + vx, (p >> 17 & 65535) - 256 + vy
        end
      end
    end
  end
  for k, x in pairs(xs) do Draw.images(images[k], x, ys[k]) end
  -- xmas/tracks.lua, when it is on
  if Tracks then Tracks(view, view.viewX - view.scrollX, view.viewY - view.scrollZ, snow) end
end)
