#!/usr/bin/env python3
"""Check that every agent internal our own scripts use still exists in the installed agent.

Purpose: An agent update can remove or rename a function that a local script or plugin calls. The
         call then fails only when it next runs, often inside a broad except, so nothing is said.
         This reads the scripts (the code strings they hand to another interpreter included), and
         resolves each import and storage call against the installed agent, in a scratch agent home.
         Nothing is kept by hand: a new script or a new call is picked up by the next run.

Usage:   hermes_api_check.py [--agent DIR] [--skip NAME] DIR [DIR ...]
Exit:    0 everything resolves, 10 something is missing (one MISSING line each), 1 it could not check.

What it sees: imports of agent modules (also optional ones, unless the try catches only ImportError),
modules loaded by name with import_module or host_module, calls on an open storage namespace
(store.sessions.x), and calls on an object made from an agent class, also through a local factory
function. It does not follow an object passed between functions as an argument.
"""

from __future__ import annotations

import argparse
import ast
import contextlib
import importlib
import inspect
import os
import re
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

OK, CANNOT, MISSING = 0, 1, 10
SKIP_DIRS = {"node_modules", "venv", ".venv", "__pycache__", "site-packages", ".git"}
TEST_FILE = re.compile(r"(^test_|_test\.py$|_checks\.py$|^conftest\.py$)")
LOADERS = {"import_module", "host_module"}
STORE_WORDS = ("open_persistence", "open_store", "persistence_assembly")
STORE_OPENERS = {"open_persistence", "open_persistence_reader", "open_store"}
TIMEOUT_S = 300


def agent_tops(agent: Path) -> set[str]:
    """Top level module and package names the agent install provides."""
    names = {p.stem for p in agent.glob("*.py")}
    names |= {p.name for p in agent.iterdir() if (p / "__init__.py").is_file()}
    return names - {"tests", "scripts", "setup", "utils"}


def python_files(root: Path, skip: frozenset[str] = frozenset()):
    for folder, subfolders, names in os.walk(root):
        subfolders[:] = [d for d in subfolders if d not in SKIP_DIRS | skip]
        yield from (Path(folder) / n for n in names if n.endswith(".py"))


def answers_anything(cls: type) -> bool:
    """True for a class whose __getattr__ can return a value, so a missing name proves nothing.
    One that only raises (a helpful "this was removed" message) does not count."""
    hook = getattr(cls, "__getattr__", None)
    if hook is None:
        return False
    try:
        tree = ast.parse(textwrap.dedent(inspect.getsource(hook)))
    except (OSError, TypeError, SyntaxError):
        return True
    return any(isinstance(n, ast.Return) for n in ast.walk(tree))


def sources(dirs: list[Path], agent: Path, skip: frozenset[str] = frozenset()):
    """(file, tree, text) for each script and for each code string inside one."""
    for root in dirs:
        for path in sorted(python_files(root, skip)):
            if TEST_FILE.search(path.name) or agent in path.parents:
                continue
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
                tree = ast.parse(text)
            except (OSError, SyntaxError, ValueError):
                continue
            yield path, tree, text
            for node in ast.walk(tree):
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    code = node.value
                    if "import " in code:
                        try:
                            yield path, ast.parse(code), code
                        except (SyntaxError, ValueError):
                            continue


def optional_imports(tree) -> set[int]:
    """ids of import nodes inside a try that catches a missing import on purpose."""
    found = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Try):
            continue
        caught = [h.type for h in node.handlers if h.type is not None]
        names = {n.id for t in caught for n in ast.walk(t) if isinstance(n, ast.Name)}
        if names & {"ImportError", "ModuleNotFoundError"}:
            for stmt in node.body:
                found |= {id(n) for n in ast.walk(stmt)}
    return found


def dotted(node) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = dotted(node.value)
        return f"{base}.{node.attr}" if base else ""
    return ""


def loaded_module(node, tops) -> str:
    """The module name in import_module("x") or host_module("x"), when it is an agent one."""
    if isinstance(node, ast.Call) and node.args and dotted(node.func).split(".")[-1] in LOADERS:
        arg = node.args[0]
        if isinstance(arg, ast.Constant) and str(arg.value).split(".")[0] in tops:
            return str(arg.value)
    return ""


def is_agent_module(name: str, path: Path, tops: set[str]) -> bool:
    top = name.split(".")[0]
    if top not in tops:
        return False
    # a sibling of the same name wins over the agent's module when the script runs
    if (path.parent / top / "__init__.py").is_file():
        return False
    return not (name == top and (path.parent / f"{top}.py").is_file())


class Resolver:
    """Imports each referenced module once and answers whether a name is there."""

    def __init__(self, tops):
        self.tops = tops
        self.modules: dict[str, object] = {}
        self.unchecked: dict[str, str] = {}

    def module(self, name: str):
        """(module, gone). (None, False) means it could not be judged."""
        if name not in self.modules:
            try:
                self.modules[name] = importlib.import_module(name)
            except ModuleNotFoundError as e:
                missing = (e.name or "").split(".")[0]
                if missing in self.tops:
                    self.modules[name] = False
                else:
                    self.unchecked[name] = f"needs the package {missing}"
                    self.modules[name] = None
            except BaseException as e:  # noqa: BLE001 - a module may raise anything on import
                self.unchecked[name] = f"{type(e).__name__} on import"
                self.modules[name] = None
        found = self.modules[name]
        return (found or None), found is False

    def member(self, module: str, name: str):
        """(object, gone) for `from module import name`."""
        mod, gone = self.module(module)
        if mod is None:
            return None, gone
        if hasattr(mod, name):
            return getattr(mod, name), False
        sub, _ = self.module(f"{module}.{name}")
        if sub is not None or f"{module}.{name}" in self.unchecked:
            return sub, False
        return None, True


class Storage:
    """An open store of the agent, in the scratch home. Its namespaces (store.sessions and so on)
    are looked up when asked for, since the store may not list them."""

    def __init__(self):
        self.store = self.opened = None
        try:
            assembly = importlib.import_module("persistence_assembly")
            opener, scope = assembly.open_persistence, assembly.profile_scope
        except (ImportError, AttributeError):
            return  # an agent without this interface, its imports are reported as missing
        self.opened = opener(scope(), eager=True)
        self.store = self.opened.__enter__()

    def namespace(self, name: str):
        value = getattr(self.store, name, None) if self.store is not None else None
        kind = type(value).__module__
        return value if kind.startswith("persistence") and not callable(value) else None

    def lacks(self, name: str) -> bool:
        return self.store is not None and not hasattr(self.store, name)

    def close(self):
        if self.opened is not None:
            self.opened.__exit__(None, None, None)


def store_names(tree) -> set[str]:
    """Names this code binds to an open store."""
    found = set()
    for node in ast.walk(tree):
        pairs = []
        if isinstance(node, ast.Assign):
            pairs = [(t, node.value) for t in node.targets]
        elif isinstance(node, ast.withitem) and node.optional_vars is not None:
            pairs = [(node.optional_vars, node.context_expr)]
        for target, value in pairs:
            if isinstance(value, ast.Call) and dotted(value.func).split(".")[-1] in STORE_OPENERS:
                found.add(dotted(target))
    return found - {""}


def scopes(tree):
    """(statements-owner, nodes) for the module and each function, nested functions excluded."""
    owners = [tree] + [
        n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
    ]
    for owner in owners:
        nodes, todo = [], list(ast.iter_child_nodes(owner))
        while todo:
            node = todo.pop()
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            nodes.append(node)
            todo.extend(ast.iter_child_nodes(node))
        yield owner, nodes


def agent_python(agent: Path) -> str:
    """The interpreter the agent's own launcher starts, else its venv, else this one."""
    try:
        text = (agent / ".hermes" / "bin" / "hermes").read_text(encoding="utf-8", errors="replace")
    except OSError:
        text = ""
    named = re.search(r"""^exec ["']?([^"'\n]*?python[\d.]*)["']?\s""", text, re.M)
    venv = agent / "venv" / "bin" / "python"
    for path in ([Path(named[1])] if named else []) + [venv]:
        if path.is_file():
            return str(path)
    return sys.executable


def check(dirs: list[Path], agent: Path, skip: frozenset[str] = frozenset()) -> int:
    tops = agent_tops(agent)
    res = Resolver(tops)
    missing: dict[str, set[str]] = {}
    files, refs = set(), 0
    found = list(sources(dirs, agent, skip))
    classes: dict[int, dict[str, type]] = {}  # per source: local name -> agent class
    factories: dict[tuple[Path, str], type] = {}  # (folder, function name) -> class it returns
    defined: dict[tuple[Path, str], int] = {}
    imported: dict[int, set[str]] = {}

    def gone(ref, path):
        missing.setdefault(ref, set()).add(path.name)

    for i, (path, tree, _text) in enumerate(found):
        files.add(path)
        optional = optional_imports(tree)
        names = classes.setdefault(i, {})
        loaded: dict[str, str] = {}
        for node in ast.walk(tree):
            if id(node) in optional:
                continue
            if isinstance(node, ast.ImportFrom) and node.module and not node.level:
                if not is_agent_module(node.module, path, tops):
                    continue
                for alias in node.names:
                    if alias.name == "*":
                        continue
                    refs += 1
                    obj, is_gone = res.member(node.module, alias.name)
                    if is_gone:
                        gone(f"{node.module}.{alias.name}", path)
                    elif inspect.isclass(obj):
                        names[alias.asname or alias.name] = obj
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if is_agent_module(alias.name, path, tops):
                        refs += 1
                        if res.module(alias.name)[1]:
                            gone(alias.name, path)
            elif isinstance(node, ast.Assign) and loaded_module(node.value, tops):
                for target in node.targets:
                    loaded[dotted(target)] = loaded_module(node.value, tops)
        for node in ast.walk(tree):
            module = loaded_module(node, tops)
            if module:
                refs += 1
                if res.module(module)[1]:
                    gone(module, path)
            if isinstance(node, ast.Attribute):
                module = loaded.get(dotted(node.value)) or loaded_module(node.value, tops)
                if module:
                    refs += 1
                    obj, is_gone = res.member(module, node.attr)
                    if is_gone:
                        gone(f"{module}.{node.attr}", path)
                    elif inspect.isclass(obj):
                        names[f"{module}:{node.attr}"] = obj

    def made_class(i, call):
        """The agent class a call constructs, or None."""
        if not isinstance(call, ast.Call):
            return None
        func = call.func
        if dotted(func) in classes[i]:
            return classes[i][dotted(func)]
        if isinstance(func, ast.Attribute) and loaded_module(func.value, tops):
            return classes[i].get(f"{loaded_module(func.value, tops)}:{func.attr}")
        # a local factory: foo() or helper.foo(), never module.foo() of something imported
        parts = dotted(func).split(".")
        if len(parts) > 2 or (len(parts) == 2 and parts[0] in imported[i] | {"self", "cls"}):
            return None
        key = (found[i][0].parent, parts[-1])
        return factories.get(key) if defined.get(key) == 1 else None

    for i, (path, tree, _text) in enumerate(found):
        imported[i] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported[i] |= {(a.asname or a.name).split(".")[0] for a in node.names}
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                key = (path.parent, node.name)
                defined[key] = defined.get(key, 0) + 1
    for i, (path, tree, _text) in enumerate(found):
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for ret in ast.walk(node):
                    if isinstance(ret, ast.Return) and made_class(i, ret.value):
                        factories[(path.parent, node.name)] = made_class(i, ret.value)

    storage = Storage()
    for i, (path, tree, text) in enumerate(found):
        uses_store = any(word in text for word in STORE_WORDS)
        stores = store_names(tree) if uses_store else set()
        shared: dict[str, type] = {}
        for owner, nodes in scopes(tree):
            bound = dict(shared)
            for node in nodes:
                pairs = []
                if isinstance(node, ast.Assign):
                    pairs = [(t, node.value) for t in node.targets]
                elif isinstance(node, ast.withitem) and node.optional_vars is not None:
                    pairs = [(node.optional_vars, node.context_expr)]
                for target, value in pairs:
                    name, cls = dotted(target), made_class(i, value)
                    if not name:
                        continue
                    if cls is None:
                        bound.pop(name, None)
                        continue
                    bound[name] = cls
                    if owner is tree or name.startswith("self."):
                        shared[name] = cls
            for node in nodes:
                if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
                    continue
                receiver, method = node.func.value, node.func.attr
                cls = bound.get(dotted(receiver)) or made_class(i, receiver)
                if cls is not None and not answers_anything(cls):
                    refs += 1
                    if not hasattr(cls, method):
                        gone(f"{cls.__module__}.{cls.__name__}.{method}", path)
                elif uses_store and isinstance(receiver, ast.Attribute):
                    group = storage.namespace(receiver.attr)
                    if group is not None:
                        refs += 1
                        if not hasattr(group, method):
                            gone(f"store.{receiver.attr}.{method}", path)
                    elif dotted(receiver.value) in stores and storage.lacks(receiver.attr):
                        refs += 1
                        gone(f"store.{receiver.attr}", path)
    storage.close()

    for name, why in sorted(res.unchecked.items()):
        print(f"UNCHECKED: {name} ({why})")
    if not refs:
        print(f"CANNOT: no agent reference found in {len(files)} files, check the folders")
        return CANNOT
    for ref, used in sorted(missing.items()):
        more = f" and {len(used) - 3} more" if len(used) > 3 else ""
        print(f"MISSING: {ref}, used by {', '.join(sorted(used)[:3])}{more}")
    if missing:
        return MISSING
    print(f"OK: {refs} agent references in {len(files)} files resolve")
    return OK


def main(argv: list[str] | None = None) -> int:
    home = Path(os.environ.get("HERMES_HOME") or Path.home() / ".hermes").expanduser()
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("--agent", default=os.environ.get("HERMES_UPDATE_CHECKOUT"))
    parser.add_argument("--inside", metavar="SCRATCH", help=argparse.SUPPRESS)
    parser.add_argument(
        "--skip", action="append", default=[], help="folder name to leave out, repeatable"
    )
    parser.add_argument("dirs", nargs="+")
    args = parser.parse_args(argv)
    agent = Path(args.agent or home / "hermes-agent").expanduser().resolve()
    dirs = [Path(d).expanduser().resolve() for d in args.dirs]
    gone = [str(d) for d in dirs if not d.is_dir()]
    if gone or not agent.is_dir():
        print(f"CANNOT: not a folder: {', '.join(gone) or agent}")
        return CANNOT
    if args.inside:
        sys.path[0] = str(agent)  # never this script's folder, its files would shadow the agent's
        # The bootstrap puts the installed packages on the path. It must see the agent's real home,
        # an empty one makes it install a whole runtime. Everything after it works in the scratch home.
        home = agent.parent
        if not (home / "installs").is_dir():  # the checkout lives apart from its home
            home = os.environ.get("HERMES_HOME") or home
        os.environ["HERMES_HOME"] = str(home)
        with contextlib.suppress(ImportError):
            importlib.import_module("hermes_bootstrap")
        os.environ["HERMES_HOME"] = args.inside
        return check(dirs, agent, frozenset(args.skip))
    with tempfile.TemporaryDirectory(prefix="api-check-") as scratch:
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        # macOS framework Python hands these down, and they hide the agent venv's own packages
        for name in ("__PYVENV_LAUNCHER__", "PYTHONHOME", "PYTHONPATH"):
            env.pop(name, None)
        cmd = [agent_python(agent), str(Path(__file__).resolve())]
        cmd += ["--inside", scratch, "--agent", str(agent)]
        cmd += [f"--skip={name}" for name in args.skip] + [str(d) for d in dirs]
        try:
            run = subprocess.run(cmd, capture_output=True, text=True, timeout=TIMEOUT_S, env=env)
        except (OSError, subprocess.TimeoutExpired) as e:
            print(f"CANNOT: {type(e).__name__}")
            return CANNOT
    words = ("OK:", "MISSING:", "UNCHECKED:", "CANNOT:")
    print("\n".join(ln for ln in run.stdout.splitlines() if ln.startswith(words)))
    if run.returncode not in (OK, MISSING, CANNOT):
        last = (run.stderr.strip().splitlines() or [f"exit {run.returncode}"])[-1]
        print(f"CANNOT: {last[:200]}")
        return CANNOT
    if run.returncode == CANNOT and "CANNOT:" not in run.stdout:
        last = (run.stderr.strip().splitlines() or ["no output"])[-1]
        print(f"CANNOT: {last[:200]}")
    return run.returncode


if __name__ == "__main__":
    sys.exit(main())
