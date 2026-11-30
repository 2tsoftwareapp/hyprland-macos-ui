#!/usr/bin/env python3
"""
macOS Spotlight Search Engine for Hyprland Rofi
Features:
- Recently Used (Apps and Documents from real usage history & recently-used.xbel)
- Full Applications Search (supports ~/Applications/*.AppImage, GNOME settings, /opt apps)
- Open Windows quick switcher
- Common Folders & Recent Files
- Super fast execution with intelligent cache (< 20ms)
"""

import os
import sys
import json
import glob
import time
import shlex
import shutil
import subprocess
import xml.etree.ElementTree as ET
from urllib.parse import unquote

HOME = os.path.expanduser("~")
CACHE_DIR = os.path.join(HOME, ".cache")
RECENTS_FILE = os.path.join(CACHE_DIR, "hypr-spotlight-recents.json")
APP_CACHE_FILE = os.path.join(CACHE_DIR, "hypr-spotlight-apps.json")
XBEL_FILE = os.path.join(HOME, ".local/share/recently-used.xbel")

APP_DIRS = [
    os.path.join(HOME, ".local/share/applications"),
    "/usr/share/applications",
    "/usr/local/share/applications",
    "/var/lib/snapd/desktop/applications",
    os.path.join(HOME, ".local/share/flatpak/exports/share/applications"),
    "/var/lib/flatpak/exports/share/applications",
]

def load_json(path, default=None):
    if default is None:
        default = {}
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return default

def save_json(path, data):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
    except Exception:
        pass

def parse_desktop_file(filepath):
    try:
        with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
            lines = f.readlines()
    except Exception:
        return None

    entry = {}
    in_main_section = False
    for line in lines:
        line = line.strip()
        if line.startswith("["):
            in_main_section = (line == "[Desktop Entry]")
            continue
        if in_main_section and "=" in line and not line.startswith("#"):
            k, v = line.split("=", 1)
            entry[k.strip()] = v.strip()

    if entry.get("Type") != "Application":
        return None
    if entry.get("NoDisplay", "").lower() == "true":
        return None
    if entry.get("Hidden", "").lower() == "true":
        return None

    exec_cmd = entry.get("Exec", "")
    if not exec_cmd:
        return None

    name = entry.get("Name", os.path.splitext(os.path.basename(filepath))[0])
    generic = entry.get("GenericName", "")
    comment = entry.get("Comment", "")
    icon = entry.get("Icon", "application-x-executable")
    keywords = entry.get("Keywords", "")
    terminal = entry.get("Terminal", "false").lower() == "true"

    return {
        "id": os.path.basename(filepath),
        "path": filepath,
        "name": name,
        "generic": generic,
        "comment": comment,
        "icon": icon,
        "exec": exec_cmd,
        "keywords": keywords,
        "terminal": terminal,
        "type": "app"
    }

def get_applications():
    # Check cache freshness
    rebuild = True
    cached_apps = []
    if os.path.exists(APP_CACHE_FILE):
        try:
            cache_data = load_json(APP_CACHE_FILE)
            cached_mtime = cache_data.get("timestamp", 0)
            # If cache is newer than 5 minutes, use it
            if time.time() - cached_mtime < 300:
                cached_apps = cache_data.get("apps", [])
                rebuild = False
        except Exception:
            rebuild = True

    if not rebuild and cached_apps:
        return cached_apps

    apps_dict = {}
    for ad in APP_DIRS:
        if not os.path.isdir(ad):
            continue
        for p in glob.glob(os.path.join(ad, "*.desktop")):
            bn = os.path.basename(p)
            if bn in apps_dict:
                continue
            parsed = parse_desktop_file(p)
            if parsed:
                apps_dict[bn] = parsed

    # Also scan ~/Applications for AppImage or binaries
    user_apps_dir = os.path.join(HOME, "Applications")
    if os.path.isdir(user_apps_dir):
        for f in sorted(os.listdir(user_apps_dir)):
            fp = os.path.join(user_apps_dir, f)
            if os.path.isfile(fp) and os.access(fp, os.X_OK):
                clean_name = f
                for ext in [".AppImage", ".appimage", ".bin", "-x86_64", "-Linux"]:
                    clean_name = clean_name.replace(ext, "")
                clean_name = clean_name.replace("-", " ").replace("_", " ").title()

                icon_name = "application-x-executable"
                if "copilot" in f.lower():
                    icon_name = "github-copilot"
                elif "orca" in f.lower():
                    icon_name = "orca-ide"

                app_id = f"appimage:{f}"
                # check if not already added by name
                if not any(a["name"].lower() == clean_name.lower() for a in apps_dict.values()):
                    apps_dict[app_id] = {
                        "id": app_id,
                        "path": fp,
                        "name": clean_name,
                        "generic": "Application",
                        "comment": f"Application in ~/Applications/{f}",
                        "icon": icon_name,
                        "exec": fp,
                        "keywords": f"{clean_name} appimage application {f}",
                        "terminal": False,
                        "type": "appimage"
                    }

    app_list = list(apps_dict.values())
    app_list.sort(key=lambda a: a["name"].lower())

    save_json(APP_CACHE_FILE, {
        "timestamp": time.time(),
        "apps": app_list
    })
    return app_list

def get_recent_files(limit=6):
    recent_files = []
    if not os.path.exists(XBEL_FILE):
        return recent_files

    try:
        tree = ET.parse(XBEL_FILE)
        root = tree.getroot()
        items = []
        for bookmark in root.findall("bookmark"):
            href = bookmark.get("href", "")
            if href.startswith("file://"):
                path = unquote(href[7:])
                if os.path.exists(path):
                    # Filter out unwanted hidden/temp files
                    bn = os.path.basename(path)
                    if bn.startswith(".") or "/tmp/" in path or "/.hermes/cache/" in path:
                        continue
                    m = max(bookmark.get("added", ""), bookmark.get("modified", ""), bookmark.get("visited", ""))
                    items.append((m, path))
        items.sort(reverse=True)
        seen = set()
        for _, path in items:
            if path not in seen:
                seen.add(path)
                recent_files.append(path)
                if len(recent_files) >= limit:
                    break
    except Exception:
        pass
    return recent_files

def get_open_windows():
    windows = []
    try:
        out = subprocess.run(["hyprctl", "clients", "-j"], capture_output=True, text=True, timeout=0.5)
        clients = json.loads(out.stdout)
        # sort by focusHistoryID
        clients.sort(key=lambda c: c.get("focusHistoryID", 999))
        for c in clients:
            addr = c.get("address", "")
            title = c.get("title", "")
            cls = c.get("class", "")
            if not title and not cls:
                continue
            windows.append({
                "address": addr,
                "title": title or cls,
                "class": cls,
                "focus": c.get("focusHistoryID", 999)
            })
    except Exception:
        pass
    return windows

def get_recents_history():
    return load_json(RECENTS_FILE, default={"recents": []}).get("recents", [])

def add_to_recents(item_type, name, action, icon="", meta=""):
    data = load_json(RECENTS_FILE, default={"recents": []})
    recents = data.get("recents", [])
    now = time.time()

    # Find existing
    updated = False
    for r in recents:
        if r.get("action") == action:
            r["timestamp"] = now
            r["count"] = r.get("count", 0) + 1
            updated = True
            break

    if not updated:
        recents.append({
            "type": item_type,
            "name": name,
            "action": action,
            "icon": icon,
            "meta": meta,
            "timestamp": now,
            "count": 1
        })

    # Sort by timestamp desc and keep top 30
    recents.sort(key=lambda r: r.get("timestamp", 0), reverse=True)
    data["recents"] = recents[:30]
    save_json(RECENTS_FILE, data)

def clean_exec(exec_str, arg=None):
    # Remove %u, %U, %f, %F, %i, %c, %k, %v, %m
    parts = shlex.split(exec_str)
    res = []
    for p in parts:
        if p in ["%f", "%F", "%u", "%U", "%i", "%c", "%k", "%v", "%m"]:
            if arg:
                res.append(arg)
        elif p.startswith("%"):
            continue
        else:
            res.append(p)
    if arg and arg not in res and any(flag in exec_str for flag in ["%f", "%F", "%u", "%U"]):
        res.append(arg)
    return res

def launch_action(action_str):
    if not action_str:
        return

    env = os.environ.copy()
    env["PATH"] = f"{HOME}/.local/bin:{env.get('PATH', '')}"
    env["XDG_CURRENT_DESKTOP"] = "GNOME:Hyprland"

    parts = action_str.split(":", 1)
    act_type = parts[0]
    target = parts[1] if len(parts) > 1 else ""

    if act_type == "app":
        # target is desktop path or id
        apps = get_applications()
        app_meta = None
        for a in apps:
            if a["path"] == target or a["id"] == target:
                app_meta = a
                break
        if app_meta:
            add_to_recents("app", app_meta["name"], action_str, app_meta["icon"], app_meta["keywords"])
            cmd = clean_exec(app_meta["exec"])
            if app_meta.get("terminal"):
                cmd = ["ghostty", "-e"] + cmd
            subprocess.Popen(
                cmd,
                cwd=HOME,
                env=env,
                start_new_session=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )
    elif act_type == "appimage":
        # target is direct path to executable
        name = os.path.basename(target)
        add_to_recents("appimage", name, action_str, "application-x-executable")
        subprocess.Popen(
            [target],
            cwd=HOME,
            env=env,
            start_new_session=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )
    elif act_type == "window":
        # target is address
        subprocess.run(["hyprctl", "dispatch", "focuswindow", f"address:{target}"], check=False)
    elif act_type in ["file", "folder"]:
        name = os.path.basename(target)
        add_to_recents(act_type, name, action_str, "text-x-generic" if act_type == "file" else "folder")
        if target.endswith(".AppImage") or (os.path.isfile(target) and os.access(target, os.X_OK)):
            subprocess.Popen([target], cwd=HOME, env=env, start_new_session=True)
        else:
            subprocess.Popen(["xdg-open", target], cwd=HOME, env=env, start_new_session=True)

EXT_ICON_MAP = {
    ".pdf": "application-pdf",
    ".png": "image-x-generic", ".jpg": "image-x-generic", ".jpeg": "image-x-generic",
    ".gif": "image-x-generic", ".webp": "image-x-generic", ".svg": "image-x-generic",
    ".mp4": "video-x-generic", ".mkv": "video-x-generic", ".mov": "video-x-generic",
    ".webm": "video-x-generic", ".avi": "video-x-generic",
    ".mp3": "audio-x-generic", ".flac": "audio-x-generic", ".wav": "audio-x-generic",
    ".ogg": "audio-x-generic", ".m4a": "audio-x-generic",
    ".zip": "package-x-generic", ".tar": "package-x-generic", ".gz": "package-x-generic",
    ".xz": "package-x-generic", ".7z": "package-x-generic", ".rar": "package-x-generic",
    ".xlsx": "x-office-spreadsheet", ".xls": "x-office-spreadsheet",
    ".csv": "x-office-spreadsheet", ".ods": "x-office-spreadsheet",
    ".docx": "x-office-document", ".doc": "x-office-document", ".odt": "x-office-document",
    ".pptx": "x-office-presentation", ".ppt": "x-office-presentation",
}


def file_icon(path):
    return EXT_ICON_MAP.get(os.path.splitext(path)[1].lower(), "text-x-generic")


def print_entries():
    # Header directives for Rofi
    print("\0markup-rows\x1ftrue")

    apps = get_applications()
    apps_by_path = {a["path"]: a for a in apps}
    apps_by_id = {a["id"]: a for a in apps}

    recent_history = get_recents_history()
    recent_files = get_recent_files(limit=6)
    open_windows = get_open_windows()

    output_lines = []
    seen_actions = set()

    # 1. TOP SECTION: RECENTS USED (Apps & Files)
    # 1a. Recent Apps from Spotlight history
    recent_apps_shown = 0
    for r in recent_history:
        act = r.get("action", "")
        if act in seen_actions:
            continue
        seen_actions.add(act)
        r_type = r.get("type", "")
        name = r.get("name", "")
        icon = r.get("icon", "application-x-executable")
        meta = f"recent {r.get('meta', '')} {name}"

        # If it's an app, format cleanly
        if r_type in ["app", "appimage"]:
            app = apps_by_path.get(act.split(":", 1)[1], {})
            label = app.get("generic") or "Application"
            line = f"<b>{name}</b>  <span alpha='65%' size='small'>{label}</span>\0icon\x1f{icon}\x1finfo\x1f{act}\x1fmeta\x1f{meta}"
            output_lines.append(line)
            recent_apps_shown += 1
            if recent_apps_shown >= 4:
                break

    # If no apps in spotlight history yet, pick top 3 open windows as recent apps
    if recent_apps_shown < 2:
        for w in open_windows:
            cls = w["class"].lower()
            matching_app = None
            for a in apps:
                if cls in a["name"].lower() or cls in a["id"].lower() or cls in a["exec"].lower():
                    matching_app = a
                    break
            if matching_app:
                act = f"app:{matching_app['path']}"
                if act not in seen_actions:
                    seen_actions.add(act)
                    line = f"<b>{matching_app['name']}</b>  <span alpha='65%' size='small'>{matching_app.get('generic') or 'Application'}</span>\0icon\x1f{matching_app['icon']}\x1finfo\x1f{act}\x1fmeta\x1frecent {matching_app['name']} {matching_app['keywords']}"
                    output_lines.append(line)
                    recent_apps_shown += 1
                    if recent_apps_shown >= 4:
                        break

    # 1b. Recent Files from recently-used.xbel
    recent_files_shown = 0
    for rf in recent_files:
        act = f"file:{rf}"
        if act in seen_actions:
            continue
        seen_actions.add(act)
        bn = os.path.basename(rf)
        # parent dir only for display — full path would repeat the filename
        rel_dir = os.path.dirname(rf).replace(HOME, "~") or "~"
        if len(rel_dir) > 42:
            rel_dir = "..." + rel_dir[-38:]
        icon = "folder" if os.path.isdir(rf) else file_icon(rf)

        line = f"<b>{bn}</b>  <span alpha='65%' size='small'>{rel_dir}</span>\0icon\x1f{icon}\x1finfo\x1f{act}\x1fmeta\x1frecent file {bn} {rf}"
        output_lines.append(line)
        recent_files_shown += 1
        if recent_files_shown >= 4:
            break

    # 2. APPLICATIONS SECTION (Complete list)
    for a in apps:
        act = f"app:{a['path']}" if a["type"] == "app" else f"appimage:{a['path']}"
        if act in seen_actions:
            continue
        seen_actions.add(act)

        name = a["name"]
        icon = a["icon"]
        meta = f"{name} {a.get('generic', '')} {a.get('keywords', '')} {a.get('comment', '')} application"
        line = f"<b>{name}</b>  <span alpha='65%' size='small'>{a.get('generic') or 'Application'}</span>\0icon\x1f{icon}\x1finfo\x1f{act}\x1fmeta\x1f{meta}"
        output_lines.append(line)

    # 3. OPEN WINDOWS SECTION (Switch Window)
    for w in open_windows:
        act = f"window:{w['address']}"
        title = w["title"]
        cls = w["class"]
        icon = cls.lower()
        meta = f"window {title} {cls}"
        display_title = title
        if len(display_title) > 55:
            display_title = display_title[:52] + "..."
        line = f"<b>{display_title}</b>  <span alpha='65%' size='small'>Open Window</span>\0icon\x1f{icon}\x1finfo\x1f{act}\x1fmeta\x1f{meta}"
        output_lines.append(line)

    # 4. FREQUENT FOLDERS & QUICK ACCESS
    key_folders = [
        ("Applications", os.path.join(HOME, "Applications"), "system-software-install"),
        ("Downloads", os.path.join(HOME, "Downloads"), "folder-download"),
        ("Documents", os.path.join(HOME, "Documents"), "folder-documents"),
        ("Desktop", os.path.join(HOME, "Desktop"), "user-desktop"),
        ("Pictures", os.path.join(HOME, "Pictures"), "folder-pictures"),
        ("orca (Directory)", os.path.join(HOME, "orca"), "folder"),
        ("src (Directory)", os.path.join(HOME, "src"), "folder"),
        ("Projects (Directory)", os.path.join(HOME, "Projects"), "folder"),
        (".config (Directory)", os.path.join(HOME, ".config"), "folder"),
    ]
    for k_name, k_path, k_icon in key_folders:
        if os.path.isdir(k_path):
            act = f"folder:{k_path}"
            if act not in seen_actions:
                seen_actions.add(act)
                short_path = k_path.replace(HOME, '~')
                line = f"<b>{k_name.replace(' (Directory)', '')}</b>  <span alpha='65%' size='small'>{short_path}</span>\0icon\x1f{k_icon}\x1finfo\x1f{act}\x1fmeta\x1ffolder directory {k_name}"
                output_lines.append(line)

    # Print all entries
    for l in output_lines:
        print(l)

def main():
    # Selection is signaled by rofi passing the row text as argv[1] (ROFI_RETV=1).
    # Never decide from ROFI_INFO alone: rofi leaks ROFI_* env into launched apps,
    # so any rofi later spawned from those apps (or their shells) inherits a stale
    # ROFI_INFO and would render an empty list.
    if len(sys.argv) > 1 and sys.argv[1]:
        info = os.environ.get("ROFI_INFO") or sys.argv[1]

        launch_action(info)
        sys.exit(0)
    print_entries()

if __name__ == "__main__":
    main()
