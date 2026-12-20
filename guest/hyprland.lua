-- Omarchy's own desktop, key bindings, styling and theme. Henge handles
-- display configuration, the local login and machine provisioning.
dofile(os.getenv("OMARCHY_PATH") .. "/default/hypr/bootstrap.lua")
package.loaded["default.hypr.autostart"] = true
omarchy_monitor_panel_settings = false
omarchy_preinstalled_bindings = false
require("default.hypr.omarchy")
require("hypr.monitors")
require("hypr.input")
require("hypr.bindings")
require("hypr.looknfeel")
require("hypr.autostart")
require("default.hypr.toggles")

local mode = io.open(os.getenv("XDG_RUNTIME_DIR") .. "/henge-mode", "r")
if mode then
  local w, h, scale = mode:read("*n", "*n", "*n")
  mode:close()
  if w and h and scale then
    hl.monitor({ output = "Henge-1", mode = string.format("%dx%d@60", w, h), position = "auto", scale = scale })
  end
end
hl.env("GDK_SCALE", "1")
hl.config({
  input = { accel_profile = "flat", sensitivity = 0 },
  cursor = { no_hardware_cursors = 1, enable_hyprcursor = false },
  animations = { enabled = false },
  decoration = { blur = { enabled = false }, shadow = { enabled = false } },
  misc = { disable_hyprland_logo = true, disable_splash_rendering = true, disable_watchdog_warning = true }
})
-- Global animation settings alone still allocate full-size snapshots on
-- layer teardown. Skip those copies too, especially at Retina resolutions.
hl.layer_rule({ match = { namespace = ".*" }, no_anim = true, animation = "none" })
hl.window_rule({ match = { class = ".*" }, no_anim = true })
-- Keep the helper's dialogs above tiled apps. GTK's first file chooser
-- can request a window taller than a landscape Retina desktop.
o.window("henge-helper", { float = true, center = true })
o.window({ class = "henge-helper", title = "Convert Video to Shared" }, {
  size = { "(monitor_w*9/10)", "(monitor_h*4/5)" }
})
hl.on("hyprland.start", function()
  hl.exec_cmd("henge-desktop")
end)
