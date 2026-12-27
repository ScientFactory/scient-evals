"""Python worker behind the evaluation's Compute stand-in: a kept session or one clean file run.

    kernel.py session PROJECT LIBRARIES SCRATCH SECONDS    one JSON request per stdin line, one JSON result per stdout line
    kernel.py file PROJECT LIBRARIES SCRATCH SECONDS PATH  run PATH from a clean start and print one JSON result

Code may write only inside PROJECT (and SCRATCH, where temporary files go), and the usual ways to
start a program or open a network connection are refused. A run that outlasts SECONDS ends the
process, and the process ends with its last run whatever threads the code left behind. The guard is
an audit hook: it prevents accidents by the evaluated model, and is not a security boundary. Run
the worker from a folder of its own (compute.stage_worker), so the code cannot import the scorer.
"""
import ast
import contextlib
import importlib
import io
import json
import linecache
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
WRITE = os.O_WRONLY | os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_TRUNC


def under(full, folder):
    return full == folder or full.startswith(folder + os.sep)


class Guard:
    def __init__(self, project, scratch):
        self.project, self.scratch = os.path.realpath(project), os.path.realpath(scratch)
        self.blocked, self.wrote, self.raised = [], set(), []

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
            if isinstance(args[2], int) and args[2] & WRITE:
                self.change(event, args[:1])
        elif event == "sqlite3.connect":
            if args[0] not in ("", ":memory:"):
                self.change(event, args[:1])  # connecting creates the file
        elif event.startswith(CHANGES):
            self.change(event, args[1:2] if event in TARGET_SECOND else args[:2])
        elif event.startswith(DENIED):
            self.refuse(event)

    def change(self, event, targets):
        for target in targets:
            where = self.inside(target)
            if where is False:
                self.refuse(event)
            if where:
                self.wrote.add(where)

    def ended(self, exc):
        """Whether a refusal ended the run. Libraries catch many of their own refused probes."""
        while exc is not None:
            if any(exc is error for error in self.raised):
                return True
            exc = exc.__cause__ or exc.__context__
        return False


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


def capture(guard, clock, action):
    out, error, denied = io.StringIO(), None, False
    plain = Echo(out)
    guard.blocked, guard.wrote, guard.raised = [], set(), []
    importlib.invalidate_caches()
    clock["started"] = time.monotonic()
    try:
        with contextlib.redirect_stdout(plain), contextlib.redirect_stderr(out):
            action()
    except BaseException as exc:  # a script may raise SystemExit or KeyboardInterrupt
        if not (isinstance(exc, SystemExit) and exc.code in (None, 0)):
            error, denied = failure(exc, guard.project), guard.ended(exc)
    clock["started"] = None
    return dict(ok=error is None, output=out.getvalue()[-8000:], stdout=plain.getvalue()[-8000:], error=error,
                denied=denied, blocked=guard.blocked, wrote=sorted(guard.wrote))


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


def main():
    mode, seconds = sys.argv[1], sys.argv[5]
    project, libraries, scratch = map(os.path.abspath, sys.argv[2:5])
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
        result = capture(guard, clock, lambda: runpy.run_path(script, run_name="__main__"))
        print(json.dumps(result), file=reply, flush=True)
        os._exit(0)  # not a normal exit: that would wait for threads the script left running
    sys.path[:0] = ["", libraries]
    sys.argv = [""]
    namespace = {"__name__": "__main__"}
    sys.addaudithook(guard)
    for count, line in enumerate(sys.stdin, 1):
        code = json.loads(line)["code"]
        result = capture(guard, clock, lambda: cell(code, namespace, f"<run {count}>"))
        print(json.dumps(result), file=reply, flush=True)
    os._exit(0)


if __name__ == "__main__":
    main()
