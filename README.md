# dots

Reproducible Arch Linux setup with **niri** as the default desktop: Waybar,
Fuzzel, Mako, and Swaylock/Swayidle. The legacy Hyprland + Caelestia backend
remains optional. KDE Plasma, SDDM, and already installed legacy desktop
packages/configs are preserved as fallback sessions.

## Install

After following the Archinstall tutorial, run this as the normal user. With no
arguments, Arch installs the complete daily-driver profile with niri:

```bash
curl -fsSL https://raw.githubusercontent.com/erwin1122/dots/main/bootstrap.sh | bash
```

The bootstrap installs dependencies, clones or updates `~/dots`, then runs
the versioned local Ansible playbook. Review [`bootstrap.sh`](bootstrap.sh)
before using a changed revision. Debian 13 ARM64 instead defaults to the
server profile; graphical desktops remain Arch-only.

### Migrate an existing Arch desktop without reinstalling applications

From the local checkout, as your normal user:

```bash
cd ~/dots
ansible-playbook playbooks/desktop.yml --ask-become-pass
```

This installs only the niri desktop packages and deploys `config/niri`.
It does not pull this repository, run application profiles, remove old desktop
packages, change the display manager, or log out/restart your current session.
After you choose to log out, select **niri** in SDDM. See
[desktop migration, session behavior, and keybindings](docs/configs.md#niri-desktop-and-migration).

Choose the legacy backend explicitly:

```bash
# Desktop-only installation from the checkout:
ansible-playbook playbooks/desktop.yml --ask-become-pass -e dotfiles_desktop=hyprland

# Complete installation through bootstrap:
curl -fsSL https://raw.githubusercontent.com/erwin1122/dots/main/bootstrap.sh | DOTS_DESKTOP=hyprland bash
```

`DOTS_DESKTOP=niri|hyprland` maps to Ansible's `dotfiles_desktop`. It selects the
backend for Arch `full`/`workstation`; `server`, `custom`, and `select` do not
implicitly install a desktop. The niri backend does not install Caelestia or
hyprmod.

### Apply configs locally

Configuration-only deployment installs no packages:

```bash
cd ~/dots
ansible-playbook playbooks/configs.yml \
  -e '{"dotfiles_selected_apps":["neovim","fish","tmux"]}'

# All niri and companion configs/scripts:
ansible-playbook playbooks/configs.yml -e '{"dotfiles_selected_apps":["niri"]}'
```

Regular conflicting files are archived; old directory symlinks are detached
without modifying their source checkout. See [docs/configs.md](docs/configs.md),
including ownership repair for backups from earlier root-run provisioning.
Herdr need not be selected again for Neovim navigation if already configured.

## Tutorials

- [Install Arch Linux with KDE Plasma and SDDM](docs/archinstall-kde-plasma.md)
- [Application catalog and installation profiles](docs/applications.md)

## Profiles

```bash
# Daily-driver niri desktop, including Steam (default)
curl -fsSL https://raw.githubusercontent.com/erwin1122/dots/main/bootstrap.sh | bash -s -- full

# Niri desktop without gaming
curl -fsSL https://raw.githubusercontent.com/erwin1122/dots/main/bootstrap.sh | bash -s -- workstation

# No graphical desktop
curl -fsSL https://raw.githubusercontent.com/erwin1122/dots/main/bootstrap.sh | bash -s -- server

# Select applications from an interactive terminal prompt
curl -fsSL https://raw.githubusercontent.com/erwin1122/dots/main/bootstrap.sh | bash -s -- select
```

Apps can also be installed through `custom`; see the
[application catalog](docs/applications.md). Selected applications with managed
configs receive per-file symlinks into the user's home.
