-- Falling snow over the battle view, and red and green nano particles. It draws for one player only and never touches the
-- match. The flakes live on the map and not on the screen, so they drift past as the camera moves; the near ones pass
-- faster than the far ones.

-- How many flakes a 640 by 480 screen has; a larger one has more, up to MOST.
local FLAKES, MOST = 260, 1400

local sin, floor, random = math.sin, math.floor, math.random
local flakes = {}
local clock = 0
local wind = 0
local white, pale, grey, red, green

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

Mod.on("DrawWorld", function(view)
  if not white then
    white, pale, grey = Draw.colour(255, 255, 255), Draw.colour(215, 225, 240), Draw.colour(160, 175, 200)
    red, green = Draw.colour(255, 0, 0), Draw.colour(0, 230, 0)
  end
  Draw.nano(red, green, white, green, red)

  local left, top = view.left, view.top
  local w, h = view.right - left, view.bottom - top
  local want = math.min(MOST, floor(FLAKES * w * h / (512 * 416)))
  while #flakes < want do flakes[#flakes + 1] = flake(w, h) end
  while #flakes > want do flakes[#flakes] = nil end

  -- the game stands still while paused, and so does the snow
  local steps = view.steps
  clock = clock + steps
  wind = 0.5 * sin(clock * 0.004) + 0.3 * sin(clock * 0.0113)

  local fill, pixel = Draw.fill, Draw.pixel
  for i = 1, #flakes do
    local f = flakes[i]
    f.y = (f.y + f.fall * steps) % h
    f.x = (f.x + wind * (0.5 + f.depth) * steps) % w
    local by = 0.75 + 0.5 * f.depth
    local x = left + floor((f.x + f.sway * 4 * sin(clock * f.pace + f.turn) - view.x * by) % w)
    local y = top + floor((f.y - view.y * by) % h)
    if f.depth > 0.8 then
      -- a near flake is a small cross
      fill(x, y - 1, x + 1, y + 2, white)
      fill(x - 1, y, x + 2, y + 1, white)
    elseif f.depth > 0.4 then
      fill(x, y, x + 2, y + 2, pale)
    else
      pixel(x, y, grey)
    end
  end
end)
