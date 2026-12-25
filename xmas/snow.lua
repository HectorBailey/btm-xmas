-- Falling snow over the battle view. It draws for one player only and never touches the
-- match. The flakes live on the map and not on the screen, so they drift past as the camera moves; the near ones pass
-- faster than the far ones.

-- How many flakes a 640 by 480 screen has; a larger one has more, up to MOST.
local FLAKES, MOST = 260, 1400
-- The milliseconds without a tick after which the game counts as paused.
local PAUSED = 500
-- The pixels a tick that the match's wind moves a flake in the middle distance, for each unit of it. A strong wind is about 6000.
local BLOW = 0.0004

local sin, floor, min, max, random = math.sin, math.floor, math.min, math.max, math.random
local flakes = {}
local clock = 0
-- across and down the map, in pixels a tick
local wind_x, wind_z = 0, 0
local last, moved, before = Client.startTick, 0, nil
-- places in the game's palette
local WHITE, PALE, GREY = 255, 224, 114

local function flake(w, h)
  -- depth from 0 (far, small and slow) to 1 (near)
  local depth = random() ^ 1.6
  return {
    x = random() * w,
    y = random() * h,
    depth = depth,
    fall = 0.7 + 1.5 * depth,
    sway = 0.4 + 1.1 * random(),
    pace = 0.02 + 0.04 * random(),
    turn = random() * 6.283,
  }
end

Client.on("drawworld", function()
  local view = UI.state()
  local left, top, w, h = view.viewX, view.viewY, view.viewW, view.viewH
  local want = min(MOST, floor(FLAKES * w * h / (512 * 416)))
  while #flakes < want do flakes[#flakes + 1] = flake(w, h) end
  while #flakes > want do flakes[#flakes] = nil end

  -- The snow falls by the clock and not by the game's ticks. A player who joined another's match plays a tick when the network
  -- brings it, so that a frame may have none and the next one two, and the snow would jitter. It stands still when the game
  -- has for a while, as it does when paused.
  local now, tick = Client.time(), Client.tick()
  if tick ~= last then last, moved = tick, now end
  local steps = now - moved < PAUSED and min(now - (before or now), 200) * 30 / 1000 or 0
  before = now
  clock = clock + steps

  -- the wind that turns the match's wind generators, in a btm that tells scripts of it, and else a light breeze
  local to_x, to_z = 0.5 * sin(clock * 0.004) + 0.3 * sin(clock * 0.0113), 0
  if View.wind then
    local _, _, x, z = View.wind()
    to_x, to_z = BLOW * x, BLOW * z
  end
  -- the match's wind turns all at once, and the snow follows in a second or two
  local ease = min(1, steps / 45)
  wind_x, wind_z = wind_x + (to_x - wind_x) * ease, wind_z + (to_z - wind_z) * ease

  -- the flakes of each look together, as one call can draw many squares
  local near, mid, far = { {}, {}, {} }, { {}, {}, {} }, { {}, {}, {} }
  for i = 1, #flakes do
    local f = flakes[i]
    local much = 0.5 + f.depth
    -- a wind up the map holds the flakes back, but they never rise
    f.y = (f.y + max(0.4 * f.fall, f.fall + 0.5 * wind_z * much) * steps) % h
    f.x = (f.x + wind_x * much * steps) % w
    local by = 0.75 + 0.5 * f.depth
    local x = left + floor((f.x + f.sway * 4 * sin(clock * f.pace + f.turn) - view.scrollX * by) % w)
    local y = top + floor((f.y - view.scrollZ * by) % h)
    local to = f.depth > 0.8 and near or f.depth > 0.4 and mid or far
    local n = #to[1] + 1
    to[1][n], to[2][n], to[3][n] = x, y, to == near and WHITE or to == mid and PALE or GREY
  end
  Draw.dots(far[1], far[2], far[3], 1)
  Draw.dots(mid[1], mid[2], mid[3], 2)
  Draw.dots(near[1], near[2], near[3], 3)
end)
