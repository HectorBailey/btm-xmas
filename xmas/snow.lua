-- Falling snow over the battle view, and red and green nano particles. It draws for one player only and never touches the
-- match. The flakes live on the map and not on the screen, so they drift past as the camera moves; the near ones pass
-- faster than the far ones.

-- How many flakes a 640 by 480 screen has; a larger one has more, up to MOST.
local FLAKES, MOST = 260, 1400

local sin, floor, random = math.sin, math.floor, math.random
local flakes = {}
local clock = 0
local wind = 0
local last = Client.startTick
-- places in the game's palette
local WHITE, PALE, GREY, RED, GREEN = 255, 224, 114, 249, 250

Draw.nano({ RED, GREEN, WHITE, GREEN, RED })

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
  local want = math.min(MOST, floor(FLAKES * w * h / (512 * 416)))
  while #flakes < want do flakes[#flakes + 1] = flake(w, h) end
  while #flakes > want do flakes[#flakes] = nil end

  -- the game stands still while paused, and so does the snow
  local tick = Client.tick()
  local steps = tick - last
  last = tick
  clock = clock + steps
  wind = 0.5 * sin(clock * 0.004) + 0.3 * sin(clock * 0.0113)

  -- the flakes of each look together, as one call can draw many squares
  local near, mid, far = { {}, {}, {} }, { {}, {}, {} }, { {}, {}, {} }
  for i = 1, #flakes do
    local f = flakes[i]
    f.y = (f.y + f.fall * steps) % h
    f.x = (f.x + wind * (0.5 + f.depth) * steps) % w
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
