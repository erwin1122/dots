# Application catalog

The Arch catalog contains applications and intentionally selected developer
tools, not transitive dependencies: Pacman and Yay resolve those themselves.
It uses official Arch repositories and the AUR, without Omarchy packages or
configuration. Debian has a separate catalog in `group_vars/Debian.yml`.

## Profiles

| Profile | Contents |
|---|---|
| `full` | Daily-driver niri desktop and application groups below, including Steam |
| `workstation` | `full` without the gaming group |
| `server` | Shell/CLI, development, containers, and AI tools; no graphical desktop |
| `custom` | Only explicitly supplied application IDs; no desktop profile is implied |

Use a named profile:

```bash
curl -fsSL https://raw.githubusercontent.com/erwin1122/dots/main/bootstrap.sh | bash -s -- workstation
```

Arch `full` and `workstation` default to `dotfiles_desktop=niri`. To choose
the retained Hyprland + Caelestia backend instead:

```bash
curl -fsSL https://raw.githubusercontent.com/erwin1122/dots/main/bootstrap.sh | DOTS_DESKTOP=hyprland bash -s -- workstation
# From an existing checkout:
DOTS_DESKTOP=hyprland bash ~/dots/bootstrap.sh workstation
```

`DOTS_DESKTOP=niri|hyprland` is validated before provisioning and passed to
Ansible as `dotfiles_desktop`. `server`, `custom`, and `select` do not imply
a desktop regardless of that setting. Debian's supported profiles and package
selection are unchanged.

For an existing Arch installation, install just the desktop and its configs
without updating the checkout or reinstalling application profiles:

```bash
cd ~/dots
ansible-playbook playbooks/desktop.yml --ask-become-pass
# Optional legacy backend:
ansible-playbook playbooks/desktop.yml --ask-become-pass -e dotfiles_desktop=hyprland
```

Run as the normal target user; only the system-package roles elevate privileges.
The default niri path uses official repository packages and a pinned NiriMod
Python source release; it does not run the AUR role. The legacy path additionally
builds Yay if needed and installs
Caelestia and hyprmod through the AUR. The playbook does not upgrade the whole
system or refresh package databases; keep Arch up to date normally before
using it. It does not change SDDM, remove fallback desktops, or end the session.
See [migration and keybindings](configs.md#niri-desktop-and-migration).

Install individual applications without a desktop profile:

```bash
curl -fsSL https://raw.githubusercontent.com/erwin1122/dots/main/bootstrap.sh | bash -s -- custom tmux neovim spotify
```

Or choose comma-separated application IDs interactively:

```bash
curl -fsSL https://raw.githubusercontent.com/erwin1122/dots/main/bootstrap.sh | bash -s -- select
```

## Debian 13 on ARM64

The bootstrap also supports Debian 13 (trixie), including Raspberry Pi OS
reporting `ID=debian`, with an `aarch64` kernel and `arm64` Debian userspace.
Other Debian versions, x86 systems, and 32-bit userspace are rejected before
package installation. Arch keeps its existing installation path.

On Debian the default profile is `server`; `custom` and interactive `select`
are also supported. Desktop profiles and desktop application IDs are rejected.
`server` includes all shell/CLI, development, container, and AI applications
listed below, plus `nnn` and Docker's Lazydocker dependency. It is a full
terminal development environment, not a minimal server installation.

From an updated checkout, run as the normal target user, not root:

```bash
bash ~/dots/bootstrap.sh server
# Or select fewer applications:
bash ~/dots/bootstrap.sh custom fish neovim git
```

The bootstrap updates the APT package index and installs Ansible, Git, and
certificates, then runs `playbooks/debian-server.yml`. It does not run a
system-wide `apt upgrade` or `full-upgrade`. As before, it updates the
`~/dots` checkout with `git pull --ff-only` before provisioning.

Installation sources:

- Debian packages for available tools and native build/runtime dependencies.
  Debian's `fd-find`, `bat`, `tealdeer`, and `gh` provide `fd`, `bat`, `tldr`,
  and `github-cli`; conventional `fd`/`bat` command names are linked locally.
- Pinned, checksum-verified official ARM64 releases for Neovim, Lazydocker,
  mise, tree-sitter, .NET, Claude Code, Copilot CLI, OpenCode, Herdr, and omp.
  Complete runtime trees live under `/opt/dots`, with commands linked from
  `/usr/local/bin`; download cache files live under `/var/cache/dots`.
  These tools are not managed or updated by APT. Change their pins in
  `group_vars/Debian.yml` and rerun provisioning to update them.
- A pinned upstream nnn source revision, built locally with Nerd Font icons
  and native preview. Debian's nnn 5.0 is too old for this configuration;
  upstream v5.3 also needs its subsequent preview allocation fix.
- TPM from a pinned Git revision in `~/.tmux/plugins/tpm`.

Custom selections include dependencies required by the shipped configs:
tmux/Herdr pull in Fish and TPM; Fish includes Neovim and nnn; Neovim includes
Git, fd, ripgrep, tree-sitter, and native/Node build prerequisites.
Selecting Docker also installs Lazydocker, enables Docker, and grants the
user Docker-group membership. That group effectively grants root-level
access. Log in again for the group and Fish login-shell changes to apply.
If Docker cannot start immediately, provisioning reports the failure;
reboot and inspect `systemctl status docker.service`.

The bootstrap needs network access and a user with working `sudo`. Downloads,
the .NET SDK, compiler toolchains, and native builds require substantial disk
space; use `custom` if those server-profile tools are not needed.


## Applications

| Group | Application IDs | Source |
|---|---|---|
| Shell and CLI | `bash`, `fish`, `tmux`, `tmux-plugin-manager`, `fzf`, `fd`, `ripgrep`, `bat`, `eza`, `btop`, `fastfetch`, `zoxide`, `starship`, `lazygit`, `tldr`, `nnn` | Arch; `tmux-plugin-manager` from AUR |
| Development | `neovim`, `git`, `github-cli`, `clang`, `rust`, `dotnet-sdk`, `luarocks`, `mise`, `tree-sitter-cli` | Arch |
| Terminal | `kitty`, `lazydocker` | Arch |
| Browser and knowledge | `firefox-developer-edition`, `librewolf`, `bitwarden`, `obsidian`, `typora` | Arch; `typora` from AUR |
| Communication | `signal-desktop`, `spotify`, `localsend` | Arch; `spotify` and `localsend-bin` from AUR |
| Office and files | `nautilus`, `libreoffice`, `gnome-disk-utility`, `gnome-calculator` | Arch |
| Media and creative work | `mpv`, `obs-studio`, `kdenlive`, `pinta`, `xournalpp`, `imv` | Arch |
| Virtualization | `virt-manager` | Arch; also installs QEMU, libvirt, SWTPM, DNSMasq, OVMF, and Virt Viewer |
| Containers | `docker` | Arch; also installs Docker Compose and Lazydocker |
| AI coding tools | `claude-code`, `github-copilot-cli`, `opencode`, `herdr`, `omp` | AUR for Claude Code and the Copilot CLI binary; Arch for OpenCode; GitHub release binaries for Herdr and omp |
| Gaming | `steam` | Arch `multilib`; only in `full` |
| Legacy desktop tool | `hyprmod` | AUR; installed only with the Hyprland backend (or explicit custom selection) |

The `firefox-developer-edition` entry also installs the German language pack.
For the optional legacy backend, Caelestia's default Firefox and Foot components
are disabled: this setup uses Firefox Developer Edition plus LibreWolf and Kitty
instead. Niri does not install Caelestia, Hyprland components, or hyprmod.

Niri's desktop package set includes Waybar, Fuzzel, Mako, Swaylock, Swayidle,
Swaybg, Xwayland Satellite, Kitty, Python, jq, clipboard tools, screenshot
tools, brightness/player/audio controls, NetworkManager and its tray applet,
a polkit agent, GNOME Keyring, GTK/GNOME portals, fonts, and the GTK/Zenity
runtime for the wallpaper chooser and NiriMod settings editor. These are desktop
dependencies, not additional application-profile selections.

`nnn` is included in Arch's shared CLI group (`full`, `workstation`, and
`server`) and is also selectable through `custom nnn`. The existing Fish
wrapper does not install its binary. Nautilus and Thunar remain the graphical
file managers in the desktop setup.

## Arch release binaries

Herdr and omp are not packaged in Arch repositories or the AUR. They are
installed directly from their GitHub release pages into `~/.local/bin` via
`get_url`; on re-runs the binary is only re-downloaded when the release is
newer than the installed one.

## Service changes

Selecting `docker` enables `docker.service` and adds the configured user to
the `docker` group. Selecting `virt-manager` enables `libvirtd.service` and
adds the user to the `libvirt` and `kvm` groups. Log out and back in after
either group change.

Selecting Steam enables the Arch `multilib` repository before installation.
The profile detects Nvidia, AMD, Intel, and Virtio GPUs and adds the matching
32-bit Vulkan driver so Pacman does not prompt for a provider. Advanced users
can override this with `dotfiles_steam_vulkan_driver`.

Before AUR builds, the installer clears the package-download cache and then
installs AUR apps one at a time with build cleanup. This keeps the `full`
profile viable on moderately sized VM disks.

## Configuration migration

Application configuration lives in [`config/`](../config) and is deployed by
the `configs` role as symlinks into `$HOME` for selected applications. Desktop
profiles automatically add the selected backend's configuration; the standalone
desktop playbook deploys only that backend. Configuration-only selection also
supports `niri` directly without installing any packages. See
[`docs/configs.md`](configs.md) for the full catalog, layout convention, and
behavior.
