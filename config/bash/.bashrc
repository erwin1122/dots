# ~/.bashrc

# Prefer the shared Git bridge before the interactive guard and fish handoff.
case "$PATH" in
  "$HOME/.local/bin"|"$HOME/.local/bin":*) ;;
  *) export PATH="$HOME/.local/bin${PATH:+:$PATH}" ;;
esac

# Only in interactive shells
[[ $- != *i* ]] && return

# Launch fish as interactive shell if available
if command -v fish &>/dev/null; then
  exec fish
fi

# Aliases
alias ls='ls -a --color=auto'
alias ll='ls -l -a --color=auto'
alias grep='grep --color=auto'
alias lg='lazygit'
if [[ -d /mnt/c/git ]]; then
  alias gg='cd /mnt/c/git'
fi

# Prompt
PS1='[\u@\h \W]\$ '

# tmux autostart: nur wenn nicht schon in tmux und echtes TTY
if [ -z "$TMUX" ] && [ -t 1 ]; then
  tmux attach || tmux new-session || true
fi

# Variable exports
# A: confirm unique directory matches; c: run the nvim opener in the terminal.
export NNN_OPTS="dHAc"
export NNN_OPENER="nvim"
export EDITOR="nvim"
export VISUAL="nvim"

# Wrapper for nnn
n() {
  # Block nesting of nnn in subshells
  [ "${NNNLVL:-0}" -eq 0 ] || {
    echo "nnn is already running"
    return
  }

  # The behaviour is set to cd on quit (nnn checks if NNN_TMPFILE is set)
  # If NNN_TMPFILE is set to a custom path, it must be exported for nnn to
  # see. To cd on quit only on ^G, remove the "export" and make sure not to
  # use a custom path, i.e. set NNN_TMPFILE *exactly* as follows:
  #      NNN_TMPFILE="${XDG_CONFIG_HOME:-$HOME/.config}/nnn/.lastd"
  export NNN_TMPFILE="${XDG_CONFIG_HOME:-$HOME/.config}/nnn/.lastd"

  # Unmask ^Q (, ^V etc.) (if required, see `stty -a`) to Quit nnn
  # stty start undef
  # stty stop undef
  # stty lwrap undef
  # stty lnext undef

  # The command builtin allows one to alias nnn to n, if desired, without
  # making an infinitely recursive alias
  command nnn -e "$@"

  [ ! -f "$NNN_TMPFILE" ] || {
    . "$NNN_TMPFILE"
    rm -f -- "$NNN_TMPFILE" >/dev/null
  }
}

# Load after prompt setup; no-op outside Herdr or before plugin installation.
for hook in "$HOME"/.config/herdr/plugins/github/herdr-automatic-rename-*/shell/hook.bash; do
  if [[ -r "$hook" ]]; then
    source "$hook"
    break
  fi
done
unset hook
