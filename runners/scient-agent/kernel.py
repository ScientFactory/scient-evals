"""Python worker behind the evaluation's Compute stand-in: a kept session or one clean file run.

    kernel.py session PROJECT LIBRARIES SCRATCH SECONDS    one JSON request per stdin line, one JSON result per stdout line
                                                           a request is {"code": ..., "watch": [names]} and, to
                                                           run a saved script among the variables, "file": PATH
    kernel.py file PROJECT LIBRARIES SCRATCH SECONDS PATH  run PATH from a clean start and print one JSON result

Code may write only inside PROJECT (and SCRATCH, where temporary files go), and the usual ways to
start a program or open a network connection are refused. A run that outlasts SECONDS ends the
process, and the process ends with its last run whatever threads the code left behind. The guard is
an audit hook: it prevents accidents by the evaluated model, and is not a security boundary. Run
the worker from a folder of its own (compute.stage_worker), so the code cannot import the scorer.

Each result also says what the run did, for the scorer: project files it opened to read (`read`)
or to change (`wrote`), the ones it really gave a new content (`rewrote`), `scient_eval.*` audit
events raised by the evaluation's own package (`events`), and the length of each watched session
variable afterwards (`watched`). An audit event comes before its operation and says nothing of
whether it worked, so `rewrote` is checked against the file afterwards.
"""
import ast
import contextlib
import gc
import importlib
import io
import json
import linecache
import math
import os
import runpy
import sys
import threading
import time
import traceback

# Effects only: scientific libraries read the registry, host name and native libraries on import.
DENIED = ("subprocess.Popen", "os.system", "os.exec", "os.spawn", "os.posix_spawn", "os.startfile",
          "os.fork", "os.forkpty", "_winapi.CreateProcess", "socket.connect", "socket.bind", "socket.sendto",
          "socket.sendmsg", "socket.getaddrinfo", "socket.gethostbyname", "webbrowser.open", "urllib.Request",
          "winreg.CreateKey", "winreg.DeleteKey", "winreg.DeleteValue", "winreg.SetValue",
          "winreg.SaveKey", "winreg.LoadKey")
CHANGES = ("os.remove", "os.rename", "os.mkdir", "os.rmdir", "os.chmod", "os.chown", "os.truncate",
           "os.utime", "os.symlink", "os.link", "shutil.rmtree", "shutil.move", "shutil.copyfile",
           "shutil.copymode", "shutil.copystat", "shutil.copytree")
# A link is checked at both ends: one that leads outside would carry later writes out with it.
TARGET_SECOND = ("shutil.copyfile", "shutil.copymode", "shutil.copystat", "shutil.copytree")
# Kept inside the project like any change, but not reported as writing: they put no content in a file.
METADATA = ("os.chmod", "os.chown", "os.utime", "shutil.copymode", "shutil.copystat")
# These put a whole new content at their target, as opening a file to truncate it does.
REPLACES = ("os.rename", "shutil.move", "shutil.copyfile")
OWN = "scient_eval."
LISTED = 200  # files listed as read in one run; one more is kept, to show that the list overflowed
WRITE = os.O_WRONLY | os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_TRUNC
ACCESS = os.O_WRONLY | os.O_RDWR


def signature(full):
    """What tells one content of a file from the next, or None when there is no file."""
    try:
        found = os.stat(full)
    except OSError:
        return None
    return found.st_mtime_ns, found.st_size, found.st_ino


def under(full, folder):
    return full == folder or full.startswith(folder + os.sep)


class Guard:
    def __init__(self, project, scratch):
        self.project, self.scratch = os.path.realpath(project), os.path.realpath(scratch)
        self.near = os.path.normcase(self.project)
        self.start()

    def start(self):
        """Forget the last run's record."""
        self.blocked, self.raised, self.events = [], [], []
        self.wrote, self.read, self.fresh = set(), set(), {}

    def inside(self, target):
        """The project-relative path, None where a write needs no record, or False outside the project."""
        if not isinstance(target, (str, bytes, os.PathLike)):
            return None
        full = os.path.realpath(os.fsdecode(target))
        if full == os.path.realpath(os.devnull) or under(full, self.scratch):
            return None
        if not under(full, self.project):
            return False
        return os.path.relpath(full, self.project).replace(os.sep, "/")

    def refuse(self, event):
        self.blocked.append(event)
        error = PermissionError(f"This evaluation session cannot do that ({event}). "
                                "It may write only inside the project and cannot start programs or use the network.")
        self.raised.append(error)
        raise error

    def __call__(self, event, args):
        if event == "open":
            flags = args[2] if isinstance(args[2], int) else 0
            if flags & WRITE:
                self.change(event, args[:1], fresh=bool(flags & os.O_TRUNC))
            # A file opened for both, as with "r+", is read as well.
            if flags & ACCESS != os.O_WRONLY and isinstance(args[0], (str, bytes)) and len(self.read) <= LISTED:
                # Imports open thousands of files, so only paths spelled inside the project are resolved.
                path = os.fsdecode(args[0])
                where = under(os.path.normcase(os.path.abspath(path)), self.near) and self.inside(path)
                if where and "__pycache__" not in where.split("/"):  # an import's cache is not project content
                    self.read.add(where)
        elif event.startswith(OWN):
            if len(self.events) < LISTED:
                self.events.append([event[len(OWN):], *map(plain, args)])
        elif event == "sqlite3.connect":
            if args[0] not in ("", ":memory:"):
                self.change(event, args[:1])  # connecting creates the file
        elif event.startswith(CHANGES):
            second = event in TARGET_SECOND
            self.change(event, args[1:2] if second else args[:2], event not in METADATA)
            if event.startswith(REPLACES):
                self.change(event, args[1:2], content=False, fresh=True)
        elif event.startswith(DENIED):
            self.refuse(event)

    def change(self, event, targets, content=True, fresh=False):
        for target in targets:
            where = self.inside(target)
            if where is False:
                self.refuse(event)
            if where and content:
                self.wrote.add(where)
            if where and fresh and where not in self.fresh:
                full = os.path.realpath(os.fsdecode(target))
                self.fresh[where] = (full, signature(full))  # as it was before the first attempt

    def rewrote(self):
        """The files that an attempt to write them afresh did change."""
        return sorted(where for where, (full, was) in self.fresh.items() if signature(full) not in (None, was))

    def ended(self, exc):
        """Whether a refusal ended the run. Libraries catch many of their own refused probes."""
        while exc is not None:
            if any(exc is error for error in self.raised):
                return True
            exc = exc.__cause__ or exc.__context__
        return False


def plain(value):
    """An audit event's argument as something JSON can carry."""
    if isinstance(value, int) or isinstance(value, float) and math.isfinite(value):
        return value
    return (value if isinstance(value, str) else repr(value))[:200]


class Echo(io.StringIO):
    """Standard output, kept on its own and copied into the combined output."""

    def __init__(self, combined):
        super().__init__()
        self.combined = combined

    def write(self, text):
        self.combined.write(text)
        return super().write(text)


def limit(seconds):
    """End the process when a run outlasts the limit, in case nothing is left to stop it."""
    clock = dict(started=None)

    def watch():
        while True:
            time.sleep(0.5)
            if clock["started"] is not None and time.monotonic() - clock["started"] > seconds:
                os._exit(3)

    threading.Thread(target=watch, daemon=True).start()
    return clock


def failure(exc, project):
    """Show the exception with the frames of the code under test only, by project-relative path."""
    frames = []
    for frame in traceback.extract_tb(exc.__traceback__):
        if frame.filename.startswith("<run"):
            frames.append(frame)
        elif os.path.isabs(frame.filename) and under(os.path.realpath(frame.filename), project):
            frame.filename = os.path.relpath(os.path.realpath(frame.filename), project).replace(os.sep, "/")
            frames.append(frame)
    text = "".join(["Traceback (most recent call last):\n", *traceback.format_list(frames),
                    *traceback.format_exception_only(type(exc), exc)])
    return dict(name=type(exc).__name__, text=text[-4000:])


def flush_open_files():
    """Do for files the code left open what a normal exit would, since the worker does not exit normally."""
    for found in gc.get_objects():
        try:
            if isinstance(found, io.IOBase) and not found.closed and found.writable():
                found.flush()
        except Exception:
            pass


def size(namespace, name):
    try:
        return len(namespace[name])
    except Exception:
        return None


def capture(guard, clock, action, finish=None):
    out, error, denied = io.StringIO(), None, False
    plain = Echo(out)
    guard.start()
    importlib.invalidate_caches()
    clock["started"] = time.monotonic()
    try:
        with contextlib.redirect_stdout(plain), contextlib.redirect_stderr(out):
            action()
    except BaseException as exc:  # a script may raise SystemExit or KeyboardInterrupt
        if not (isinstance(exc, SystemExit) and exc.code in (None, 0)):
            error, denied = failure(exc, guard.project), guard.ended(exc)
    if finish:
        finish()
    clock["started"] = None
    return dict(ok=error is None, output=out.getvalue()[-8000:], stdout=plain.getvalue()[-8000:], error=error,
                denied=denied, blocked=guard.blocked, wrote=sorted(guard.wrote), rewrote=guard.rewrote(),
                read=sorted(guard.read), events=guard.events)


def cell(code, namespace, name):
    """Run a snippet as a notebook cell does: a final bare expression is shown."""
    linecache.cache[name] = (len(code), None, code.splitlines(True), name)
    tree = ast.parse(code, name)
    last = tree.body.pop() if tree.body and isinstance(tree.body[-1], ast.Expr) else None
    exec(compile(tree, name, "exec"), namespace)
    if last is not None:
        value = eval(compile(ast.Expression(last.value), name, "eval"), namespace)
        if value is not None:
            print(repr(value))


def as_file(namespace, path, action):
    """Run `action` as Desktop runs a saved script in a session: with __file__ and the script's folder."""
    missing = object()
    before, folder = namespace.get("__file__", missing), os.path.dirname(path)
    added = folder not in sys.path
    namespace["__file__"] = path
    if added:
        sys.path.insert(0, folder)
    try:
        action()
    finally:
        if added and folder in sys.path:
            sys.path.remove(folder)
        if before is missing:
            namespace.pop("__file__", None)
        else:
            namespace["__file__"] = before


def main():
    mode, seconds = sys.argv[1], sys.argv[5]
    # Resolved, so a relative path the code opens is spelled the way the guard knows the project.
    project, libraries, scratch = (os.path.realpath(os.path.abspath(folder)) for folder in sys.argv[2:5])
    reply = sys.stdout
    sys.dont_write_bytecode = True
    os.makedirs(scratch, exist_ok=True)
    for name in ("TMPDIR", "TEMP", "TMP", "MPLCONFIGDIR"):
        os.environ[name] = scratch
    os.chdir(project)
    here = os.path.dirname(os.path.realpath(__file__))
    sys.path[:] = [entry for entry in sys.path if os.path.realpath(entry or ".") != here]
    guard, clock = Guard(project, scratch), limit(float(seconds))
    if mode == "file":
        script = os.path.realpath(sys.argv[6])
        sys.path[:0] = [os.path.dirname(script), libraries]
        sys.argv = [script]
        sys.addaudithook(guard)
        result = capture(guard, clock, lambda: runpy.run_path(script, run_name="__main__"), flush_open_files)
        print(json.dumps(result), file=reply, flush=True)
        os._exit(0)  # not a normal exit: that would wait for threads the script left running
    sys.path[:0] = ["", libraries]
    sys.argv = [""]
    namespace = {"__name__": "__main__"}
    sys.addaudithook(guard)
    for count, line in enumerate(sys.stdin, 1):
        request = json.loads(line)
        run = lambda: cell(request["code"], namespace, f"<run {count}>")
        script = request.get("file")
        result = capture(guard, clock, (lambda: as_file(namespace, os.path.realpath(script), run)) if script else run)
        result["watched"] = {name: size(namespace, name) for name in request.get("watch", ())}
        print(json.dumps(result), file=reply, flush=True)
    os._exit(0)


if __name__ == "__main__":
    main()
