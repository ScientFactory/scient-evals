"""Python worker behind the evaluation's Compute stand-in: a kept session or one clean file run.

    kernel.py session PROJECT LIBRARIES    one JSON request per stdin line, one JSON result per stdout line
    kernel.py file PROJECT LIBRARIES PATH  run PATH from a clean start and print one JSON result

Code may write only inside PROJECT and may not start programs or open network connections. The
guard is an audit hook: it prevents accidents by the evaluated model, and is not a security boundary.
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
import traceback

# Effects only: scientific libraries read the registry, host name and native libraries on import.
DENIED = ("subprocess.Popen", "os.system", "os.exec", "os.spawn", "os.posix_spawn", "os.startfile",
          "os.fork", "os.forkpty", "socket.connect", "socket.bind", "socket.sendto", "socket.sendmsg",
          "socket.getaddrinfo", "socket.gethostbyname", "webbrowser.open", "urllib.Request",
          "winreg.CreateKey", "winreg.DeleteKey", "winreg.DeleteValue", "winreg.SetValue",
          "winreg.SaveKey", "winreg.LoadKey")
CHANGES = ("os.remove", "os.rename", "os.mkdir", "os.rmdir", "os.chmod", "os.chown", "os.truncate",
           "os.utime", "os.symlink", "os.link", "shutil.rmtree", "shutil.move", "shutil.copyfile",
           "shutil.copymode", "shutil.copystat", "shutil.copytree")
TARGET_SECOND = ("os.symlink", "os.link", "shutil.copyfile", "shutil.copymode", "shutil.copystat", "shutil.copytree")
WRITE = os.O_WRONLY | os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_TRUNC


class Guard:
    def __init__(self, project):
        self.project = os.path.realpath(project)
        self.blocked, self.wrote = [], set()

    def inside(self, target):
        if not isinstance(target, (str, bytes, os.PathLike)):
            return None
        full = os.path.realpath(os.fsdecode(target))
        if full == os.path.realpath(os.devnull):
            return None
        try:
            relative = os.path.relpath(full, self.project)
        except ValueError:
            return False
        return False if relative == ".." or relative.startswith(".." + os.sep) else relative.replace(os.sep, "/")

    def refuse(self, event):
        self.blocked.append(event)
        raise PermissionError(f"This evaluation session cannot do that ({event}). "
                              "It may write only inside the project and cannot start programs or use the network.")

    def __call__(self, event, args):
        if event == "open":
            if isinstance(args[2], int) and args[2] & WRITE:
                self.change(event, args[:1])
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


def failure(exc, project):
    """Show the exception with the frames of the code under test only, by project-relative path."""
    frames = []
    for frame in traceback.extract_tb(exc.__traceback__):
        if frame.filename.startswith("<run"):
            frames.append(frame)
        elif os.path.isabs(frame.filename) and os.path.realpath(frame.filename).startswith(project + os.sep):
            frame.filename = os.path.relpath(os.path.realpath(frame.filename), project).replace(os.sep, "/")
            frames.append(frame)
    text = "".join(["Traceback (most recent call last):\n", *traceback.format_list(frames),
                    *traceback.format_exception_only(type(exc), exc)])
    return dict(name=type(exc).__name__, text=text[-4000:])


def capture(guard, action):
    out, error = io.StringIO(), None
    guard.blocked, guard.wrote = [], set()
    importlib.invalidate_caches()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            action()
    except BaseException as exc:  # a script may raise SystemExit or KeyboardInterrupt
        if not (isinstance(exc, SystemExit) and exc.code in (None, 0)):
            error = failure(exc, guard.project)
    return dict(ok=error is None, output=out.getvalue()[-8000:], error=error,
                blocked=guard.blocked, wrote=sorted(guard.wrote))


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
    mode, project, libraries = sys.argv[1:4]
    reply = sys.stdout
    sys.dont_write_bytecode = True
    os.chdir(project)
    guard = Guard(project)
    if mode == "file":
        script = os.path.realpath(sys.argv[4])
        sys.path[:0] = [os.path.dirname(script), libraries]
        sys.argv = [script]
        sys.addaudithook(guard)
        result = capture(guard, lambda: runpy.run_path(script, run_name="__main__"))
        print(json.dumps(result), file=reply, flush=True)
        return
    sys.path[:0] = ["", libraries]
    sys.argv = [""]
    namespace = {"__name__": "__main__"}
    sys.addaudithook(guard)
    for count, line in enumerate(sys.stdin, 1):
        code = json.loads(line)["code"]
        result = capture(guard, lambda: cell(code, namespace, f"<run {count}>"))
        print(json.dumps(result), file=reply, flush=True)


if __name__ == "__main__":
    main()
