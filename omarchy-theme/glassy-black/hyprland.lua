local active_border = "rgb(b3b3b3)"
local inactive_border = "rgb(505050)"

hl.config({
  general = {
    gaps_in = 3,
    gaps_out = 0,
    border_size = 1,
    col = {
      active_border = active_border,
      inactive_border = inactive_border,
    },
  },
  decoration = {
    rounding = 12,
  },
  group = {
    col = {
      border_active = active_border,
      border_inactive = inactive_border,
    },
  },
})

hl.window_rule({
  match = { float = false, workspace = "w[tv1]" },
  border_size = 0,
})

require("default.hypr.glass")()

hl.layer_rule({
  match = { namespace = "^(omarchy-keyboard-panel|omarchy-menu|omarchy-emojis|omarchy-clipboard|omarchy-dock-apps|omarchy-notifications|omarchy-osd)$" },
  blur = true,
  ignore_alpha = 0.3,
})

hl.layer_rule({
  match = { namespace = "^(omarchy-bar|omarchy-dock)$" },
  blur_popups = true,
})
