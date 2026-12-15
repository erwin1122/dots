function herdr --description 'Herdr with a daily informational Arch update reminder'
    # Keep the downloaded executable intact. Only interactive local TUI entry
    # points start the asynchronous helper; every argument passes through intact.
    set -l attach 0
    switch (count $argv)
        case 0
            set attach 1
        case 1
            if test "$argv[1]" = --handoff; or string match -q -- '--session=?*' "$argv[1]"
                set attach 1
            end
        case 2
            if test "$argv[1]" = --session; and test -n "$argv[2]"; and not string match -q -- '-*' "$argv[2]"
                set attach 1
            else if test "$argv[1]" = --handoff; and string match -q -- '--session=?*' "$argv[2]"
                set attach 1
            else if test "$argv[2]" = --handoff; and string match -q -- '--session=?*' "$argv[1]"
                set attach 1
            end
        case 3
            if test "$argv[1]" = session; and test "$argv[2]" = attach; and test -n "$argv[3]"; and test "$argv[3]" != help; and not string match -q -- '-*' "$argv[3]"
                set attach 1
            else if test "$argv[1]" = --session; and test "$argv[3]" = --handoff; and test -n "$argv[2]"; and not string match -q -- '-*' "$argv[2]"
                set attach 1
            else if test "$argv[1]" = --handoff; and test "$argv[2]" = --session; and test -n "$argv[3]"; and not string match -q -- '-*' "$argv[3]"
                set attach 1
            end
    end
    if test $attach = 1; and status is-interactive; and isatty stdin; and isatty stdout; and command -q python3
        set -l config_root "$HOME/.config"
        if set -q XDG_CONFIG_HOME; and test -n "$XDG_CONFIG_HOME"
            set config_root "$XDG_CONFIG_HOME"
        end
        set -l helper "$config_root/herdr/plugins/arch-update-reminder/reminder.py"
        if test -f "$helper"
            command python3 "$helper" launch (command -s herdr) $argv </dev/null >/dev/null 2>&1 &
            disown $last_pid
        end
    end
    command herdr $argv
end
