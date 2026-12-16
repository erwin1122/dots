# Configuration catalog

Everything under `config/` in this repository is deployed as symlinks into
your home directory by the `configs` Ansible role. This file is the overview:
which applications have managed configuration, where the source lives, and
where it lands on the target system.

## Niri desktop and migration

Arch `full` and `workstation` now select niri by default. All desktop-specific
configuration, including companion tools, helper scripts, portal preferences,
and session user units, lives together under `config/niri/`. The deployment
role selects this package automatically for a niri desktop profile.

### Install only the desktop

From an existing checkout, run as your normal user:

```bash
cd ~/dots
ansible-playbook playbooks/desktop.yml --ask-become-pass
```

This installs the desktop packages and links the niri configuration, without
pulling the checkout, reinstalling application profiles, uninstalling old
desktops, changing SDDM, or restarting/logging out of the running session.
It does not upgrade the system or refresh Pacman's databases; perform normal
Arch system updates separately. No AUR builds are needed for this niri-only
path; NiriMod is installed from its pinned Python source. Existing Hyprland/Caelestia files and installed packages remain in place.

To deploy the files only, without package installation:

```bash
ansible-playbook playbooks/configs.yml -e '{"dotfiles_selected_apps":["niri"]}'
```

Files are linked individually, so conflicting regular files receive the normal
archive treatment. This also installs the executable helpers from
`config/niri/.local/bin/`; no manual copying is needed.

After installation, choose when to log out and select **niri** in SDDM.
Use the packaged `niri-session` entrypoint (also for a TTY launch), not a bare
nested `niri` process: the companion services are tied to `niri.service`.
Do not start Caelestia, Hypridle, Hyprpaper, or an extra bar from niri startup.
The niri session starts its own Waybar, notification/idle/clipboard tools,
polkit agent, network applet, and secrets integration. It does not enable them
as global user autostarts for Plasma or Hyprland. Xwayland Satellite is managed
by niri; do not launch a second copy manually.

The desktop is dark and opaque with subtle rounded corners. Waybar sits at
the bottom, with workspaces on the left, clock in the center, and tray,
audio, and network controls on the right. The keyboard uses German layout,
Caps Lock as Control, and Num Lock enabled. The configuration targets one
monitor.

### Keys and window behavior

`Alt` is the primary window-management modifier; `Super` is the Windows key.
No application-specific launch bindings are added beyond the launcher and Kitty.

| Shortcut | Action |
|---|---|
| `Alt+H` / `Alt+L` | Focus the column left / right |
| `Alt+Mouse wheel up` / `Alt+Mouse wheel down` | Scroll/focus the column left / right |
| `Alt+J` / `Alt+K` | In overview: workspace down / up; otherwise cycle within the column with wrapping |
| `Alt+Shift+H` / `Alt+Shift+L` | Move the whole column left / right |
| `Alt+Shift+J` / `Alt+Shift+K` | Reorder the focused window down / up |
| `Alt+1` … `Alt+9` | Focus named workspace `1` … `9`; these persist when empty |
| `Alt+Shift+1` … `Alt+Shift+9` | Move the focused window to that named workspace without following it |
| `Alt+D` | Switch to the previous workspace |
| `Alt+Tab` | Toggle overview |
| `Alt+Q` | Close the focused window |
| `Alt+F` | Toggle floating |
| `Alt+Ctrl+F` | Toggle fullscreen |
| `Alt+M` | Maximize / full-width column |
| `Alt+Plus` / `Alt+Minus` | Next larger / smaller column-width preset: 1/3, 1/2, 2/3, full width; clamp at the ends, never wrap |
| `Alt+Ctrl+Plus` / `Alt+Ctrl+Minus` | Increase / decrease window height by 10% |
| `Alt+C` | Center the column or floating window |
| `Alt+T` | Toggle a tabbed column |
| `Alt+Comma` / `Alt+Period` | Consume the top neighboring window from the left / right into the current column |
| `Alt+Shift+Comma` / `Alt+Shift+Period` | Expel the focused window into a new column right / left |
| `Alt+Shift+S` | Stash the focused window |
| `Alt+S` | Restore the newest stashed window floating on the current workspace; hide it again if that restored window is focused |
| `Alt+0` | Divide the available width equally between columns on this workspace; keep tabs and stacks together |
| `Alt+Space` | Open Fuzzel |
| `Alt+Return` / `Super+Return` | Open Kitty |
| `Super+E` | Open the default GUI file manager in the home directory |
| `Super+L` | Lock |
| `Super+V` | Open clipboard history |
| `Super+Shift+S` | Open the screenshot UI |
| `Shift+Print` | Screenshot the screen |
| `Ctrl+Print` | Screenshot the window |
| `Ctrl+Alt+Delete` | Open the confirmed session menu |
| Media / brightness keys | Normal playback, volume, mute, and brightness controls; volume capped at 100% |

A tiled window opened on an empty workspace gets the full available width,
not fullscreen. Further columns open at 2/3 width. Floating windows count as
occupants but keep their own size. Moving or closing a window does not resize
the remaining windows, and manual width adjustments are preserved.

Automatic centering is disabled: a newly
focused off-screen column aligns to the edge in its direction of travel,
within the configured gaps. This also applies when opening a window to the
right of a full-width terminal. `Alt+C` still centers explicitly. Consuming a
neighbor takes its top window, as niri's native consume action does, and keeps focus on
the current window. Single-window columns are not expelled into a neighbor.
The stash uses a named workspace, which remains visible in overview. Stash
state is private to the running compositor and closed windows are discarded.

### Launcher, graphical settings, and background

Fuzzel is an application launcher, not a command shell. System actions are
searchable applications: type `shutdown`/`ausschalten`, `reboot`/`neustart`,
`logout`/`abmelden`, `lock`/`sperren`, or `suspend`/`standby`. These entries are
visible only in niri and ask for confirmation before acting. `Ctrl+Alt+Delete`
still opens the session menu.

Search for **NiriMod** or **settings** to open the graphical compositor editor.
It covers keyboard shortcuts, input devices, monitor layout, appearance,
animations, and window rules. Configuration saves preserve the symlink and
update its source in this checkout; its own validation checks changes before
applying them. The desktop installer installs a pinned NiriMod revision into
the normal user's local Python prefix. Clamped width steps follow the saved
layout settings, including changed gaps and width presets. Audio settings are available through
`pavucontrol` (also right-click the volume module); network connections through
`nm-connection-editor` (also click the network module).

Search for **Wallpaper** or **Hintergrund** to open the graphical image chooser.
A bundled original landscape is the default. Selected image bytes are copied
into the managed niri configuration, so the background survives deleting the
original file and can travel with the dotfiles. `dots-niri-wallpaper --default`
restores the bundled image.

`Alt+Tab` shows niri's native overview at a smaller zoom: workspaces are vertical
rows, while windows within each workspace remain horizontal columns. In the
overview, `Alt+J/K` moves down/up between workspaces without closing the overview;
`Alt+H/L` moves horizontally between columns. Outside the overview, `Alt+J/K`
cycles through the column's windows indefinitely. Tab markers are six pixels
thick and span the full width at the top of each tabbed column; niri currently
cannot put window titles in these markers.

### Locking, clipboard, and session helpers

- `dots-niri-session` starts the niri-only companion services from compositor
  startup; their lifetime follows `niri.service`.
- `dots-niri-lock` locks through Swaylock. Idle locking occurs after **600
  seconds**, and the monitors turn off after **900 seconds**. There is **no
  automatic suspend**. Suspend uses a ready lock before sleeping; waking or
  resuming turns the monitors back on.
- `dots-niri-clipboard` opens a Fuzzel picker backed by Cliphist. Choosing an
  entry copies it to the clipboard; it never types into the focused window.
  Clipboard history is local persistent data; avoid copying secrets into it.
- `dots-niri-session-menu` offers session actions. Suspend, logout, reboot,
  and poweroff require confirmation; canceling does nothing.

The secrets service uses existing GNOME Keyring D-Bus activation and PAM
unlock; the niri session does not disable an existing per-user keyring.
Automatic unlock depends on the login manager's PAM/keyring setup and matching
login/keyring passwords; installing the service does not bypass its password.

### Retain or return to the legacy backend

KDE Plasma/SDDM and installed Hyprland/Caelestia remain available. No package
removal, display-manager switch, or live-session restart is performed.

```bash
# Install/reapply only the legacy desktop:
ansible-playbook playbooks/desktop.yml --ask-become-pass -e dotfiles_desktop=hyprland

# Or choose it for a full/workstation bootstrap:
DOTS_DESKTOP=hyprland bash ~/dots/bootstrap.sh workstation

# Reapply existing Caelestia overrides only:
ansible-playbook playbooks/configs.yml -e '{"dotfiles_selected_apps":["caelestia"]}'
```

The optional backend still installs Hyprland, Caelestia, and hyprmod and
deploys the unchanged `config/caelestia` package. Select Hyprland or Plasma
from SDDM when you next log in. `DOTS_DESKTOP=niri|hyprland` controls bootstrap;
Ansible playbooks accept `-e dotfiles_desktop=niri|hyprland`. Server/custom
profiles and Debian do not gain a graphical desktop implicitly.

`Super+E` opens the user's default directory handler through GIO, which is
Thunar (`thunar.desktop`) in the managed setup. The association lives in
`~/.config/mimeapps.list`; `nnn` remains the terminal file manager on its own
command and does not override GUI directory opening.

## Kitty and Fish startup

Kitty uses an opaque blue-gray background with a coordinated ANSI palette,
selection, cursor, and tab colors. Its font, keyboard shortcuts, padding,
and Fish shell remain unchanged. Reload existing Kitty windows with
`Ctrl+Shift+F5`, or open a new window to use the current configuration.

Fastfetch belongs only to the managed Fish greeting. It runs once per
interactive shell, including a new nested interactive shell, and not in
noninteractive commands. The old Caelestia greeting/banner is replaced by
that managed function rather than starting a second Fastfetch from
`config.fish`.

## Arch update reminder in Herdr

On Arch Linux, including Arch under WSL, the `arch-update-reminder` plugin
checks the local pacman log when the Herdr **server** starts or takes over
during a live handoff. If the last completed full upgrade was at least seven
days ago or the update history is unknown, a native Herdr popup shows:

```sh
sudo pacman -Syu
# Optional, for AUR packages afterwards:
yay -Sua
```

Nothing is executed or copied automatically. Press any key to dismiss the
popup; it then stays quiet for the rest of that calendar day. A recent full
upgrade suppresses it, while a single-package install or interrupted upgrade
does not count as a successful system update. The startup check is local and
does not refresh package databases or contact repositories.

The check runs independently of the shell, including when Windows Terminal
starts the Herdr binary directly in WSL. Reattaching to a running server or
reloading its configuration does not trigger a check. After linking the
plugin, the first check runs at the next server start. There is no daily
timer: a server that stays running for several days will not repeat the check.

## Native Debian server compatibility

The Debian server playbook reuses the shared configurations rather than
maintaining a second set. Git routing uses `/usr/bin/git` directly outside
WSL, including paths under `/mnt/c`. The `gg` alias is only defined when
`/mnt/c/git` exists.

Markdown Preview uses the Windows browser launcher only when `cmd.exe` is
available; otherwise it keeps the plugin's native opener and prints the
preview URL. Its image path follows `~/denkarium`, not a fixed username.
A headless server still needs a client browser/network access to view a preview.

Herdr's shared source retains its WSL worktree directory. On Debian only,
the configs role resolves that setting to `~/.local/share/herdr/worktrees`
in `~/.cache/dots/generated/herdr.toml` and links the active config to that
generated file. Edit the shared source in `config/herdr/` and rerun the
configs role to regenerate it; the other Herdr settings are unchanged.
The plugin-registration script explicitly uses Bash, including on Debian
where `/bin/sh` is Dash.


## Spotatui as a Spotify Connect controller

Spotatui runs directly, without a custom Fish or PowerShell launcher. Keep
`behavior.enable_streaming: false` in the local Spotatui `config.yml` so it
controls another Spotify client instead of starting a local audio engine.
The account-specific Spotatui configuration is not stored in dots.

Start Spotify on the laptop with the same account, then select that laptop
with `d` in Spotatui. Spotify must stay running on the laptop, but can be
minimized. Audio plays locally on the laptop rather than passing through RDP.

Existing Fish sessions may retain previously loaded launcher functions.
Clear them once with `functions -e spotatui soloist-windows __spotatui_wslg_audio`,
or open a new Fish shell. No Soloist starter is installed by this configuration.


## Neovim external file changes

Swap files are disabled centrally; existing recovery files are not deleted.
Persistent undo remains enabled, but it does not replace crash recovery for
unsaved edits.

`autoread` allows unmodified buffers to adopt externally saved versions.
`FocusGained` and `BufEnter` run `checktime`, so returning to the editor or a
buffer checks for changes even without filesystem watcher support. Nested
reload events remain enabled for renderers and a scheduled
`External file change: …` notification.

Modified buffers retain Neovim's native conflict warning and are not forcibly
reloaded. No `FileChangedShell` handler suppresses that warning. Save local
work separately before deliberately reloading with `:edit!`; that command
discards local edits. This is external-change detection, not live merging or
collaborative editing.

Restart Neovim after saving or recovering any work in existing sessions to
apply the configuration consistently. Do not delete old swap files until
their recoverable contents are no longer needed.

## Oracle SQL file types

The central `vim.filetype.add` mapping recognizes these source extensions as
`sql`, in lowercase and uppercase, before plugins load:

| Source kind | Extensions |
|---|---|
| SQL / PL/SQL scripts | `.sql`, `.pls`, `.plsql` |
| Procedures, functions, triggers | `.prc`, `.fnc`, `.trg` |
| Package specifications | `.pks`, `.spc` |
| Package bodies / combined packages | `.pkb`, `.bdy`, `.pck` |
| Object type specifications / bodies | `.tps`, `.tpb` |
| Views | `.vw` |

The mapping also applies to Diffview revision buffers. Neovim's built-in SQL
syntax uses Oracle by default; no additional parser or language server is
installed for these mappings. Ambiguous suffixes such as `.typ` (Typst) and
`.tab` retain their existing detection.

Recognizing a buffer as SQL can also start any already configured SQL language
servers. A `sqlls` startup failure is separate from syntax highlighting and is
not suppressed or repaired by this filetype mapping.

## XAML file types

`.xaml` and `.XAML` are explicitly recognized as `xml`, using Neovim's built-in
XML syntax in regular files and Diffview revisions. This does not install or
configure a XAML language server.

## Neovim window resize mode

`<leader>wr` enters a plugin-free resize mode for the current split. A
non-focusable `RESIZE` hint sits at the bottom inside that split, follows its
dimensions, and stays visible until the mode ends. In small splits the hint
is clipped to fit rather than covering neighboring windows.
Keys can be repeated or held without a prefix.

| Key in resize mode | Effect |
| --- | --- |
| `h` / `l` | Shrink / grow width by 2 columns |
| `j` / `k` | Shrink / grow height by 1 line |
| `H` / `L` | Shrink / grow width by 10 columns |
| `J` / `K` | Shrink / grow height by 5 lines |
| `=` | Equalize split sizes |
| `Esc`, `Ctrl+c`, `q` | Exit resize mode |

Other keys also exit and are consumed, not executed. The mode reads keys
directly rather than replacing mappings, so existing global and buffer-local
bindings remain intact. Native split size limits still apply. Floating
windows are not supported; terminal splits must first be in Normal mode.

The former `<leader>wr` rotation moves to `<leader>wU` (down/right).
`<leader>wR` still rotates up/left. Existing one-shot resize shortcuts remain
available, and Which-Key discovers the new entry from its mapping description.

## Neovim search layout

Snacks Picker replaces Telescope for searches, LSP navigation, Neogit selection,
and `vim.ui.select`. Pickers use a real bottom Ivy split with a right-hand
preview; simple selection dialogs omit the preview. `<leader>/` searches current
buffer lines. Enter opens the result in the originating window and closes the picker.
`Ctrl+q` sends marked results, or all filtered results when none are marked, to quickfix.
Bottom panels (Snacks, selection dialogs, nnn, and quickfix) open at
`max(5, floor(lines / 3))` text rows. Quickfix opens full-width at the bottom;
location lists retain their window-local placement. Native `splitkeep=topline`
anchors the editor's top visible line during split changes. Neovim may move a
cursor that no longer fits, recording its previous position in the jumplist.

Existing search shortcuts are retained. Additional sources: `<leader>sS` smart
files, `sm` marks, `s"` registers, `sj` jumps, `su` undo, `sq` quickfix, `sl`
location list, `s:` command history, `sC` commands, and `sD` buffer diagnostics.
The `<leader>sG` group contains Git log (`l`), file history (`f`), line history
(`L`), diff hunks (`d`), status (`s`), branches (`b`), and tracked files (`t`).
`<leader>ss` lists available picker sources. All abbreviated keys above start
with `<leader>`. The nnn explorer and Markdown renderer remain separate.

Blink is the sole completion engine, including buffer-word completions and
Enter-to-accept. The obsolete nvim-cmp setup and Telescope extensions are removed.

## Obsidian community fork

The configuration uses `obsidian-nvim/obsidian.nvim` pinned to `v3.16.10`,
with Snacks Picker and native `obsidian-ls` completion through Blink.
Existing `<leader>o` shortcuts use the modern `:Obsidian <subcommand>` interface.
The native new-note and new-from-template commands replace the old direct file
writers. New notes receive `date` (ISO) and `tags` frontmatter immediately during
creation; later saves fill missing fields and retain existing metadata. There is
no bulk rewrite of the vault. Duplicate titles receive numbered filename suffixes.

The inbox, template directory, attachments directory, daily-note directory, and
slug naming are retained. Template clones use ISO dates; daily templates and
template insertion retain `DD_MM_YYYY`. Daily substitutions use the requested
daily-note date, including yesterday/tomorrow. `<leader>or` previews a rename in
quickfix without applying file or buffer edits; `<leader>oR` performs the rename.
Obsidian UI, footer, and embeds do not replace the existing Markdown renderer.
Markdown stays rendered in inactive windows while a picker accepts input.
Insert mode in the Markdown buffer itself still shows source; `<leader>tm`
continues to control rendering explicitly. `<leader>ox` toggles unchecked/checked
tasks; `<leader>oc` cycles the full set of checkbox states.

## Layout convention

One directory per application ID, mirroring the target paths inside `$HOME`:

```text
config/
├── bash/
│   └── .bashrc                      → ~/.bashrc
├── fish/
│   └── .config/fish/                → ~/.config/fish/   (directory symlink)
└── omp/
    └── .omp/config.yml              → ~/.omp/config.yml
```

Rules:

- `config/<app>/` mirrors the target paths inside `$HOME`; every file in it is
  symlinked individually (`config/bash/.bashrc` → `~/.bashrc`,
  `config/fish/.config/fish/config.fish` → `~/.config/fish/config.fish`).
- Directories in the repo are not linked themselves — their files are. This
  merges cleanly into directories that already exist on the target system
  (for example `~/.config/caelestia` managed by Caelestia) without replacing
  foreign content. Empty directories are not reproduced.
- Files that already exist at a target path and are not our symlinks are
  archived to `~/.cache/dots/archived-configs/` instead of being overwritten.
- Existing directory symlinks along a managed file's path (for example an old
  Stow-managed `~/.config/nvim`) are detached and replaced with real directories.
  Only files from `dots` are then linked into those directories. The old source
  checkout is neither read for migration nor modified; its unmanaged state is
  not copied into the active configuration.

Behavior:

- During system provisioning, the applications role resolves which selected
  applications get their configuration deployed. The configuration-only
  playbook instead uses the explicitly selected config IDs and installs no
  packages.
- Re-running the playbook updates all symlinks. Files added later to
  `config/<app>/` are deployed on the next playbook run.
- When Herdr is selected, its bundled plugins are registered and
  `herdr-automatic-rename` v0.13.0 and `herdr-bar` v0.14.0 are installed from
  GitHub if their pinned versions are missing. A running server's configuration
  is then reloaded. Existing panes keep running; no server is started if Herdr
  is not running.

### Apply selected configs without reinstalling apps

Run as your normal user, without `sudo`:

```bash
cd ~/dots
ansible-playbook playbooks/configs.yml \
  -e '{"dotfiles_selected_apps":["neovim","fish","tmux"]}'
```

Directory-symlink detachment does not use the archive directory. Backups are
needed only when replacing regular config files. New archive directories belong
to the target user; if an earlier root-run left that directory owned by root,
ownership repair requires privilege escalation. Use `--ask-become-pass` for
such a config-only run.

For just Neovim, select `["neovim"]`. Herdr does not need to be selected again
when its configuration and navigation plugin are already installed. Restart
Neovim after applying its config. Reload an existing tmux server with
`tmux source-file ~/.tmux.conf`, and open a new fish shell for fish changes.

To reapply Herdr's own config, include `"herdr"`; this registers the bundled
navigation and update reminder plugins, installs the pinned automatic-rename and Bar plugins when needed,
and reloads a running server without downloading Herdr itself again.

The normal provisioning playbook and `bootstrap.sh` still install selected apps.
The config-only playbook requires those apps and their runtime dependencies to
already exist.

Selecting Bash, fish, Neovim or Herdr also selects the shared `git` configuration.
Full provisioning includes its Python runtime; config-only deployment still
installs no packages.

The fish `opencode`/`oc` root launcher mirrors the local tmux-only setup;
ordinary OpenCode subcommands remain usable outside tmux. tmux's optional
OpenRig resurrection hooks are enabled only when its local filter exists.
Neovim includes the local Quickfix mappings, Obsession session plugin, and
the Neovim 0.12 Treesitter compatibility module.
Cursor shape is explicitly configured: a thin vertical bar in Insert mode and
a block in all other modes.
Herdr uses `ui.host_cursor = "native"` so application cursor shapes remain
visible. Its default cell-drawn cursor on WSL otherwise appears as a block even
when Neovim requests a vertical bar. Native cursors may occasionally flicker
during redraws. Apply this setting to an existing session with
`herdr server reload-config`; pane processes keep running.

### Neogit

Neogit has its own plugin section at
`config/neovim/.config/nvim/lua/plugins/neogit/neogit.lua`, including the full
commented configuration from upstream's README. The process spinner is enabled;
the default in-editor view is a tab. Snacks Picker handles menu selection, and
Diffview is explicitly enabled as the diff viewer integration.

The leader is Space. Which-key labels the `<leader>g` group **Neogit**:

| Shortcut | Action |
|---|---|
| `<leader>gg` | Open Neogit in a tab |
| `<leader>gG` | Open Neogit in a floating window |
| `<leader>gf` | Fetch menu |
| `<leader>gp` / `<leader>gP` | Pull / push menu |
| `<leader>gc` | Commit menu |
| `<leader>gb` | Branch menu |
| `<leader>gl` | Log menu |
| `<leader>gm` | Merge menu |
| `<leader>gs` | Stash menu |
| `<leader>gw` | Worktree menu |
| `<leader>gd` | Diffview: working-tree and staged changes |
| `<leader>gh` | Diffview history of the current file; repository history in special/empty buffers |

Git action shortcuts (fetch, pull, push, commit, etc.) open Neogit popups; they do
not immediately change history. Inside Neogit, upstream's default mappings remain active.

In fish, `ngit` runs `nvim -c 'Neogit kind=replace'` in the current directory
and forwards additional arguments to Neovim. It uses the initial window rather
than adding an empty tab behind Neogit. The in-editor tab/floating mappings are
unchanged. Closing Neogit returns to Neovim; use `:qa` to leave the editor.
Open a new fish shell or source `~/.config/fish/config.fish` to load the changed
function in an existing shell.

Neogit uses the shared `git` command described below, not a shell function.
Fugitive is no longer registered; restart Neovim to unload an already loaded copy.

New plugin files are deployed by the configuration playbook described above.
Lazy installs Neogit and Diffview when missing; other plugin versions are not
updated by this configuration change.

### Reading changes with Neogit and Diffview

Diffview has its own commented configuration at
`config/neovim/.config/nvim/lua/plugins/diffview/diffview.lua`.
It uses the same `git` bridge. Normal comparisons use two side-by-side native
Neovim diff buffers; conflicts use a three-way layout. Window labels identify
the index, working tree and revisions. Default Diffview/native mappings remain
enabled.

Git's three change groups are distinct:

| Group | Meaning |
|---|---|
| Untracked | New files that Git has not added to the index |
| Unstaged | Changes to tracked files not yet included in the index |
| Staged | Changes already in the index, ready for the next commit |

A tracked file can have staged and unstaged changes simultaneously. New bridge
code and regression tests belong in version control; their initial untracked
status is not a reason to ignore them.

In Neogit, `Tab` expands a section/file/hunk, `s` stages the selected item, `u`
unstages it, and `cc` starts a commit. `x` discards changes; it is not unstage.
These inline diffs are Neogit's own display, not native diff windows.
With the Diffview integration, `d` opens the diff menu: `ds` shows staged changes,
`du` unstaged changes, and `dw` the working tree including untracked files.

In Diffview, select files with `j`/`k` and Enter in the file panel; use `Ctrl+w`
then `h`/`l` to move between windows. `Tab`/`Shift+Tab` select the next/previous
file. `g?` opens context help; `:DiffviewClose` closes the view.
In Normal mode, `<leader>wQ` runs `:tabclose` to close the entire current tab,
including all its Diffview windows. `<leader>wq` continues to close just one window.

Diffview code windows start with soft wrapping disabled, also when selecting
another file. `<leader>tw` works from the code windows, file panel, and history
panel, setting all diff code windows in that tab to the same wrap state.
From a panel, the first diff window supplies the current state; the panel's
own wrapping is never changed. Other tabs are unaffected. Outside Diffview
the shortcut still toggles only the current window.
Both revision and worktree windows use native `foldtext()` so closed folds
show their line count consistently.

Diffview uses the theme's standard native diff colors, without custom
backgrounds or side-specific color mappings. Enhanced highlighting stays
disabled.

Diffview windows use `fillchars` with `diff:~`: alignment placeholders appear
as repeated `~~~~`, not `----`, using the standard `DiffDelete` highlight.
Global `fillchars` and the single end-of-buffer `~` marker remain unchanged.

Normal comparisons (`<leader>gd`, Neogit's `dw`, or `:DiffviewOpen`) also start
with every code fold open, including when selecting another file. In their
code windows and file panel, `<leader>n` / `<leader>p` navigate changed hunks
instead of quickfix entries. The file panel also forwards `]c` / `[c` and
`<leader>zR` / `<leader>zM` to the code windows without moving panel focus.
Plain `zR` / `zM` in the file panel retain Diffview's native expand/collapse-all
actions for the directory tree; in a code window they still control code folds.
The last focused diff code window is the navigation target; before one is
selected, the layout's main window (normally the worktree) is used.

The normal file panel has a sticky, window-local winbar above its list.
It displays added/deleted line counts for the file currently shown in the
diff code windows, not the entry under the panel cursor. Counts follow file
changes and remain visible during horizontal or vertical panel scrolling.
Files without numstat data show `Keine Zeilenstatistik`, rather than misleading
zero counts. The header survives reopening the panel and does not modify the
global statusline, code-window winbars, or history-panel configuration.

File-history views (`<leader>gh`) keep their existing initial fold levels,
quickfix navigation, and the history panel's `zR` / `zM` commit-fold actions.
Actual quickfix windows retain quickfix shortcuts even inside a comparison
tab. Use `zM` in a code window or `<leader>zM` in the normal file panel to fold
unchanged code context on demand.

Quickfix and location-list windows also open without wrapping, including on
reopen. Their existing placement and sizing rules remain unchanged.

Native diff-mode remains applicable:

| Key/command | Meaning |
|---|---|
| `]c` / `[c` | Next / previous differing block (hunk) |
| `do` / `:diffget` | Obtain the other buffer's hunk in the current buffer |
| `dp` / `:diffput` | Put the current buffer's hunk into the other buffer |
| `:diffupdate` | Recalculate the comparison |
| `zR` / `zM` | Open / close all folds from a diff code window; native diff folds stay synchronized |
| `zh` / `zl` | Scroll horizontally left / right without wrapping |
| `zH` / `zL` | Scroll horizontally left / right by half a window |

`do`/`dp` change buffers, not just the display. For an unstaged comparison, left
is the index and right is the working tree; for a staged comparison, left is
HEAD and right is the index. Saving an index buffer updates staging. Read the
window labels before copying a hunk, especially in multi-way conflicts.
See `:help diff-mode`, `:help copy-diffs` and `:help diffview-staging`.

The Git bridge preserves Git's `/dev/null` sentinel rather than translating it
into a WSL UNC path; this is required for inline diffs of new, untracked files.

A fast `git status --untracked-files=no` does not measure full Neogit startup.
Neogit also runs status with untracked files, branch/ref queries and history
commands. Diffview improves navigation but does not remove those startup costs.

### Shared Git command on WSL

`~/.local/bin/git` is the common entry point for fish, Bash, Herdr and Neogit.
Its source and editor callback live in `config/git/.local/`. It requires the
existing Linux Git, Python 3, WSL utilities and Git for Windows; it installs
nothing at runtime.

| Effective repository location | Executable |
|---|---|
| Windows drive under `/mnt/<drive>/` | `/mnt/c/Program Files/Git/cmd/git.exe` |
| Linux filesystem | `/usr/bin/git` |

Routing accounts for `-C`, explicit Git directories and clone/init destinations,
not just the shell's current directory. Known path arguments and Git's structured
repository/worktree paths are translated between Windows and WSL. Commit messages,
diffs, file contents and remote URLs are not rewritten. Use `--` before ambiguous
file operands; arbitrary alias arguments are not interpreted as paths.

Windows worktree add/move/repair default to relative Git links, so new worktrees
remain readable from both operating systems without configuring each repository.
Explicit caller `-c worktree.useRelativePaths=...` settings still take precedence.
Existing broken worktree links are not automatically repaired.

Windows Git calls Linux commit/rebase editors through a short-lived private WSL
callback. This preserves Neogit's Linux RPC socket, including interactive rebases.
Neogit's headless editor jobs use piped Windows output to avoid a Windows console
cursor-query deadlock in its job PTY; interactive shell output remains attached
to the terminal. Windows failures are never retried with Linux Git.

Git settings, credentials and hooks still belong to the selected native Git
installation. This bridge does not copy credentials, convert hooks or replace
Windows Git's other external tools with Linux programs.

When WSL Git uses Windows Git Credential Manager globally for Azure, keep any
existing Linux-only GitHub credentials reachable with a host-specific override
in the untracked `~/.gitconfig`:

```gitconfig
[credential "https://github.com"]
    helper =
    helper = store
```

The empty helper resets the inherited helper list for GitHub only; Azure's
helper and `credential.https://dev.azure.com.useHttpPath` remain unchanged.
This reuses an existing `~/.git-credentials` file, which stores secrets in
plaintext. Never commit that file or copy its contents into diagnostics.

Open a new fish shell (`exec fish`) to remove the former shell-local Git function.
Restart Neovim after configuration changes. An already-running Herdr server
can use the bridge immediately if `~/.local/bin` precedes system Git in its
inherited PATH; changing a shell's PATH does not change a running server's PATH.
Do not stop a live Herdr session merely to refresh shell configuration.

Verify selection with `command -s git` in fish and `git --version` inside each
repository. `/usr/bin/git` remains available for an explicitly native Linux call.
Run the bridge regressions from the repository root:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests/git_bridge -v
```

The Windows PTY regression runs only when Git for Windows is available. Runtime
smokes also cover isolated Herdr worktree creation/removal and actual Neogit
staging, commit and interactive rebase editors on Windows-mounted repositories.

### omp live subagent display

omp's active user settings are in `~/.omp/agent/config.yml`, not
`~/.omp/config.yml`. The active file is currently machine-local rather than
deployed by this repository. To show every live internal subagent above the
editor, including its current or most recent tool activity, merge:

```yaml
display:
  pinnedAgents: full
  subagentLivePreview: true
```

This is a pinned list in the main pane, not a separate Agent Hub or a sidebar.
It does not create additional omp sessions or require Collab.

### Neovim toggles

WhichKey labels `<leader>e` as `[E]xplorer (nnn)`. The `[T]oggle` group uses
the feature name as its mnemonic:

| Shortcut | Feature | Scope |
|---|---|---|
| `<leader>tw` | `[W]rap` | Current window; soft wrapping, no file changes |
| `<leader>td` | `[D]iagnostics` | Current buffer's diagnostic decorations |
| `<leader>th` | Inlay `[H]ints` | Current buffer; only with a supporting attached LSP |
| `<leader>ts` | `[S]pell` | Current window; retains existing `spelllang` |
| `<leader>tl` | `[L]ist chars (whitespace)` | Current window; retains configured `listchars` |
| `<leader>tm` | `[M]arkdown rendering` | Current buffer, using the existing render-markdown plugin |

Diagnostics continue updating while hidden and remain available to Quickfix.
Inlay hints (type/parameter annotations) are separate from diagnostics, including
diagnostics whose severity is called `Hint`. The hints mapping is registered
only when an attached language server supports it.

Markdown rendering off removes the plugin decorations and uses `conceallevel=0`
for literal source navigation even in Normal mode. Turning it back on restores
the existing rendering and cursor-line source behavior (`anti_conceal`).
No second Markdown renderer or relative-number toggle is added.

### nnn picker and text preview

Fish and Bash use `NNN_OPTS=dHAc`: `/` filters without automatically entering
a unique matching directory; Enter confirms. `q` is ordinary text in the filter
and closes the current context during navigation, following native nnn behavior.
Ctrl+C remains unchanged; Esc Esc leaves Neovim terminal mode as before.
The `c` flag runs `NNN_OPENER=nvim` as a terminal application, including for
JSON (`application/json`) and other files not classified as `text/*`.

Automatic preview lives entirely in the application configurations:
- Fish's `functions/nnn.fish` runs the packaged nnn through an inline Python 3
  PTY helper and sends `P` after the first screen is drawn. User input is
  forwarded unchanged. The existing `n` function calls it and keeps cd-on-quit.
- Neovim's `lua/nnn_picker.lua` starts nnn directly and sends `P` once on its
  first terminal output, using Neovim's existing terminal channel.

There is no executable launcher in `~/.local/bin` and no modified nnn binary.
The built-in preview requires nnn 5.3+ and at least 86 terminal columns.
`P` still toggles the text/directory preview; image rendering is not configured.
In Fish, `command nnn` bypasses the preview function when native startup is wanted.

Neovim's `<leader>e` opens nnn in a full-width bottom split, starting in the
current file's directory. Enter picks a file, closes the picker and opens it
in the invoking window. Native `q` closes the current context, or the picker
when no other contexts remain. Unsaved buffers retain Neovim's normal
protection. This replaces `mini.files`, without installing another plugin.
The picker explicitly sets its own height (roughly one third of the screen)
and redraws the layout before starting nnn. It clears `winfixheight` only on
the picker window, so a small Quickfix window does not determine its initial
terminal size; Quickfix's own height option remains unchanged.

Activation matters: editing another checkout does not update symlinks pointing
at `~/dots`. New files such as `lua/nnn_picker.lua` and `functions/nnn.fish`
also need their own links under the respective active configuration directories.
Apply the selected configs from the persistent
checkout and restart Neovim and the shell. A Bash setup that executes Fish
before its exports uses Fish's `NNN_OPTS` setting.

### Herdr pane navigation

`Ctrl+a` is the prefix. After it, `n` creates a new tab and `Shift+n` creates a
new workspace. `c` and `[` both enter copy mode; the next-tab shortcut is disabled.

`Ctrl+a`, then `Space`, opens [Herdr Bar](https://github.com/jeffarese/herdr-bar)
v0.14.0 to search tabs, agents, named panes and spaces. Type to filter;
`Ctrl+n/p` moves, Enter jumps, `Ctrl+o` toggles the terminal preview, and
`Esc` or `Ctrl+c` closes it. The native Goto picker remains available on
`Ctrl+a`, then `g`; the space/session list stays on `Ctrl+a`, then `Tab`.

`Ctrl+a`, then `s`, opens a Spotify submenu in an 80%-size terminal popup.
The following key runs immediately, without Enter: `s` opens Spotatui,
`n` skips forward, `p` skips back one track, `+` / `-` changes volume by
five percentage points (clamped to 0–100), and Space toggles pause/resume.
Esc or `Ctrl+c` closes the menu. Herdr settings remain on `Ctrl+a`, then
`Shift+s`. The menu uses the installed `spotatui playback` CLI and its existing
login to control the active Spotify Connect device, even with the TUI closed.
For playback controls, the popup closes as soon as a detached worker starts,
without waiting for Spotify. Workers serialize actions so rapid volume changes
do not overwrite each other. Failures appear as Herdr notifications; raw CLI
output stays hidden. If the worker cannot start, the error stays in the menu.

Herdr 0.9.3 can discard the follow-up key while the popup is being opened.
In an isolated TUI test, 10 ms between `s` and the follow-up key worked,
but keys sent in one input burst did not. Wait for the menu if keys are
batched by RDP or the machine is busy; this is not a guaranteed timing limit.
The menu preserves keys queued in its terminal during Python startup.

Spotatui must already be installed. Quit any existing Spotatui instance first:
Spotatui rejects a second running instance. Press `q` in Spotatui's main view
to exit and close the popup. With native streaming disabled, Spotify playback
continues on the selected external device. Keys inside Spotatui go to the TUI,
so close it before using Herdr's prefix shortcuts again.

Bar's managed settings live at
`config/herdr/.config/herdr/plugins/config/herdr-bar/config.json`.
Both `auto_titles` and `tab_status` are disabled so Bar does not change tab
names or compete with the existing automatic-rename/focus-history setup.
The optional logo font is not installed; Bar can fall back to text labels.
Downloads stay in Herdr's plugin directory outside dots. Installation uses
the upstream platform binary and checksum verification, with the upstream
Cargo build fallback if downloading fails.

`Ctrl+h/j/k/l` invokes the bundled `vim-herdr-navigation` plugin directly,
without the `Ctrl+a` prefix. If Herdr was already running when the config was
installed, its old keybindings remain active until a reload. The installer now
reloads automatically; for an earlier installation or a manual config edit, run:

```bash
herdr server reload-config
```

This applies the bindings without stopping pane processes. Do not use
`herdr server stop` just to activate keybindings.

In copy mode, `Ctrl+b` / `Ctrl+f` move by pages and `Ctrl+u` / `Ctrl+d` by
half-pages. `q` exits without copying; `Esc` first clears an active selection
or search before exiting. `Ctrl+a`, then `b`, still opens scrollback in the editor.
Herdr 0.9.3 hardcodes copy-mode input handling and bypasses custom bindings
there, so `Ctrl+c` cannot be configured as an exit key. No global `Ctrl+c`
mapping is installed; process interruption outside copy mode is unchanged.


### Herdr last-tab and last-workspace navigation

The bundled `focus-history` plugin provides tmux-style back-and-forth:

| Shortcut | Target |
|---|---|
| `Ctrl+a`, then `l` | Last visited tab in the current workspace |
| `Ctrl+a`, then `Shift+l` | Last visited workspace |

Repeated presses toggle between the last two targets. Tab history is maintained
independently for each workspace; returning to a workspace does not replace its
previous tab with a tab from another workspace. Closed or moved targets are
filtered against live server state. Without a previous live target, focus stays
unchanged. The old global `last_pane` shortcut is disabled.

Previous targets carry the asterisk suffix ` *`: for example `1: omp *`
or `misc *`. Each workspace marks its own previous tab; only the previous
workspace is marked in the workspace list. The selected target itself is not
the marker's meaning. As focus changes or targets close, the marks move to the
new back-and-forth targets.

All other tabs reserve the same two terminal cells with a space followed by
U+2800 (BRAILLE PATTERN BLANK), an empty one-cell glyph that is not trimmable
whitespace. Switching the marker therefore does not change tab width. Actual
program/manual name changes may still change width. Only tabs receive reserved
slots; workspaces use the visible suffix alone.

Manual tab/workspace names remain the base text. Marker ownership is recorded
by object ID and exact decorated label, rather than by stripping every trailing
marker character or blank slot. Historical decorated spellings stay known until
the object closes, so in-flight automatic naming reads remain safe. Unrelated
manually typed stars/dots are preserved; deliberately reusing an earlier
decorated spelling on the same live object is indistinguishable from that
decoration. Stored ownership from the former middle-dot format is migrated
without treating arbitrary manually typed dots as old markers.

The expanded Agents sidebar displays unmarked context names via the
`$fh_workspace` and `$fh_tab` pane tokens supplied by `focus-history`.
`ui.sidebar.agents.rows` uses these instead of the decorated built-in workspace
and tab tokens. Agent names and status indicators remain native; stars and tab
padding stay in the Spaces list and tab bar only. Literal manually typed stars
are preserved as part of the base name.

Context tokens are updated when names or pane placement change, and cleared
when the plugin is disabled. This display configuration applies to the Agents
sidebar, not the native Goto picker's hardcoded labels.

The plugin lives in `config/herdr/.config/herdr/plugins/focus-history/`.
Selecting `"herdr"` in the configuration playbook distributes its files,
registers it via `herdr plugin link`, and reloads the keybindings. Requirements:
Herdr >= 0.9.3 and Python 3 >= 3.8; Python is included in the Herdr application
package selection.

A small background listener consumes the ordered socket focus subscriptions.
It starts on server startup, the first focus event after installation, or the
first action. One listener per Herdr socket keeps named sessions isolated.
History starts when the listener starts; prior visits cannot be reconstructed.
It is kept in memory and resets on listener/server restart, including after a
lost event stream. The listener exits when the server disconnects and checks
plugin enablement every 30 seconds. Histories are shared by clients attached to
the same server, since Herdr's focus events do not identify individual clients.
Private socket, lock, diagnostic log and marker-ownership JSON files live in
Herdr's plugin state directory, not in the repository. The naming config
refreshes the matching session's marker state at label-processing time, so
automatic renames do not mistake the suffix for a manual name even when a
naming pass was queued before the decoration. Ownership survives listener
restarts to remove stale decorations safely; visit history still starts fresh.

History regression checks:

```bash
python3 -B -m unittest discover \
  -s config/herdr/.config/herdr/plugins/focus-history -p 'test_*.py'
```

`-B` avoids bytecode files in the managed config tree; `-m unittest discover`
runs the tests from the directory selected with `-s`, matching `-p`.


### Herdr automatic tab names

[`herdr-automatic-rename`](https://github.com/qu8n/herdr-automatic-rename)
v0.13.0 labels tabs with only the running program, such as `1: omp`,
`2: fish` or `3: nvim`. Directory/branch context, agent session titles and
command arguments are disabled. Workspaces and agents receive no number prefix.
Manually assigned tab names retain their base text (for example `1: My editor`)
instead of following the running program. The new-tab name prompt is disabled
through `ui.prompt_new_tab_name = false`.

The Herdr application selection installs `jq` and Python. Configuration-only
deployment requires these dependencies, Bash and Herdr >= 0.9.3 to be installed
already, plus network access when either pinned GitHub plugin is missing.

Apply `"herdr"` and your shell's config ID (`"fish"` or `"bash"`) together.
Both managed shell configs source the installed plugin's hook when available;
the Bash config still launches Fish when Fish is installed. Open a new shell
to load the per-command hooks. Existing shells do not gain those hooks from a
Herdr config reload; plugin events still update tab names.

To return a manually named tab to automatic naming, run inside that tab:

```bash
herdr plugin action invoke herdr-automatic-rename.reset
```

Plugin downloads and runtime state stay outside the repository. The plugin
settings are managed in
`config/herdr/.config/herdr-automatic-rename/config.sh`, linked to
`~/.config/herdr-automatic-rename/config.sh`.

Version 0.13.0 has no configurable index format. The config overrides its
`ar_desired`, `ar_strip_prefix` and `ar_index_prefix` helpers together to use
`N: name`, including the shell-hook fast path. The readers accept old `[N]`
prefixes so existing automatic names migrate without being treated as manual
renames. Recheck these internal hooks when upgrading the pinned plugin version.


## Managed configurations

| App ID | Source in repo | Target | Notes |
|---|---|---|---|
| `bash` | `config/bash/.bashrc` | `~/.bashrc` | |
| `fish` | `config/fish/.config/fish/` | `~/.config/fish/` | `fish_variables` is machine-generated and deliberately not managed |
| `git` | `config/git/.config/git/` | `~/.config/git/` | User name/email intentionally excluded |
| `kitty` | `config/kitty/.config/kitty/` | `~/.config/kitty/` | |
| `neovim` | `config/neovim/.config/nvim/` | `~/.config/nvim/` | Kickstart-based |
| `tmux` | `config/tmux/.tmux.conf` | `~/.tmux.conf` | |
| `lazygit` | `config/lazygit/.config/lazygit/` | `~/.config/lazygit/` | |
| `btop` | `config/btop/.config/btop/` | `~/.config/btop/` | |
| `fastfetch` | `config/fastfetch/.config/fastfetch/` | `~/.config/fastfetch/` | |
| `starship` | `config/starship/.config/starship.toml` | `~/.config/starship.toml` | |
| `herdr` | `config/herdr/.config/` | `~/.config/herdr/`, `~/.config/herdr-automatic-rename/` | Herdr config, bundled `vim-herdr-navigation`, `focus-history` and `arch-update-reminder`, compact tab-name settings and Bar settings; deployment installs `herdr-automatic-rename` v0.13.0 and `herdr-bar` v0.14.0; downloads and runtime state are not managed files |
| `omp` | `config/omp/.omp/config.yml` | `~/.omp/config.yml` | German speech-to-text enabled |
| `niri` | `config/niri/` | `~/.config/` and `~/.local/bin/` | Niri, Waybar, Fuzzel, Mako, lock/idle, portals, session units, and helpers; automatic with niri desktop profiles or explicit config-only selection |
| `caelestia` | `config/caelestia/.config/caelestia/` | `~/.config/caelestia/` | `hypr-user.lua` (keybinds/config) + `hypr-vars.lua` (app overrides) + `shell.json` (launcher `vimKeybinds` enabled: Ctrl+J/N down, Ctrl+K/P up in launcher); applied when the profile enables Caelestia |

## Not managed (yet)

- **LeopardWM (Windows)** — local configuration at
  `%APPDATA%\leopardwm\config\config.toml`, not deployed by dots. Hotkeys use
  left `Alt` instead of `Ctrl+Alt`, including the mouse-wheel modifier;
  `Alt+Q` closes the focused window. Shift and Win layers are preserved.
  Emergency restore remains `Win+Ctrl+Escape`. Reload via the tray menu or
  `lwm reload`; `lwm query hotkeys` reports effective bindings and diagnostics.
  These global shortcuts take precedence over application Alt shortcuts;
  `Alt+Tab` opens LeopardWM's overview instead of the Windows window switcher;
  `Alt+Space` remains available to Windows or other applications.
  `Alt+,` / `Alt+.` pull a neighboring window into the focused column;
  `Alt+Shift+,` / `Alt+Shift+.` expel the focused window into its own column
  on the left / right, replacing the Shift+bracket bindings.
  Each `init-apps` invocation opens new application windows rather than
  reusing or closing existing ones, and finishes on workspace 9.
  The local Windows desktop `scripts/init-apps.bat` launches `init-apps.ps1`
  (outside dots). Before launching applications, it checks Windows animation
  effects and enables them when needed via `SystemParametersInfoW`. This runs
  once per invocation, without changing policies or adding scheduled tasks.
  Policies can disable animations again later; API failures produce a warning
  without preventing the application starts.
  It opens Firefox on workspace 1, PL/SQL Developer with
  `NoConnectionList nologon` on 2, one new Explorer window on 3, Visual Studio
  on 4, and a new Windows Terminal window running Herdr in WSL distribution
  `archlinux` on 9. Detaching from Herdr returns to the interactive Fish
  prompt in the same tab. The former Windows VirtualDesktop module is no longer used.
  All applications start in full-width columns (`column_width = 1.0`).
  These are normal tiled columns,
  not Windows maximization or fullscreen.
  Placement uses a marked temporary rule block, window-identity/readiness
  checks, and workspace-state verification rather than fixed startup delays.
  Rules are removed in `finally`; unrelated config edits outside the block
  are retained. A hard process kill can leave the block until the next run.
  During startup, avoid opening additional matching app windows or saving
  LeopardWM Settings. Later app launches have no fixed workspace assignment.
- **Hyprland base layout** — Caelestia v2 owns `~/.config/hypr/`
  (`hyprland.lua` plus the modular `hyprland/*.lua` files); replacing it with
  the old Omarchy-style `.conf` files would break the shell.
- **Hyprland user overrides** — managed as
  `config/caelestia/.config/caelestia/hypr-user.lua` (keybindings and config
  settings) plus `config/caelestia/.config/caelestia/hypr-vars.lua` (app
  overrides so Caelestia's own keybinds launch kitty, Firefox Developer
  Edition, nvim, and nautilus). Caelestia loads these at the end of its
  `hyprland.lua`, so every setting there wins over Caelestia defaults.
  Applied whenever the profile enables Caelestia (independent of the app
  catalog). Omarchy-specific bindings (Omarchy menu, webapp bindings,
  1Password) are documented as not ported inside `hypr-user.lua`.
- **Standalone `config/waybar`, `i3`, `wezterm`** — retained legacy files.
  Niri's active Waybar configuration belongs to `config/niri`, not the
  standalone legacy Waybar package.

## Adding an application configuration

1. Create `config/<app-id>/` with the files in the target layout (see the
   convention above). Application IDs match the catalog in
   `group_vars/Archlinux.yml`; desktop bundles such as `niri` are additionally
   selected by the desktop profile or explicitly by the config-only playbook.
2. Add a row to the table above.
