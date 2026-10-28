"""Let Windows Git call the original Linux editor, including Neogit's RPC client."""

from contextlib import contextmanager
import json
import os
from pathlib import Path
import pwd
import shlex
import shutil
import subprocess
import sys
import tempfile

# The callback also runs directly, without the launcher's bytecode guard.
sys.dont_write_bytecode = True


# Carry Linux editor context, not the entire shell environment, into the callback.
EDITOR_ENV = {
    "PATH", "HOME", "USER", "LOGNAME", "SHELL", "TERM", "COLORTERM", "LANG", "LC_ALL",
    "LC_CTYPE", "VISUAL", "EDITOR", "NVIM", "NVIM_LISTEN_ADDRESS", "XDG_CONFIG_HOME",
    "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME", "XDG_RUNTIME_DIR", "DISPLAY",
    "WAYLAND_DISPLAY", "DBUS_SESSION_BUS_ADDRESS", "SSH_AUTH_SOCK",
}


def _export(env, names):
    """Export these values verbatim to Windows; they are commands, not path lists."""
    entries = [part for part in env.get("WSLENV", "").split(":")
               if part and part.split("/", 1)[0] not in names]
    env["WSLENV"] = ":".join(entries + [name + "/w" for name in names])


@contextmanager
def editor_environment(env, command, cwd, git_prefix):
    """Keep a private callback payload alive until the Windows Git operation exits.

    Resolve the editor only if Git actually requests it. In particular, a commit
    with -m must not fail just because no interactive editor is configured.
    """
    from git_bridge.router import to_windows_path

    distro = env.get("WSL_DISTRO_NAME")
    if not distro:
        # Service/agent environments may omit WSL_*; wslpath still knows which
        # distribution owns this Linux filesystem. Never assume the default one.
        root = to_windows_path("/").replace("\\", "/").split("/")
        if len(root) > 3 and root[2].lower() in ("wsl.localhost", "wsl$"):
            distro = root[3]
    wsl = shutil.which("wsl.exe", path=env.get("PATH"))
    if not distro or not wsl:
        raise OSError("Windows Git editor bridge requires a WSL distribution and wsl.exe")

    script = str(Path(__file__).resolve())
    user = pwd.getpwuid(os.getuid()).pw_name
    editor_env = {name: value for name, value in env.items()
                  if name in EDITOR_ENV or name.startswith(("GIT_", "NEOGIT_"))}
    # tempfile creates the directory as 0700; the payload can contain editor
    # commands/config overrides and must never be readable by other users.
    with tempfile.TemporaryDirectory(prefix="dots-git-editor-") as directory:
        payload = Path(directory) / "context.json"
        fd = os.open(payload, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump({"env": editor_env, "cwd": cwd, "git_prefix": git_prefix}, stream)
        child_env = env.copy()
        # Neogit's job PTY is a byte transport, not a terminal emulator. Windows
        # console startup otherwise waits forever for its cursor-position reply.
        if env.get("NVIM") and "--headless" in env.get("GIT_EDITOR", ""):
            child_env["DOTS_GIT_HEADLESS_EDITOR"] = "1"
        for name in ("GIT_EDITOR", "GIT_SEQUENCE_EDITOR"):
            argv = [to_windows_path(wsl), "--distribution", distro, "--user", user,
                    "--cd", cwd, "--exec", "/usr/bin/python3", script,
                    "--callback", str(payload), name]
            # Git for Windows invokes its MSYS shell for editor commands. Prevent
            # that shell from rewriting the Linux paths destined for wsl.exe.
            child_env[name] = "MSYS_NO_PATHCONV=1 MSYS2_ARG_CONV_EXCL='*' " + shlex.join(argv)
        _export(child_env, {"GIT_EDITOR", "GIT_SEQUENCE_EDITOR"})
        yield child_env


def callback(payload_path, editor_variable, filenames):
    """Run the user's Linux shell editor with Git's filename as a separate argument."""
    if editor_variable not in ("GIT_EDITOR", "GIT_SEQUENCE_EDITOR"):
        raise ValueError("invalid editor callback")
    payload = Path(payload_path)
    info = payload.stat()
    if info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise RuntimeError("refusing editor context with unsafe permissions")
    context = json.loads(payload.read_text(encoding="utf-8"))
    env = os.environ.copy()
    # Windows Git supplies its own GIT_* state (and the callback editor command).
    # Restore the original Linux state instead of recursively calling this bridge.
    for name in list(env):
        if name in EDITOR_ENV or name.startswith(("GIT_", "NEOGIT_")):
            env.pop(name, None)
    env.update(context["env"])
    os.chdir(context["cwd"])
    result = subprocess.run(
        ["/usr/bin/git", *context["git_prefix"], "var", editor_variable],
        env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    if result.returncode:
        sys.stderr.buffer.write(result.stderr)
        return result.returncode
    editor = result.stdout.decode("utf-8", errors="surrogateescape").rstrip("\r\n")
    # This file is invoked directly, rather than as an installed Python package.
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from git_bridge.router import to_linux_path

    paths = [to_linux_path(name) for name in filenames]
    # Git defines editor values as shell commands. Only that trusted setting is
    # interpreted; filenames stay in "$@" and can never become shell syntax.
    os.execve("/bin/sh", ["sh", "-c", editor + ' "$@"', "git-editor", *paths], env)


if __name__ == "__main__":
    try:
        if len(sys.argv) < 5 or sys.argv[1] != "--callback":
            raise ValueError("editor callback requires a context and a filename")
        raise SystemExit(callback(sys.argv[2], sys.argv[3], sys.argv[4:]))
    except (OSError, ValueError, RuntimeError, KeyError):
        # Do not print payloads or editor commands: Git config can contain secrets.
        print("git bridge: Linux editor callback failed", file=sys.stderr)
        raise SystemExit(1)
