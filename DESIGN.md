# hyprland-macos-ui Design System

One design language for every surface in this shell: Waybar topbar, Dynamic
Island, dock, Spotlight, notifications, OSD, popups, GTK4 apps (Finder/Nautilus),
GTK3 file pickers, and the lock screen.

When you add or change any UI in this repo, use these tokens. Do not invent
one-off colors, radii, or font sizes. If a token cannot express what you need,
extend this document first.

---

## 1. Principles

1. **macOS-inspired, Linux-native.** Pill shapes, glass materials, restrained
   color — but built on Wayland layer surfaces and GTK, not fake window chrome.
2. **Glass is functional, never decorative.** Translucency is only for floating
   layers (bar, island, dock, popovers). Content areas keep enough opacity to
   guarantee contrast on any wallpaper.
3. **One accent.** Blue means action/selection. Everything else is neutral.
   Status color is allowed only when it carries meaning (error, recording).
4. **Density with air.** Compact rows (22–24px) inside generous shells
   (8–18px padding). Never cramped controls, never wasted chrome.
5. **Keyboard is a first-class input.** Every action reachable by keyboard,
   every focus visible, reduced motion available.

## 2. Color tokens

### Dark appearance (default)

| Token | Value | Used for |
|---|---|---|
| `surface-shell` | `rgba(17,23,32,0.78)` | topbar shell, control center shell |
| `surface-solid` | `rgba(17,23,32,0.92)` | Spotlight, expanded island, menus over bright content |
| `surface-deep` | `rgba(10,16,24,0.88)` | island capsule |
| `surface-pill` | `rgba(8,12,20,0.46)` | module pills inside shells |
| `surface-content` | `rgba(20,21,26,0.80)` | Finder content pane |
| `surface-elevated` | `rgba(38,38,40,0.97)` | power menu, small dialogs |
| `text-primary` | `rgba(255,255,255,0.96)` / `#f5f5f7` | all primary text |
| `text-secondary` | `#a5b5c8` | metadata, artist, device names |
| `text-tertiary` | `#55687b`→light, `#91a5bd`→dark | timestamps, sources (must stay ≥4.5:1) |
| `accent` | `#0a84ff` | buttons, selection, links, active toggles |
| `accent-hover` | `#3395ff` | accent hover state |
| `accent-cool` | `#b5e7ff` | island highlights, waves, focus on dark glass only — never for action buttons |
| `destructive` | `#ff453a` / `#ffb4aa` | destructive text on buttons / errors on dark |
| `border-subtle` | `rgba(255,255,255,0.10)` | hairlines inside surfaces |
| `border-default` | `rgba(255,255,255,0.15)` | shell/panel outlines |
| `border-strong` | `rgba(255,255,255,0.28)` | hover emphasis |
| `focus-ring` | `rgba(181,231,255,0.90)` | 2px focus outline on dark surfaces |

### Light appearance

| Token | Value |
|---|---|
| `surface-shell` | `rgba(245,248,252,0.90)` |
| `surface-pill` | `rgba(255,255,255,0.55)` |
| `surface-solid` | `rgba(248,250,253,0.97)` |
| `text-primary` | `#1d1d1f` |
| `text-secondary` | `#4c6075` |
| `text-tertiary` | `#55687b` |
| `accent` | `#007aff` |
| `accent-cool` | `#005b87` |
| `focus-ring` | `rgba(0,91,135,0.90)` |

Rules:

- Never pure `#000` backgrounds. Dark surfaces stay in the `#0a–#26` blue-gray family.
- Alpha is part of the token — do not lower it. If a surface fails contrast
  over bright wallpaper, raise alpha toward the `solid` end, not the other way.
- Measured floors (must hold over white backing): primary text ≥ 12:1,
  secondary ≥ 4.5:1, accent-on-surface ≥ 3:1.

## 3. Typography

| Token | Value | Used for |
|---|---|---|
| `font-ui` | `Ubuntu Sans`, fallback `Noto Sans` | everything except icons/time data |
| `font-icon` | `JetBrainsMono Nerd Font` | glyphs only, never readable text |
| `size-body` | 13px | default UI text (macOS desktop default) |
| `size-small` | 11–12px | metadata, timestamps — floor, never smaller for readable text |
| `size-micro` | 10px | uppercase eyebrows only (`.eyebrow`, letterspaced) |
| `size-title` | 15–16px | popup headings |
| `weight-body` | 400 | default |
| `weight-emphasis` | 600–700 | titles, clock, headings |

Never use thin/light weights below 13px. Numbers that change often (network
meter) use tabular figures when the toolkit allows it.

## 4. Shape & spacing

| Token | Value | Used for |
|---|---|---|
| `radius-pill` | `999px` | bar modules, badges, inline buttons |
| `radius-shell` | 20px | topbar, control center, Spotlight window |
| `radius-panel` | 18–24px | island (18 collapsed / 24 expanded), dock 22, OSD 18 |
| `radius-card` | 10–16px | notifications 14/16, menus 10, sheets 12 |
| `radius-control` | 6px | buttons, entries inside dialogs |
| `space-1` | 4px | icon gaps, tight spacing |
| `space-2` | 8px | inside pills/rows |
| `space-3` | 12px | card padding, control gaps |
| `space-4` | 18px | panel padding |

Touch targets: minimum **24×24px** (WCAG), preferred 28px desktop, 44px for
primary actions (island play button). Visuals may be smaller than the hit
area; the hit area may not.

## 5. Material & depth

- One depth strategy: **glass + 1px `border-default` hairline**. Small
  shadows only on floating menus/dialogs (`0 8px 24px rgba(0,0,0,0.28)`).
- Never stack large shadows on glass shells.
- The compositor supplies blur (`decoration:blur` + layerrules); surfaces must
  still pass contrast **as if blur were disabled**.
- Light-mode glass uses white-alpha, dark-mode glass uses dark-alpha. Never
  white-alpha glass in dark mode (the old Spotlight `#ffffff12` bug).

## 6. Motion

| Token | Value |
|---|---|
| `motion-micro` | 150–180ms ease — hover, focus, buttons |
| `motion-panel` | 250–380ms cubic-bezier(0.22,1,0.36,1) — island expand, sheets |
| `easing-standard` | `cubic-bezier(0.22,1,0.36,1)` |

Motion never carries meaning alone. `Super+Alt+M` (reduced-motion.sh) is the
shell-wide reduced-motion switch: compositor animations off, island spectrum
frozen. New animated components must respect the
`~/.config/hypr-ui/reduced-motion` flag file.

## 7. Accessibility contract

Non-negotiable, verified before merge:

1. Text ≥ 4.5:1 (large/bold ≥ 3:1) — measure with real values, never eyeball.
2. Focus visible: 2px `focus-ring` outline (or equal-contrast fill) on every
   interactive element. Never `outline: none` without replacement.
3. Targets ≥ 24×24px.
4. Layer surfaces that are **permanently visible** (island, bar, dock) must be
   `:focusable false` — a focusable permanent overlay steals all keyboard input
   (incident 2026-11-30). Keyboard access to their features belongs in
   Hyprland keybindings, not layer focus.
5. Temporary popups (audio, calendar, power) get `KeyboardMode.ON_DEMAND` and
   must close on Escape.
6. Icon-only controls need a tooltip at minimum; primary flows need text.

## 8. Per-surface application

| Surface | Shell token | Accent use | Notes |
|---|---|---|---|
| Waybar topbar | `surface-shell` + `surface-pill` modules | status colors only when meaningful | 40px height, radius-pill modules |
| Dynamic Island | `surface-deep` / expanded `surface-solid` | `accent-cool` highlights | `:focusable false`, `Super+Shift+I` toggles |
| Dock | dark: glass tint / light: white glass | running indicator | focus = same magnification as hover + ring |
| Spotlight | `surface-solid` | accent selection rows | keyboard-first, Tab switches modes |
| Notifications | `surface-shell` cards `surface-solid` | accent buttons, DND switch | close ≥24px, switch ≥24px tall |
| OSD | `rgba(28,29,36,0.86)`, radius 18 | neutral progress | no interactive elements |
| Finder/GTK4 | glass sidebar, `surface-content` list | accent menus/selections | via `gtk-4.0/gtk.css` → `theme/current` |
| GTK3 pickers | solid `#17191f` family | accent selections | via `gtk-3.0/gtk.css` — no alpha glass, GTK3 file dialogs must stay readable |
| Lock screen | dimmed wallpaper (brightness 0.55) + `surface-deep` input | neutral accent border | never transparent input over raw wallpaper |

## 9. Known limits (honest list)

- **GTK4 portal picker (xdg-desktop-portal-gnome) does not work under Hyprland**:
  verified 2026-11-30 — the backend hard-refuses non-GNOME sessions ("Non-compatible
  display server, exposing settings only"), its systemd unit has
  `Requisite=graphical-session.target` which Hyprland never provides, and env
  impersonation is unreliable. File/folder pickers therefore come from
  xdg-desktop-portal-gtk (GTK3) — styled by `gtk-3.0/gtk.css`, which is why that
  file exists. Re-test the GNOME backend after major distro upgrades.
- **Qt-native file dialogs** (apps that bypass the portal) cannot be themed
  by GTK CSS. Mitigation, not covered here: qt6ct/kvantum theme.
- **Eww widgets** have limited AT-SPI exposure; Island actions are pointer +
  global keybindings, not full screen-reader controls.
- **libadwaita apps** increasingly in-app styles; user CSS still applies but
  may lose specificity battles — keep selectors specific (see finder.css).

## 10. Adding new UI checklist

1. Pick tokens from this file — if none fit, extend the file first.
2. Dark + light variants together, never one alone.
3. Measure contrast over white backing.
4. Keyboard path + visible focus.
5. Respects `reduced-motion` flag.
6. Screenshot evidence in the PR/commit.
