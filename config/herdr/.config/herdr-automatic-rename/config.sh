# Show only the running program; manually assigned names remain authoritative.
TAB_CONTEXT=0
AGENT_TITLES=0
AGENT_TRANSCRIPT=0
SHOW_PROGRAM_ARGS=0
AUTO_INDEX_TABS=1
AUTO_INDEX_WORKSPACES=0
AUTO_INDEX_AGENTS=0

# Cache this server's atomically published, single-line history JSON. Recheck
# its raw bytes at use time; unchanged ownership needs no extra jq process.
# NUL-delimited fields preserve spaces and literal dots in manually chosen names.
ar_focus_load() {
    AR_FOCUS_OBJECTS=() AR_FOCUS_DECORATED=() AR_FOCUS_ORIGINAL=()
    AR_FOCUS_FILE='' AR_FOCUS_RAW=''
    local file kind scope id decorated original key
    local -a files=()
    [[ -n ${HERDR_SOCKET_PATH:-} ]] || return 0
    if [[ -n ${1:-} && -f $1 ]]; then
        files+=("$1")
    else
        for file in "${XDG_STATE_HOME:-$HOME/.local/state}/herdr/plugins/focus-history/"*.json; do
            [[ -f $file ]] && files+=("$file")
        done
    fi
    (( ${#files[@]} )) || return 0
    while IFS= read -r -d '' kind &&
          IFS= read -r -d '' scope &&
          IFS= read -r -d '' id &&
          IFS= read -r -d '' decorated &&
          IFS= read -r -d '' original; do
        key="$scope"$'\037'"$id"
        case $kind in
            session)
                AR_FOCUS_FILE=$id
                AR_FOCUS_RAW=$decorated ;;
            owned)
                AR_FOCUS_OBJECTS+=("$key")
                AR_FOCUS_DECORATED+=("$decorated")
                AR_FOCUS_ORIGINAL+=("$original") ;;
        esac
    done < <(jq -Rnrj --arg socket "$HERDR_SOCKET_PATH" '
        first(inputs
            | . as $raw | (try fromjson catch empty)
            | select(.socket == $socket)
            | {state: ., raw: $raw, path: input_filename}) // empty
        | . as $session | .state as $state
        | (["session", "", $session.path, $session.raw, ""]), (
            ($state.labels // {}) | to_entries[]
            | select(.key == "tabs" or .key == "workspaces")
            | .key as $scope | (.value // {}) | to_entries[]
            | .key as $id | (.value // {}) | to_entries[]
            | ["owned", $scope, $id, .key, .value]
          )
        | .[] | ., "\u0000"
    ' "${files[@]}" 2>/dev/null)
}
ar_focus_load

# A rename invocation may wait or reconcile several times after sourcing config.
# Read after obtaining its label, so prepublished ownership covers that label.
# Historical exact ownership is retained by the daemon for stale snapshots.
ar_focus_refresh() {
    local raw=''
    if [[ -n ${AR_FOCUS_FILE:-} && -f $AR_FOCUS_FILE ]]; then
        IFS= read -r raw < "$AR_FOCUS_FILE" || :
        [[ $raw == "$AR_FOCUS_RAW" ]] && return 0
        ar_focus_load "$AR_FOCUS_FILE"
    else
        ar_focus_load
    fi
}

# v0.13.0 callers expose these object IDs through Bash's dynamic locals.
# Inspect the call stack, not just a variable name: agents also have a `tid`,
# and the tab full pass calls ar_ws_base with a workspace-local `wid`.
ar_focus_object() {
    local frame
    for frame in "${FUNCNAME[@]:1}"; do
        case $frame in
            ar_renumber_workspaces|ar_ws_base|ar_fast_workspace)
                focus_scope=workspaces
                focus_id=${wid:-}
                return ;;
            ar_reconcile_tabs)
                focus_scope=tabs
                focus_id=${tid:-}
                return ;;
            ar_fast_tab)
                focus_scope=tabs
                focus_id=${tab:-}
                return ;;
            ar_own_rename)
                focus_scope=tabs
                focus_id=${t:-}
                return ;;
        esac
    done
    return 1
}

# herdr-automatic-rename v0.13.0 has no index-format option. Its config loads
# after these helpers are defined, so override the formatter and its readers
# together. Recognize old bracketed prefixes to migrate existing labels without
# mistaking them for manually assigned names. Recheck on plugin upgrades.
ar_strip_prefix() {
    local label=$1 pattern='^(\[[0-9]+\]|[0-9]+:)( |$)'
    local focus_scope='' focus_id='' key i
    if ar_focus_object && [[ -n $focus_id ]]; then
        ar_focus_refresh
        key="$focus_scope"$'\037'"$focus_id"
        for (( i=0; i<${#AR_FOCUS_OBJECTS[@]}; i++ )); do
            if [[ ${AR_FOCUS_OBJECTS[i]} == "$key" &&
                  ${AR_FOCUS_DECORATED[i]} == "$label" ]]; then
                label=${AR_FOCUS_ORIGINAL[i]}
                break
            fi
        done
    fi
    if [[ $label =~ $pattern ]]; then
        label=${label:${#BASH_REMATCH[0]}}
    fi
    printf '%s' "$label"
}

ar_index_prefix() {
    local label=$1 pattern='^(\[[0-9]+\]|[0-9]+:)( |$)'
    if [[ $label =~ $pattern ]]; then
        printf '%s ' "${BASH_REMATCH[1]}"
    fi
}

ar_desired() {
    local scope=$1 position=$2 base=$3 desired
    local focus_scope='' focus_id='' key i
    if [[ $CLEAR == 1 ]] || ! ar_index_on "$scope"; then
        desired=$base
    elif (( position >= 1 && position <= 9 )); then
        printf -v desired '%d:%s' "$position" "${base:+ $base}"
    else
        desired=$base
    fi
    # Retain only the exact decoration already present in the fetched `label`.
    # The daemon alone adds/removes markers; target changes must not make a
    # stale snapshot rewrite a later manual rename. Changed auto names and the
    # shell fast path write bare names for the daemon to decorate afterward.
    if [[ $CLEAR != 1 ]] && ar_focus_object &&
       [[ $focus_scope == "$scope" && -n $focus_id ]]; then
        ar_focus_refresh
        key="$scope"$'\037'"$focus_id"
        for (( i=0; i<${#AR_FOCUS_OBJECTS[@]}; i++ )); do
            if [[ ${AR_FOCUS_OBJECTS[i]} == "$key" &&
                  ${AR_FOCUS_DECORATED[i]} == "${label:-}" &&
                  ${AR_FOCUS_ORIGINAL[i]} == "$desired" ]]; then
                desired=${AR_FOCUS_DECORATED[i]}
                break
            fi
        done
    fi
    printf '%s' "$desired"
}
