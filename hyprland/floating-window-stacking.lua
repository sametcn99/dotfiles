-- Hyprland draws floating overlays over a maximized window until they are lowered.
hl.on("window.active", function(window)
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
    for _, other in ipairs(windows) do
      if other.fullscreen == 1 then
        hl.dispatch(hl.dsp.window.alter_zorder({ window = window, mode = "top" }))
        break
      end
    end
  end

  -- Restacking may move focus when Hyprland rechecks the window under the pointer.
  local active = hl.get_active_window()
  if not active or active.address ~= window.address then
    hl.dispatch(hl.dsp.focus({ window = "address:" .. window.address }))
  end
end)
