#!/usr/bin/env python3
"""Session-local MRU navigation using Herdr's ordered focus subscriptions."""

import fcntl
import hashlib
import json
import os
from pathlib import Path
import select
import socket
import subprocess
import sys
import time
import tempfile


PLUGIN_ID = "focus-history"
MARKER = " *"
# Braille blank occupies one terminal cell without being trimmable whitespace.
# Both suffixes reserve two cells; the tab width does not change on focus.
TAB_PADDING = " \u2800"


def send(connection, message):
    connection.sendall((json.dumps(message) + "\n").encode())


def receive(connection):
    with connection.makefile("rb") as stream:
        line = stream.readline()
    if not line:
        raise ConnectionError("Connection closed without a response")
    return json.loads(line)


def connect(path):
    connection = socket.socket(socket.AF_UNIX)
    connection.settimeout(5)
    try:
        connection.connect(str(path))
    except OSError:
        connection.close()
        raise
    return connection


def rpc(server, method, params=None):
    with connect(server) as connection:
        send(connection, {"id": PLUGIN_ID, "method": method, "params": params or {}})
        response = receive(connection)
    if "error" in response:
        raise RuntimeError(f"{method}: {response['error']}")
    return response["result"]


def promote(history, target):
    if target:
        if target in history:
            history.remove(target)
        history.insert(0, target)


class History:
    def __init__(self):
        self.workspaces = []
        self.tabs = {}

    def reconcile(self, snapshot):
        live_workspaces = {w["workspace_id"] for w in snapshot["workspaces"]}
        self.workspaces[:] = [w for w in self.workspaces if w in live_workspaces]
        live_tabs = {}
        for tab in snapshot["tabs"]:
            live_tabs.setdefault(tab["workspace_id"], set()).add(tab["tab_id"])
        self.tabs = {
            w: [t for t in history if t in live_tabs.get(w, set())]
            for w, history in self.tabs.items() if w in live_workspaces
        }
        for workspace in snapshot["workspaces"]:
            w = workspace["workspace_id"]
            if not self.tabs.get(w):
                active = workspace.get("active_tab_id")
                self.tabs[w] = [active] if active in live_tabs.get(w, set()) else []
        w = snapshot.get("focused_workspace_id")
        if w:
            promote(self.workspaces, w)
            promote(self.tabs.setdefault(w, []), snapshot.get("focused_tab_id"))

    def event(self, message):
        event = message.get("event")
        data = message.get("data", {})
        if event in ("workspace.focused", "workspace_focused"):
            promote(self.workspaces, data["workspace_id"])
        elif event in ("tab.focused", "tab_focused"):
            promote(self.tabs.setdefault(data["workspace_id"], []), data["tab_id"])

    def target(self, action, workspace):
        history = self.tabs.get(workspace, []) if action == "last-tab" else self.workspaces
        return history[1] if len(history) > 1 else None


class Markers:
    def __init__(self, server, endpoint):
        self.server = str(server)
        self.path = endpoint.with_suffix(".json")
        self.labels = {"tabs": {}, "workspaces": {}}
        self.published = None
        try:
            saved = json.loads(self.path.read_text())
        except (FileNotFoundError, ValueError):
            return
        if not isinstance(saved, dict) or saved.get("socket") != self.server:
            return
        labels = saved.get("labels")
        if not isinstance(labels, dict):
            return
        for kind in self.labels:
            records = labels.get(kind)
            if not isinstance(records, dict):
                continue
            for target, names in records.items():
                if not isinstance(target, str) or not isinstance(names, dict):
                    continue
                owned = {
                    decorated: base for decorated, base in names.items()
                    if isinstance(decorated, str) and isinstance(base, str)
                    and decorated in (base + " ·", base + MARKER, base + TAB_PADDING)
                }
                if owned:
                    self.labels[kind][target] = owned

    def publish(self, history, restore=False):
        previous_tabs = [] if restore else [
            visits[1] for visits in history.tabs.values() if len(visits) > 1
        ]
        status = {
            "socket": self.server,
            "previous_tabs": previous_tabs,
            "previous_workspace": None if restore else history.target("last-workspace", None),
            "labels": self.labels,
        }
        serialized = json.dumps(status, ensure_ascii=False, sort_keys=True) + "\n"
        if serialized == self.published:
            return
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=self.path.parent,
                prefix=self.path.name + ".", suffix=".tmp", delete=False,
            ) as stream:
                temporary = Path(stream.name)
                stream.write(serialized)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.path)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
        self.published = serialized

    def prepare(self, history, snapshot, restore=False):
        history.reconcile(snapshot)
        targets = {
            "tabs": set() if restore else {
                visits[1] for visits in history.tabs.values() if len(visits) > 1
            },
            "workspaces": set() if restore else {
                history.target("last-workspace", None)
            },
        }
        staged = {"tabs": {}, "workspaces": {}}
        updates = []
        for kind, singular in (("tabs", "tab"), ("workspaces", "workspace")):
            for item in snapshot[kind]:
                target = item[singular + "_id"]
                current = item["label"]
                known = self.labels[kind].get(target, {})
                # Any label not owned exactly is an authoritative new base,
                # including manually typed literal trailing marker characters.
                base = known.get(current, current)
                # Readers may still hold an older snapshot of this live object.
                owned = dict(known)
                suffix = ""
                if not restore:
                    if target in targets[kind]:
                        suffix = MARKER
                    elif kind == "tabs":
                        suffix = TAB_PADDING
                desired = base + suffix
                if suffix:
                    owned[desired] = base
                if owned:
                    staged[kind][target] = owned
                if desired != current:
                    updates.append((singular, target, desired))
        self.labels = staged
        # The automatic namer must see ownership before any rename event fires.
        self.publish(history, restore)
        return updates

    def settle(self, history, snapshot, restore=False):
        history.reconcile(snapshot)
        settled = {"tabs": {}, "workspaces": {}}
        for kind, singular in (("tabs", "tab"), ("workspaces", "workspace")):
            for item in snapshot[kind]:
                target = item[singular + "_id"]
                known = self.labels[kind].get(target, {})
                if known:
                    settled[kind][target] = known
        self.labels = settled
        self.publish(history, restore)

    def publish_agent_context(self, snapshot, restore=False):
        # Agent headers must use the base names, not decorated labels from the
        # space list or tab bar. Exact ownership preserves literal user stars.
        names = {}
        for kind, singular in (("workspaces", "workspace"), ("tabs", "tab")):
            names[kind] = {}
            for item in snapshot[kind]:
                target = item[singular + "_id"]
                names[kind][target] = self.labels[kind].get(target, {}).get(
                    item["label"], item["label"]
                )
        for pane in snapshot["panes"]:
            tokens = {
                "fh_workspace": None if restore else names["workspaces"][pane["workspace_id"]],
                "fh_tab": None if restore else names["tabs"][pane["tab_id"]],
            }
            current = pane.get("tokens", {})
            if all(current.get(key) == value for key, value in tokens.items()):
                continue
            try:
                rpc(self.server, "pane.report_metadata", {
                    "pane_id": pane["pane_id"], "source": PLUGIN_ID, "tokens": tokens,
                })
            except RuntimeError:
                latest = rpc(self.server, "session.snapshot")["snapshot"]
                if any(item["pane_id"] == pane["pane_id"] for item in latest["panes"]):
                    raise

    def refresh(self, history, snapshot=None, restore=False):
        if snapshot is None:
            snapshot = rpc(self.server, "session.snapshot")["snapshot"]
        updates = self.prepare(history, snapshot, restore)
        sources = {
            (kind, item[kind + "_id"]): item["label"]
            for kind in ("tab", "workspace") for item in snapshot[kind + "s"]
        }
        for kind, target, label in updates:
            try:
                current = rpc(self.server, kind + ".get", {kind + "_id": target})[kind]
                # Earlier operations or another plugin may have made the plan
                # stale. Never overwrite a new manual or automatic base.
                if current["label"] != sources[kind, target]:
                    continue
                rpc(self.server, kind + ".rename", {kind + "_id": target, "label": label})
            except RuntimeError:
                # A pane exit or move may remove a target after the snapshot.
                latest = rpc(self.server, "session.snapshot")["snapshot"]
                if any(item[kind + "_id"] == target for item in latest[kind + "s"]):
                    raise
        if updates:
            snapshot = rpc(self.server, "session.snapshot")["snapshot"]
        self.settle(history, snapshot, restore)
        self.publish_agent_context(snapshot, restore)
        return snapshot


class Events:
    def __init__(self, server):
        self.connection = connect(server)
        send(self.connection, {
            "id": PLUGIN_ID, "method": "events.subscribe",
            "params": {"subscriptions": [
                {"type": event} for event in (
                    "workspace.created", "workspace.updated", "workspace.closed",
                    "workspace.renamed", "workspace.focused",
                    "tab.created", "tab.closed", "tab.focused", "tab.renamed", "tab.moved",
                    "pane.created", "pane.closed", "pane.moved", "pane.exited",
                )
            ]},
        })
        # Keep the same reader for the acknowledgement and all subsequent events.
        self.stream = self.connection.makefile("rb", buffering=0)
        response = json.loads(self.stream.readline())
        if response.get("result", {}).get("type") != "subscription_started":
            raise RuntimeError(f"Cannot subscribe: {response}")
        self.connection.settimeout(None)
        self.pending = b""

    def drain(self, history):
        dirty = False
        while select.select([self.connection], [], [], 0)[0]:
            block = self.connection.recv(65536)
            if not block:
                raise ConnectionError("Herdr subscription closed")
            self.pending += block
            while b"\n" in self.pending:
                line, self.pending = self.pending.split(b"\n", 1)
                message = json.loads(line)
                if "error" in message:
                    raise RuntimeError(f"Herdr subscription: {message['error']}")
                history.event(message)
                dirty = True
        return dirty

    def close(self):
        self.stream.close()
        self.connection.close()


def serve(server, endpoint):
    # The OS releases this lock on exit, including a crash. Socket paths are
    # keyed by the Herdr socket, so named sessions never share their histories.
    with endpoint.with_suffix(".lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        events = Events(server)
        markers = Markers(server, endpoint)
        history = History()
        endpoint.unlink(missing_ok=True)
        try:
            # Events have no snapshot sequence boundary. Seed only authoritative
            # current focus; ownership is recovered, but history is session-local.
            events.drain(history)
            history = History()
            markers.refresh(history)
            with socket.socket(socket.AF_UNIX) as listener:
                listener.bind(str(endpoint))
                listener.listen()
                next_enabled_check = time.monotonic() + 30
                while True:
                    readable, _, _ = select.select([events.connection, listener], [], [], 1)
                    # Consume queued focus events before choosing a navigation target.
                    if events.drain(history):
                        markers.refresh(history)
                    if listener in readable:
                        connection, _ = listener.accept()
                        with connection:
                            connection.settimeout(5)
                            try:
                                request = receive(connection)
                                action = request["action"]
                                if action not in ("start", "last-tab", "last-workspace"):
                                    raise ValueError("Unknown navigation action")
                                if action != "start":
                                    snapshot = rpc(server, "session.snapshot")["snapshot"]
                                    snapshot = markers.refresh(history, snapshot)
                                    target = history.target(action, snapshot.get("focused_workspace_id"))
                                    if target:
                                        if action == "last-tab":
                                            rpc(server, "tab.focus", {"tab_id": target})
                                        else:
                                            rpc(server, "workspace.focus", {"workspace_id": target})
                                        events.drain(history)
                                        markers.refresh(
                                            history, rpc(server, "session.snapshot")["snapshot"]
                                        )
                                send(connection, {"ok": True})
                            except (OSError, ValueError, KeyError, RuntimeError) as error:
                                send(connection, {"error": str(error)})
                    if time.monotonic() >= next_enabled_check:
                        plugins = rpc(server, "plugin.list")["plugins"]
                        if not any(p["plugin_id"] == PLUGIN_ID and p["enabled"] for p in plugins):
                            markers.refresh(history, restore=True)
                            return
                        next_enabled_check = time.monotonic() + 30
        finally:
            events.close()
            endpoint.unlink(missing_ok=True)


def invoke(server, endpoint, action):
    try:
        connection = connect(endpoint)
    except (FileNotFoundError, ConnectionRefusedError):
        with endpoint.with_suffix(".log").open("a") as log:
            subprocess.Popen(
                [sys.executable, str(Path(__file__).resolve()), "serve"],
                stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                start_new_session=True,
            )
        deadline = time.monotonic() + 5
        while True:
            try:
                connection = connect(endpoint)
                break
            except (FileNotFoundError, ConnectionRefusedError):
                if time.monotonic() >= deadline:
                    raise RuntimeError(f"Focus listener did not start; see {endpoint.with_suffix('.log')}")
                time.sleep(0.02)
    with connection:
        send(connection, {"action": action})
        response = receive(connection)
    if "error" in response:
        raise RuntimeError(response["error"])


def main():
    server = os.environ["HERDR_SOCKET_PATH"]
    state = Path(os.environ.get("HERDR_PLUGIN_STATE_DIR", str(
        Path(os.environ.get("XDG_STATE_HOME", str(Path.home() / ".local/state")))
        / "herdr/plugins" / PLUGIN_ID
    )))
    os.umask(0o077)
    state.mkdir(parents=True, exist_ok=True)
    endpoint = state / (hashlib.sha256(server.encode()).hexdigest()[:16] + ".sock")
    action = sys.argv[1]
    if action == "serve":
        serve(server, endpoint)
    else:
        invoke(server, endpoint, action)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, RuntimeError) as error:
        print(f"{PLUGIN_ID}: {error}", file=sys.stderr)
        sys.exit(1)
