#!/usr/bin/env bash
set -Eeuo pipefail

readonly REPOSITORY="https://github.com/erwin1122/dots.git"
readonly DESTINATION="${HOME}/dots"
sudo_options=()
# Read the vendor identity before choosing the platform-specific default.
if [[ -r /etc/os-release ]]; then
  . /etc/os-release
else
  printf '%s\n' "Cannot identify this system: /etc/os-release is missing." >&2
  exit 1
fi

if [[ "${ID:-}" == "debian" ]]; then
  platform="debian"
  profile="${1:-server}"
  playbook="debian-server.yml"
  # Keep this list in sync with debian_application_catalog in group_vars/Debian.yml.
  supported_apps=(
    bash fish tmux tmux-plugin-manager fzf fd ripgrep bat eza btop fastfetch
    zoxide starship lazygit tldr neovim git github-cli clang rust dotnet-sdk
    luarocks mise tree-sitter-cli docker lazydocker claude-code
    github-copilot-cli opencode herdr omp nnn
  )
else
  platform="arch"
  profile="${1:-full}"
  playbook="arch.yml"
  desktop="${DOTS_DESKTOP:-niri}"
  supported_apps=(
    bash fish tmux tmux-plugin-manager kitty neovim git github-cli fzf fd
    ripgrep bat eza btop fastfetch zoxide starship lazygit lazydocker tldr
    clang rust dotnet-sdk luarocks mise tree-sitter-cli
    firefox-developer-edition librewolf bitwarden obsidian typora
    signal-desktop spotify localsend
    nautilus libreoffice gnome-disk-utility gnome-calculator
    mpv obs-studio kdenlive pinta xournalpp imv
    virt-manager docker claude-code github-copilot-cli opencode steam herdr omp nnn
  )
fi
selected_apps=()

usage() {
  cat <<'EOF'
Usage:
  curl -fsSL https://raw.githubusercontent.com/erwin1122/dots/main/bootstrap.sh | bash -s -- [profile] [app-id ...]
EOF
  if [[ "${platform}" == "debian" ]]; then
    cat <<'EOF'

Debian 13 (trixie), aarch64/ARM64 profiles:
  server       Command-line, development, containers, and AI tools (default)
  custom       Install only the supported app IDs supplied after the profile
  select       Interactively choose supported app IDs from the terminal

Desktop profiles and GUI applications are not supported on Debian.
EOF
  else
    cat <<'EOF'

Arch Linux profiles:
  full         Daily-driver desktop, including gaming (default)
  workstation  Daily-driver desktop without gaming
  server       Command-line, development, containers, and AI tools
  custom       Install only the app IDs supplied after the profile
  select       Interactively choose app IDs from the terminal

Arch desktop backend (full/workstation only):
  DOTS_DESKTOP=niri      Scrolling desktop with Waybar (default)
  DOTS_DESKTOP=hyprland  Legacy Hyprland with Caelestia and hyprmod
EOF
  fi
  printf '\nAvailable app IDs:\n%s\n' "${supported_apps[*]}"
  cat <<'EOF'

Environment:
  DOTS_NONINTERACTIVE=1  Never prompt for anything (fails instead of asking)
  DOTS_SUDO_PASSWORD=..  Sudo password for TTY-less runs; export it before
                         piping so it reaches the script:
                           export DOTS_SUDO_PASSWORD=...
                           curl ... | bash -s -- server
                         Automation/tests only — an interactive terminal
                         prompts without it.
EOF
}

if [[ "${profile}" == "-h" || "${profile}" == "--help" ]]; then
  usage
  exit 0
fi

# Reject unsupported systems before prompting or installing bootstrap packages.
if [[ "${platform}" == "debian" ]]; then
  if [[ "${VERSION_ID:-}" != "13" || "$(uname -m)" != "aarch64" ]] ||
    ! command -v dpkg >/dev/null 2>&1 ||
    [[ "$(dpkg --print-architecture)" != "arm64" ]]; then
    printf '%s\n' "Debian support requires Debian 13 (trixie) with an aarch64 kernel and ARM64 userspace." >&2
    exit 1
  fi
  if [[ "${profile}" != "server" && "${profile}" != "custom" && "${profile}" != "select" ]]; then
    printf '%s\n' "Debian supports server, custom, and select only; desktop profiles are Arch-only." >&2
    exit 2
  fi
elif ! command -v pacman >/dev/null 2>&1; then
  printf '%s\n' "This bootstrap supports Arch Linux and Debian 13 (trixie) on ARM64 only." >&2
  exit 1
fi

if [[ "${platform}" == "arch" && "${desktop}" != "niri" && "${desktop}" != "hyprland" ]]; then
  printf '%s\n' "Unsupported desktop backend: ${desktop}. Choose niri or hyprland." >&2
  exit 2
fi

case "${profile}" in
  full|workstation|server)
    if [[ "$#" -gt 1 ]]; then
      usage >&2
      exit 2
    fi
    ;;
  custom)
    shift
    selected_apps=("$@")
    if [[ "${#selected_apps[@]}" -eq 0 ]]; then
      printf '%s\n' "The custom profile requires at least one application ID." >&2
      exit 2
    fi
    ;;
  select)
    if [[ "$#" -gt 1 || "${DOTS_NONINTERACTIVE:-0}" == "1" || ! -r /dev/tty ]]; then
      printf '%s\n' "Interactive selection requires a terminal, no extra arguments, and prompting enabled." >&2
      exit 2
    fi

    printf 'Available app IDs:\n%s\n\n' "${supported_apps[*]}" >/dev/tty
    printf '%s\n' "Enter comma-separated IDs, for example: tmux,neovim,docker" >/dev/tty
    printf '%s' "Applications: " >/dev/tty
    IFS=',' read -r -a selected_apps </dev/tty
    for index in "${!selected_apps[@]}"; do
      selected_apps[$index]="${selected_apps[$index]// /}"
    done
    profile="custom"
    ;;
  *)
    usage >&2
    exit 2
    ;;
esac
# Validate custom IDs before any package-manager or repository mutation.
if [[ "${profile}" == "custom" && "${#selected_apps[@]}" -eq 0 ]]; then
  printf '%s\n' "Select at least one application ID." >&2
  exit 2
fi
for app in "${selected_apps[@]}"; do
  if [[ ! "${app}" =~ ^[a-z0-9-]+$ ]]; then
    printf '%s\n' "Invalid application ID: ${app}" >&2
    exit 2
  fi
  if [[ "${platform}" == "debian" && " ${supported_apps[*]} " != *" ${app} "* ]]; then
    printf '%s\n' "Unsupported Debian application ID: ${app}. Use --help for supported IDs." >&2
    exit 2
  fi
done

if [[ "$(id -u)" -eq 0 ]]; then
  printf '%s\n' "Run this bootstrap script as your normal user, not as root." >&2
  exit 1
fi

# One trap owns both temporary files, including failures before Ansible starts.
extra_vars_file=""
askpass_file=""
cleanup() {
  [[ -z "${extra_vars_file}" ]] || rm -f -- "${extra_vars_file}"
  [[ -z "${askpass_file}" ]] || rm -f -- "${askpass_file}"
}
trap cleanup EXIT


if [[ "${DOTS_NONINTERACTIVE:-0}" == "1" ]]; then
  sudo_options+=(--non-interactive)
fi

# Without a TTY (curl | bash, SSH without -t) sudo cannot prompt for a
# password. DOTS_SUDO_PASSWORD supplies it through a throwaway askpass
# helper. Only use this for automation; interactively, leave it unset so
# sudo prompts normally. Askpass replaces --non-interactive: sudo rejects
# the -A --non-interactive combination in a full session environment
# ("a password is required"), while askpass alone already cannot prompt.
if [[ -n "${DOTS_SUDO_PASSWORD:-}" ]]; then
  sudo_options=()
  askpass_file="$(mktemp)"
  # Read the inherited secret at runtime; never embed it in executable shell text.
  cat >"${askpass_file}" <<'EOF'
#!/bin/sh
printf '%s\n' "${DOTS_SUDO_PASSWORD}"
EOF
  export DOTS_SUDO_PASSWORD
  chmod 700 "${askpass_file}"
  export SUDO_ASKPASS="${askpass_file}"
  sudo_options+=(-A)
fi

if [[ "${platform}" == "arch" && "${profile}" != "server" ]]; then
  available_mb=$(df -Pm "${HOME}" | awk 'NR==2 {print $4}')
  # Full desktop profiles include several AUR applications; legacy Caelestia
  # also builds Quickshell. Reserve room for temporary build trees.
  if [[ "${profile}" == "custom" ]]; then
    required_mb=3000
  else
    required_mb=5000
  fi
  if (( available_mb < required_mb )); then
    printf '%s\n' \
      "Only ${available_mb} MB of disk space is available under ${HOME}." \
      "The ${profile} profile needs about ${required_mb} MB free:" \
      "application downloads and temporary AUR builds use several GB." >&2
    printf '  Free space and re-run, or use a smaller profile:\n' >&2
    printf '  curl -fsSL https://raw.githubusercontent.com/erwin1122/dots/main/bootstrap.sh | bash -s -- server\n' >&2
    exit 1
  fi
fi

if [[ "${platform}" == "debian" ]]; then
  sudo "${sudo_options[@]}" apt-get update
  sudo "${sudo_options[@]}" /usr/bin/env DEBIAN_FRONTEND=noninteractive \
    apt-get install --yes --no-install-recommends ansible-core git ca-certificates
else
  sudo "${sudo_options[@]}" pacman -Syu --needed --noconfirm ansible git base-devel
fi

if [[ -d "${DESTINATION}/.git" ]]; then
  git -C "${DESTINATION}" pull --ff-only
else
  git clone "${REPOSITORY}" "${DESTINATION}"
fi

extra_vars_file="$(mktemp)"
{
  printf 'dotfiles_user: %s\n' "${USER}"
  printf 'dotfiles_home: %s\n' "${HOME}"
  printf 'dotfiles_profile: %s\n' "${profile}"
  if [[ "${platform}" == "arch" ]]; then
    printf 'dotfiles_desktop: %s\n' "${desktop}"
  fi
  if [[ "${#selected_apps[@]}" -eq 0 ]]; then
    printf 'dotfiles_selected_apps: []\n'
  else
    printf 'dotfiles_selected_apps:\n'
    for app in "${selected_apps[@]}"; do
      printf '  - %s\n' "${app}"
    done
  fi
} >"${extra_vars_file}"

cd "${DESTINATION}"
sudo "${sudo_options[@]}" -i /usr/bin/env \
  "ANSIBLE_CONFIG=${DESTINATION}/ansible.cfg" \
  "ANSIBLE_ROLES_PATH=${DESTINATION}/roles" \
  /usr/bin/ansible-playbook \
  --inventory "${DESTINATION}/inventories/localhost.yml" \
  "${DESTINATION}/playbooks/${playbook}" \
  --extra-vars "@${extra_vars_file}"
