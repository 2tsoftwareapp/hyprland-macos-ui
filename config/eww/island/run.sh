#!/bin/sh
set -eu
export PATH="$HOME/.local/bin:$PATH"
export XDG_SESSION_TYPE=wayland
export GDK_BACKEND=wayland
export GTK_THEME=Adwaita:dark
export XDG_CONFIG_HOME="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/hypr-ui-island-xdg"
mkdir -p "$XDG_CONFIG_HOME"
root="$HOME/.config/eww/island"
command -v eww >/dev/null
command -v cava >/dev/null
if ! eww --config "$root" ping >/dev/null 2>&1; then
  eww --config "$root" daemon >>"${XDG_RUNTIME_DIR}/hypr-ui-island-eww.log" 2>&1
fi
eww --config "$root" close-all
eww --config "$root" reload
/usr/bin/python3 - <<'PY'
import json, os, subprocess, time
import gi
gi.require_version('Gdk', '3.0')
from gi.repository import Gdk
Gdk.init([])
display=Gdk.Display.get_default()
root=os.path.expanduser('~/.config/eww/island')
monitors=json.loads(subprocess.check_output(['hyprctl','monitors','-j'],text=True))
for monitor in monitors:
    name=monitor['name']
    # Eww 0.6 identifies GDK monitor models, not Hyprland connector names.
    screen=next((i for i in range(display.get_n_monitors())
                 if (display.get_monitor(i).get_geometry().x, display.get_monitor(i).get_geometry().y)
                    == (monitor['x'], monitor['y'])), None)
    if screen is None:
        raise RuntimeError('No GDK monitor matches '+name)
    subprocess.run(['eww','--config',root,'open','--id','island-'+name,'island',
                    '--arg','monitor='+name,'--arg','screen='+str(screen)],check=True)
socket_path=os.path.join(os.environ['XDG_RUNTIME_DIR'],'hypr-ui-island.sock')
deadline=time.monotonic()+5
while not os.path.exists(socket_path):
    if time.monotonic()>deadline:
        raise RuntimeError('Island backend did not start; see '+os.path.join(os.environ['XDG_RUNTIME_DIR'],'hypr-ui-island-eww.log'))
    time.sleep(0.05)
PY
