-- Hyprland 0.57's FOCUS_REASON_FFM denotes focus that follows the pointer.
local focus_follows_mouse = 1

-- Hyprland draws floating overlays over a maximized window until they are lowered.
local function restack_focused_window(window, reason)
  if not window or not window.workspace or window.pinned or not o.has_tag(window, "omarchy-floating-workspace") then
    return
  end

  local windows = hl.get_workspace_windows(tostring(window.workspace.id))
  if window.fullscreen == 1 then
    for i = #windows, 1, -1 do
      local other = windows[i]
      -- Leave independently floating overlays, such as dialogs, above their app.
      if other.address ~= window.address and other.floating and not other.pinned
        and other.allowed_over_fullscreen and o.has_tag(other, "omarchy-mode-floated") then
        hl.dispatch(hl.dsp.window.alter_zorder({ window = other, mode = "bottom" }))
      end
    end
  elseif window.floating and window.fullscreen == 0 then
    -- Ordinary windows keep their order on hover. An overlay on a maximized
    -- window also needs its input order to match the order it is drawn in.
    if reason == focus_follows_mouse then
      local has_maximized_window = false
      for _, other in ipairs(windows) do
        if other.fullscreen == 1 then
          has_maximized_window = true
          break
        end
      end
      if not has_maximized_window then return end
    end
    hl.dispatch(hl.dsp.window.alter_zorder({ window = window, mode = "top" }))
  end

  -- Restacking may move focus when Hyprland rechecks the window under the pointer.
  local active = hl.get_active_window()
  if not active or active.address ~= window.address then
    hl.dispatch(hl.dsp.focus({ window = "address:" .. window.address }))
  end
end

hl.on("window.active", restack_focused_window)
hl.on("config.reloaded", function()
  restack_focused_window(hl.get_active_window())
end)
