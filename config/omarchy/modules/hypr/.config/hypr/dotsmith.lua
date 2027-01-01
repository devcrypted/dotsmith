-- Your own Hyprland settings on Omarchy. Loaded after Omarchy's, so what is here wins, and its updates
-- never touch this file. `dots edit ~/.config/hypr/dotsmith.lua` makes it yours.
-- Keys: o.bind adds one, o.rebind replaces Omarchy's, hl.unbind takes one away. All keys now:
--   omarchy menu keybindings --print
--
-- o.bind("SUPER + SHIFT + R", "SSH", "xdg-terminal-exec -e ssh your-server")
-- o.rebind("SUPER + SHIFT + F", "File manager", { launch = "nautilus" })

-- Hovering a window doesn't move the keyboard to it; a click does. Omarchy's own is 1 (follows the mouse).
hl.config({ input = { follow_mouse = 2 } })
