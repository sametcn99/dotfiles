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

-- Run sync-glass.py after changing the shared opacity.
local glass_opacity = 0.70
local glass_color = ("rgba(000000%02x)"):format(math.floor(glass_opacity * 255 + 0.5))
o.window(".*", { opacity = ("%.2f %.2f %.2f"):format(glass_opacity, glass_opacity, glass_opacity) })

-- Keep web content opaque in Google Chrome, including fullscreen and popups.
o.window("(google-chrome(-stable|-beta|-unstable)?|[Cc]hrome)", {
  opacity = "1 override 1 override 1 override",
  no_blur = true,
})

-- Omarchy sets up the floating title bars after loading the theme.
hl.on("config.reloaded", function()
  if not (hl.plugin and hl.plugin.hyprbars) then
    return
  end

  hl.config({
    plugin = {
      hyprbars = {
        bar_color = glass_color,
        bar_color_inactive = glass_color,
        bar_blur = true,
      },
    },
  })
end)

hl.layer_rule({
  match = { namespace = "^(omarchy-bar|omarchy-keyboard-panel|omarchy-menu|omarchy-emojis|omarchy-clipboard|omarchy-dock-apps|omarchy-notifications|kudos-notifications-toast|omarchy-osd|omarchy-reminders|omarchy-network-qr)$" },
  blur = true,
  ignore_alpha = 0.3,
})

hl.layer_rule({
  match = { namespace = "^(omarchy-bar|omarchy-dock)$" },
  blur_popups = true,
})
