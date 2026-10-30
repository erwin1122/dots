"""Route repository operations to native Git, translating only known path fields."""
from __future__ import annotations

import contextlib
from dataclasses import dataclass
import os
import re
import shutil
import signal
import subprocess
import sys
import threading

LINUX_GIT = "/usr/bin/git"
WINDOWS_GIT = "/mnt/c/Program Files/Git/cmd/git.exe"
_DRIVE = re.compile(r"^([A-Za-z]):[/\\]")
_MOUNT = re.compile(r"^/mnt/([A-Za-z])(?:/|$)")
_PATH_CONFIG = {
    "safe.directory", "core.worktree", "core.hookspath", "core.excludesfile",
    "core.attributesfile", "commit.template", "init.templatedir",
    "include.path", "http.sslcainfo", "http.sslcert", "http.sslkey",
}
_PATH_ENV = {
    "GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR",
    "GIT_OBJECT_DIRECTORY", "GIT_CONFIG", "GIT_CONFIG_GLOBAL", "GIT_CONFIG_SYSTEM",
    "GIT_SHALLOW_FILE", "GIT_GRAFT_FILE", "GIT_TEMPLATE_DIR",
}
_LIST_ENV = {"GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_CEILING_DIRECTORIES"}


def _wslpath(flag: str, value: str) -> str:
    result = subprocess.run(["/usr/bin/wslpath", flag, value], stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, check=True)
    return os.fsdecode(result.stdout.rstrip(b"\r\n"))


def to_windows_path(value: str) -> str:
    """Translate absolute Linux paths; relative paths and opaque tokens stay intact."""
    # Git for Windows recognizes this null-device name itself. It is not a
    # Linux file to access over UNC (notably in diffs of untracked files).
    if value == "/dev/null":
        return value
    match = _MOUNT.match(value)
    if match:
        return match[1].upper() + ":/" + value[match.end():]
    if value.startswith("/") and not value.startswith("//"):
        return _wslpath("-w", value)
    return value


def to_linux_path(value: str) -> str:
    """Only use on known Windows path fields, never arbitrary Git output."""
    match = _DRIVE.match(value)
    if match:
        return "/mnt/" + match[1].lower() + "/" + value[3:].replace("\\", "/")
    match = re.match(r"^/([A-Za-z])(?:/|$)", value)
    if match:
        return "/mnt/" + match[1].lower() + "/" + value[match.end():]
    normalized = value.replace("\\", "/")
    match = re.match(r"^//(?:wsl\.localhost|wsl\$)/([^/]+)(/.*)?$", normalized, re.I)
    if match and match[1].casefold() == os.environ.get("WSL_DISTRO_NAME", "").casefold():
        return match[2] or "/"
    if normalized.startswith("//"):
        return _wslpath("-u", value)
    return value


def _absolute(value: str, cwd: str) -> str:
    if _DRIVE.match(value) or value.startswith("\\\\"):
        value = to_linux_path(value)
    return os.path.realpath(os.path.join(cwd, value))


def _config_path(key: str) -> bool:
    key = key.lower()
    return key in _PATH_CONFIG or (key.startswith("includeif.") and key.endswith(".path"))


def _config_value(value: str) -> str:
    key, separator, setting = value.partition("=")
    if separator and _config_path(key):
        setting = to_windows_path(setting)
    return key + separator + setting


@dataclass
class Invocation:
    cwd: str
    prefix: list[str]
    command: str
    arguments: list[str]
    git_dir: str | None
    work_tree: str | None


def parse_invocation(arguments: list[str], cwd: str, env: dict[str, str]) -> Invocation:
    """Consume global -C in order while retaining config for the editor callback."""
    prefix = []
    git_dir = env.get("GIT_DIR")
    work_tree = env.get("GIT_WORK_TREE")
    cwd = os.path.realpath(cwd)
    index = 0
    taking_value = {"-c", "--config-env", "--git-dir", "--work-tree", "--namespace", "--super-prefix"}
    while index < len(arguments):
        argument = arguments[index]
        if not argument.startswith("-") or argument == "--":
            break
        if argument == "-C" or argument.startswith("-C"):
            if argument == "-C":
                index += 1
                if index == len(arguments):
                    raise ValueError("option -C requires a directory")
                value = arguments[index]
            else:
                value = argument[2:]
            if value:
                cwd = _absolute(value, cwd)
                if not os.path.isdir(cwd):
                    raise ValueError("cannot change to requested -C directory")
            index += 1
            continue
        name, equal, value = argument.partition("=")
        if name in taking_value and not equal:
            index += 1
            if index == len(arguments):
                raise ValueError(f"option {name} requires a value")
            value = arguments[index]
            prefix.extend([name, value])
        else:
            prefix.append(argument)
        if name == "--git-dir":
            git_dir = value
        elif name == "--work-tree":
            work_tree = value
        index += 1
    if index < len(arguments) and arguments[index] == "--":
        index += 1
    command = arguments[index] if index < len(arguments) else ""
    return Invocation(cwd, prefix, command, arguments[index + 1:], git_dir, work_tree)


# Known path options are scoped to their subcommand: -F is not always a filename.
_COMMON_PATH_OPTIONS = {"--pathspec-from-file", "--output"}
_PATH_OPTIONS = {
    "commit": {"-F", "--file", "-t", "--template"},
    "tag": {"-F", "--file"}, "notes": {"-F", "--file"},
    "config": {"-f", "--file"},
    "clone": {"--reference", "--reference-if-able", "--separate-git-dir", "--template"},
    "init": {"--separate-git-dir", "--template"},
    "apply": {"--directory"}, "checkout-index": {"--prefix"},
    "format-patch": {"-o", "--output-directory"},
    "rev-parse": {"--resolve-git-dir"},
}
_VALUE_OPTIONS = {
    "worktree": {"-b", "-B", "--reason", "--expire"},
    "clone": {"-b", "--branch", "-o", "--origin", "--depth", "--shallow-since",
              "--shallow-exclude", "--filter", "--revision", "-j", "--jobs",
              "-u", "--upload-pack", "--server-option", "--bundle-uri"},
    "init": {"-b", "--initial-branch", "--object-format", "--ref-format"},
    "apply": {"-p", "-C", "--include", "--exclude", "--whitespace"},
    "ls-files": {"-x", "--exclude", "--exclude-per-directory", "--format"},
    "add": {"--chmod"},
    "diff": {"--diff-filter", "--find-object", "--anchored", "--word-diff-regex",
             "--src-prefix", "--dst-prefix", "--line-prefix", "--stat-width",
             "--stat-name-width", "--stat-count", "-S", "-G", "-O"},
}
_PATH_OPERANDS = {"add", "rm", "mv", "apply", "checkout-index", "ls-files", "clean"}
_PATHSPEC_COMMANDS = _PATH_OPERANDS | {
    "diff", "diff-files", "diff-index", "diff-tree", "log", "show", "grep", "reset",
    "restore", "checkout", "stash", "commit", "status", "ls-tree", "blame", "check-ignore",
    "check-attr", "rev-list", "archive",
}


def _local_source(value: str) -> bool:
    return value.startswith(("/", "./", "../")) or bool(_DRIVE.match(value))


def _operand_is_path(command: str, arguments: list[str], ordinal: int, value: str) -> bool:
    if command == "clone":
        return ordinal > 0 or _local_source(value)
    if command == "init" or command in _PATH_OPERANDS:
        return True
    if command == "diff" and "--no-index" in arguments:
        return True
    if command == "worktree" and arguments:
        operation = arguments[0]
        counts = {"add": 1, "move": 2, "remove": 1, "lock": 1, "unlock": 1, "repair": sys.maxsize}
        return 0 < ordinal <= counts.get(operation, 0)
    return False


def convert_arguments(command: str, arguments: list[str]) -> list[str]:
    result = []
    index = 0
    ordinal = 0
    separated = False
    path_options = _COMMON_PATH_OPTIONS | _PATH_OPTIONS.get(command, set())
    value_options = _VALUE_OPTIONS.get(command, set())
    while index < len(arguments):
        argument = arguments[index]
        if argument == "--" and not separated:
            separated = True
            result.append(argument)
            index += 1
            continue
        if not separated and argument.startswith("-") and argument != "-":
            name, equal, value = argument.partition("=")
            if name in path_options or name in value_options or (command == "clone" and name in {"-c", "--config"}):
                convert = to_windows_path if name in path_options else (
                    _config_value if name in {"-c", "--config"} else lambda item: item)
                if equal:
                    result.append(name + "=" + convert(value))
                else:
                    result.append(argument)
                    if index + 1 < len(arguments):
                        index += 1
                        result.append(convert(arguments[index]))
            elif command == "clone" and argument.startswith("-c"):
                result.append("-c" + _config_value(argument[2:]))
            elif len(argument) > 2 and argument[:2] in path_options:
                result.append(argument[:2] + to_windows_path(argument[2:]))
            elif len(argument) > 2 and argument[:2] in value_options:
                result.append(argument)
            else:
                result.append(argument)
        else:
            is_path = (separated and command in _PATHSPEC_COMMANDS) or _operand_is_path(command, arguments, ordinal, argument)
            result.append(to_windows_path(argument) if is_path else argument)
            ordinal += 1
        index += 1
    return result


def repository_location(invocation: Invocation) -> str:
    # Explicit repository metadata wins over an unrelated shell working directory.
    selected = invocation.git_dir or invocation.work_tree
    if selected:
        return _absolute(selected, invocation.cwd)
    if invocation.command in {"clone", "init"}:
        # Reuse the argument walker to identify destination operands without mistaking options.
        arguments = invocation.arguments
        operands = []
        index = 0
        separated = False
        value_options = _PATH_OPTIONS.get(invocation.command, set()) | _VALUE_OPTIONS.get(invocation.command, set()) | {"-c", "--config"}
        while index < len(arguments):
            value = arguments[index]
            if value == "--" and not separated:
                separated = True
            elif not separated and value.startswith("-"):
                if value in value_options:
                    index += 1
            else:
                operands.append(value)
            index += 1
        if operands and (invocation.command == "init" or len(operands) > 1):
            return _absolute(operands[-1], invocation.cwd)
    return invocation.cwd


def windows_prefix(prefix: list[str], env: dict[str, str]) -> list[str]:
    result = []
    index = 0
    while index < len(prefix):
        argument = prefix[index]
        name, equal, value = argument.partition("=")
        if name in {"-c", "--git-dir", "--work-tree", "--super-prefix", "--config-env"}:
            if not equal:
                index += 1
                value = prefix[index]
            if name == "-c":
                value = _config_value(value)
            elif name == "--config-env":
                key, separator, variable = value.partition("=")
                if separator and variable in env:
                    if _config_path(key):
                        env[variable] = to_windows_path(env[variable])
                    _export(env, variable)
            else:
                value = to_windows_path(value)
            result.extend([name, value] if not equal else [name + "=" + value])
        elif argument.startswith("-c") and argument != "-c":
            result.append("-c" + _config_value(argument[2:]))
        else:
            result.append(argument)
        index += 1
    return result


def _export(env: dict[str, str], name: str) -> None:
    # Values are already translated; /p would translate them a second time.
    entries = [entry for entry in env.get("WSLENV", "").split(":")
               if entry and entry.split("/", 1)[0] != name]
    entries.append(name)
    env["WSLENV"] = ":".join(entries)


def _unquote(value: bytes) -> bytes:
    if not (value.startswith(b'"') and value.endswith(b'"')):
        return value
    escapes = {ord("a"): 7, ord("b"): 8, ord("t"): 9, ord("n"): 10,
               ord("v"): 11, ord("f"): 12, ord("r"): 13, ord('"'): 34, ord("\\"): 92}
    return re.sub(rb'\\([0-7]{1,3}|.)', lambda match: bytes([
        int(match[1], 8) if match[1][0] in b"01234567" else escapes.get(match[1][0], match[1][0])
    ]), value[1:-1])


def _quote(value: bytes) -> bytes:
    result = bytearray(b'"')
    for byte in value:
        if byte in (34, 92):
            result.extend(b"\\" + bytes([byte]))
        elif byte < 32 or byte >= 127:
            result.extend(f"\\{byte:03o}".encode("ascii"))
        else:
            result.append(byte)
    return bytes(result) + b'"'


def _path_list(value: str) -> str:
    # Git permits C-quoted alternate paths containing the POSIX list separator.
    parts = []
    start = 0
    quoted = False
    escaped = False
    for index, character in enumerate(value):
        if escaped:
            escaped = False
        elif quoted and character == "\\":
            escaped = True
        elif character == '"':
            quoted = not quoted
        elif character == ":" and not quoted:
            if index == start + 1 and value[start].isalpha() and value[index + 1:index + 2] in {"/", "\\"}:
                continue
            parts.append(value[start:index])
            start = index + 1
    parts.append(value[start:])
    converted = []
    for part in parts:
        path = to_windows_path(os.fsdecode(_unquote(os.fsencode(part))))
        converted.append(os.fsdecode(_quote(os.fsencode(path))) if ";" in path or part.startswith('"') else path)
    return ";".join(converted)


def windows_environment(source: dict[str, str]) -> dict[str, str]:
    env = source.copy()
    for name in list(env):
        if name in _PATH_ENV:
            env[name] = to_windows_path(env[name])
        elif name in _LIST_ENV:
            env[name] = _path_list(env[name])
        elif name.startswith("GIT_CONFIG_VALUE_"):
            key = env.get("GIT_CONFIG_KEY_" + name[len("GIT_CONFIG_VALUE_"):], "")
            if _config_path(key):
                env[name] = to_windows_path(env[name])
        if name.startswith("GIT_"):
            _export(env, name)
    # Windows Git's shell must not reinterpret opaque Git arguments or callbacks.
    env["MSYS_NO_PATHCONV"] = "1"
    env["MSYS2_ARG_CONV_EXCL"] = "*"
    _export(env, "MSYS_NO_PATHCONV")
    _export(env, "MSYS2_ARG_CONV_EXCL")
    return env


_REV_PATH_FLAGS = {"--show-toplevel", "--git-dir", "--absolute-git-dir", "--git-common-dir",
                   "--show-superproject-working-tree", "--show-prefix", "--show-cdup"}
_REV_OTHER_FLAGS = {"--is-inside-work-tree", "--is-inside-git-dir", "--is-bare-repository",
                    "--is-shallow-repository", "--show-object-format", "--show-ref-format"}


def output_mode(command: str, arguments: list[str]) -> str | None:
    if command == "worktree" and arguments and arguments[0] == "list":
        return "worktree-z" if "--porcelain" in arguments and "-z" in arguments else (
            "worktree-porcelain" if "--porcelain" in arguments else "worktree")
    if command != "rev-parse":
        return None
    index = 0
    has_path = False
    while index < len(arguments):
        argument = arguments[index]
        if argument in _REV_PATH_FLAGS:
            has_path = True
        elif argument in {"--git-path", "--resolve-git-dir"}:
            has_path = True
            index += 1
            if index == len(arguments):
                return None
        elif argument not in _REV_OTHER_FLAGS and not argument.startswith("--path-format="):
            return None
        index += 1
    return "rev-parse" if has_path else None


def _path_record(value: bytes, quoted: bool = False) -> bytes:
    was_quoted = quoted and value.startswith(b'"') and value.endswith(b'"')
    decoded = _unquote(value) if was_quoted else value
    converted = os.fsencode(to_linux_path(os.fsdecode(decoded)))
    return _quote(converted) if was_quoted else converted


def normalize_output(data: bytes, mode: str) -> bytes:
    separator = b"\0" if mode == "worktree-z" else b"\n"
    records = data.split(separator)
    for index, record in enumerate(records):
        if separator == b"\n" and record.endswith(b"\r"):
            record = record[:-1]
        if mode == "rev-parse":
            record = _path_record(record)
        elif mode in {"worktree-z", "worktree-porcelain"}:
            if record.startswith(b"worktree "):
                record = b"worktree " + _path_record(record[9:], mode != "worktree-z")
        else:
            match = re.match(rb"^(.*?)( +)([0-9a-f]{4,64} +(?:\[.*\]|\(detached HEAD\))|\(bare\))(.*)$", record)
            if match:
                record = _path_record(match[1], True) + b"".join(match.groups()[1:])
        records[index] = record
    return separator.join(records)


_NO_EDITOR_COMMANDS = {
    "", "status", "diff", "diff-files", "diff-index", "diff-tree", "log", "show", "rev-parse",
    "rev-list", "ls-files", "ls-tree", "cat-file", "hash-object", "merge-base", "symbolic-ref",
    "for-each-ref", "show-ref", "describe", "name-rev", "config", "worktree", "clone", "init",
    "fetch", "push", "pull", "remote", "checkout", "switch", "reset", "restore", "rm", "mv",
    "clean", "apply", "checkout-index", "update-index", "update-ref", "write-tree", "read-tree",
    "check-ignore", "check-attr", "check-ref-format", "check-mailmap", "grep", "blame", "shortlog",
    "archive", "format-patch", "send-pack", "receive-pack", "upload-pack", "pack-objects",
    "index-pack", "verify-pack", "fsck", "gc", "maintenance", "count-objects", "reflog", "var",
    "version", "help", "credential", "credential-cache", "credential-store", "verify-commit",
    "verify-tag", "submodule", "sparse-checkout", "bisect",
}


def needs_editor(command: str, arguments: list[str]) -> bool:
    if command == "config":
        return "--edit" in arguments or "-e" in arguments or bool(arguments and arguments[0] == "edit")
    if command == "worktree":
        return bool(arguments and arguments[0] == "add")
    if command == "pull":
        return True
    if command == "notes":
        return not arguments or arguments[0] not in {"list", "show", "get-ref", "prune", "remove", "copy"}
    return command not in _NO_EDITOR_COMMANDS


def run_child(argv: list[str], cwd: str, env: dict[str, str], mode: str | None) -> int:
    """Keep the existing terminal and byte streams; hold helper resources until exit."""
    headless = env.get("DOTS_GIT_HEADLESS_EDITOR") == "1"
    child = subprocess.Popen(argv, cwd=cwd, env=env,
                             stdout=subprocess.PIPE if mode or headless else None,
                             stderr=subprocess.PIPE if headless else None)
    output_threads = []
    output_errors = []

    def relay(source, destination):
        try:
            while chunk := source.read1(65536):
                destination.write(chunk)
                destination.flush()
        except OSError as error:
            output_errors.append(error)
            if child.poll() is None:
                child.terminate()
        finally:
            source.close()

    previous = {}

    def forward(signum: int, _frame: object) -> None:
        if child.poll() is None:
            try:
                child.send_signal(signum)
            except ProcessLookupError:
                pass

    try:
        for signum in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            previous[signum] = signal.signal(signum, forward)
        if mode:
            stdout, stderr = child.communicate()
            if stderr:
                sys.stderr.buffer.write(stderr)
                sys.stderr.buffer.flush()
            # Failed commands may emit diagnostics on stdout, not path records.
            sys.stdout.buffer.write(normalize_output(stdout, mode) if child.returncode == 0 else stdout)
            sys.stdout.buffer.flush()
        else:
            if headless:
                # Keep stdin intact. Redirect only Windows output to avoid its
                # console handshake with Neogit's non-emulating job PTY.
                for source, destination in ((child.stdout, sys.stdout.buffer),
                                            (child.stderr, sys.stderr.buffer)):
                    thread = threading.Thread(target=relay, args=(source, destination))
                    thread.start()
                    output_threads.append(thread)
            child.wait()
            for thread in output_threads:
                thread.join()
            if output_errors:
                raise output_errors[0]
        return child.returncode
    finally:
        for signum, handler in previous.items():
            signal.signal(signum, handler)
        if child.poll() is None:
            child.terminate()
            child.wait()


def main() -> None:
    try:
        original = sys.argv[1:]
        # Outside WSL, even /mnt/c is an ordinary Linux mount, not a Windows drive.
        if "microsoft" not in os.uname().release.lower():
            os.execv(LINUX_GIT, [LINUX_GIT, *original])
        env = os.environ.copy()
        invocation = parse_invocation(original, os.getcwd(), env)
        if not _MOUNT.match(repository_location(invocation)):
            os.execv(LINUX_GIT, [LINUX_GIT, *original])
        executable = WINDOWS_GIT if os.path.isfile(WINDOWS_GIT) else shutil.which("git.exe")
        if not executable:
            raise FileNotFoundError("Windows Git is unavailable; refusing a Linux fallback")
        mode = output_mode(invocation.command, invocation.arguments)
        helper = needs_editor(invocation.command, invocation.arguments)
        if helper:
            from .editor import editor_environment
            context = editor_environment(env, invocation.command, invocation.cwd, invocation.prefix)
        else:
            context = contextlib.nullcontext(env)
        with context as editor_env:
            child_env = windows_environment(editor_env)
            prefix = windows_prefix(invocation.prefix, child_env)
            argv = [executable, "-C", to_windows_path(invocation.cwd)]
            if invocation.command == "worktree" and invocation.arguments and invocation.arguments[0] in {
                "add", "move", "repair"
            }:
                # Relative .git links remain readable from Windows and WSL.
                # Explicit caller -c settings below still take precedence.
                argv.extend(["-c", "worktree.useRelativePaths=true"])
            argv.extend(prefix)
            if invocation.command:
                argv.extend([invocation.command, *convert_arguments(invocation.command, invocation.arguments)])
            if not helper and mode is None:
                os.execve(executable, argv, child_env)
            status = run_child(argv, invocation.cwd, child_env, mode)
        if status < 0:
            signal.signal(-status, signal.SIG_DFL)
            os.kill(os.getpid(), -status)
        raise SystemExit(status)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        # Do not include argument or environment values, which may contain secrets.
        print(f"git bridge: {type(error).__name__}; native Git could not be dispatched", file=sys.stderr)
        raise SystemExit(128) from None
