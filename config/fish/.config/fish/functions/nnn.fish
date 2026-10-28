function nnn --description "nnn with its built-in preview enabled at startup"
    # Keep the startup helper inside Fish configuration. All user input is unchanged.
    command python3 -c '
import errno
import fcntl
import os
import pty
import select
import shutil
import signal
import sys
import termios
import time
import tty

binary = shutil.which("nnn")
if not binary:
    sys.exit("nnn is not installed")
argv = [binary, *sys.argv[1:]]
if not os.isatty(0) or not os.isatty(1):
    os.execv(binary, argv)

original = termios.tcgetattr(0)
size = fcntl.ioctl(0, termios.TIOCGWINSZ, bytes(8))
pid, master = pty.fork()
if pid == 0:
    fcntl.ioctl(0, termios.TIOCSWINSZ, size)
    os.execv(binary, argv)

def resize(signum, frame):
    fcntl.ioctl(master, termios.TIOCSWINSZ,
                fcntl.ioctl(0, termios.TIOCGWINSZ, bytes(8)))

def terminate(signum, frame):
    raise SystemExit(128 + signum)

def send(fd, data):
    while data:
        data = data[os.write(fd, data):]

signal.signal(signal.SIGWINCH, resize)
signal.signal(signal.SIGTERM, terminate)
signal.signal(signal.SIGHUP, terminate)
preview_pending = True
preview_at = None
try:
    tty.setraw(0)
    while True:
        # Let the first screen finish drawing before sending P and user input.
        timeout = max(0, preview_at - time.monotonic()) if preview_at else None
        ready, _, _ = select.select([master] if preview_pending else [0, master], [], [], timeout)
        if not ready and preview_at:
            send(master, b"P")
            preview_pending = False
            preview_at = None
            continue
        if master in ready:
            try:
                data = os.read(master, 65536)
            except OSError as exc:
                if exc.errno != errno.EIO:
                    raise
                break
            if not data:
                break
            send(1, data)
            if preview_pending:
                preview_at = time.monotonic() + 0.05
        if 0 in ready:
            data = os.read(0, 4096)
            if not data:
                break
            send(master, data)
finally:
    termios.tcsetattr(0, termios.TCSADRAIN, original)
    os.close(master)
    # Close the inner terminal if the shell or outer terminal disappears.
    try:
        os.killpg(pid, signal.SIGHUP)
    except ProcessLookupError:
        pass
    _, status = os.waitpid(pid, 0)
sys.exit(os.waitstatus_to_exitcode(status))
' $argv
end
