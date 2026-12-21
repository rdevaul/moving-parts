#!/usr/bin/env python3
"""Stage 0 analyser: unused-binding diagnostic.

Catches the dead-locals failure class: bindings defined but never applied
(e.g. `xm_pocket` / `xm_thru` / `top_thru` defined, no boolean ever
references them -> the base cuts nothing). The DSL checker's opinion is not
a gate; this check parses the *source* instead.

Grammars:
  auto    (default) .py files -> python, everything else -> yapcad
  yapcad  the yapCAD DSL, parsed with yapCAD's own lexer/parser
          (`yapcad.dsl`). yapCAD must be importable; set YAPCAD_SRC to its
          src/ directory if it is not installed.
  python  Python build scripts, parsed with the stdlib `ast` module
  raw     textual heuristic for any other DSL: `[let] name [: type] = ...`
          or `name := ...` at statement level

Bindings are scoped: a local in one command/function is "used" only by uses
inside that command/function, so the same name used elsewhere does not mask
a dead local. Function-local results are reported as `FUNC.name`.

Fail-closed: a file that cannot be parsed is an ERROR (exit 1), never a
pass, and the raw heuristic fails if it recognises no bindings at all.

Usage:
  python3 scorers/dsl_unused_bindings.py robot_arm.dsl [more.dsl ...]
      [--grammar auto|yapcad|python|raw] [--allow name ...] [--json]

Exit code: 0 if no unused bindings, 1 otherwise.
"""

from __future__ import annotations

import argparse
import ast
import dataclasses
import json
import os
import re
import sys

_IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


# ---------------------------------------------------------------- python grammar

_PY_SCOPES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)


def _scan_python(source: str, path: str):
    """Returns (defined, used): defined maps scoped key -> line; used is a
    set of scoped keys. Module-level names are keyed by bare name and are
    used by a load anywhere in the file; function locals are keyed
    `func.name` and are used only by loads inside that function (including
    nested closures)."""
    tree = ast.parse(source, filename=path)

    def scope_of(node, parents):
        """Innermost enclosing function scope name, or None for module."""
        for p in reversed(parents):
            if isinstance(p, _PY_SCOPES):
                return p
        return None

    defined = {}
    loads = []  # (name, chain of enclosing scopes)

    def visit(node, parents):
        here = parents + [node]
        scope = scope_of(node, parents)
        if isinstance(node, ast.Name):
            if isinstance(node.ctx, ast.Load):
                loads.append((node.id, [p for p in parents if isinstance(p, _PY_SCOPES)]))
            elif (isinstance(node.ctx, ast.Store) and _is_binding_target(parents)
                  and not _in_class_body(parents)):
                defined.setdefault(_py_key(scope, node.id), node.lineno)
        elif isinstance(node, (ast.Global, ast.Nonlocal)):
            for name in node.names:  # writes go to an outer scope: treat as used
                loads.append((name, [p for p in parents if isinstance(p, _PY_SCOPES)]))
        for child in ast.iter_child_nodes(node):
            visit(child, here)

    visit(tree, [])

    used = set()
    for name, chain in loads:
        used.add(name)  # module-level binding
        for fn in chain:
            used.add(_py_key(fn, name))
    return defined, used


def _is_binding_target(parents) -> bool:
    """Only plain assignments count as bindings. Loop variables, `with ... as`
    targets, comprehension variables, and except names are not flagged."""
    for p in reversed(parents):
        if isinstance(p, (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.NamedExpr)):
            return True
        if isinstance(p, (ast.For, ast.AsyncFor, ast.comprehension, ast.withitem,
                          ast.ExceptHandler, ast.stmt)):
            return False
    return False


def _in_class_body(parents) -> bool:
    """Class-body names are attributes (dataclass fields etc.), not locals."""
    for p in reversed(parents):
        if isinstance(p, _PY_SCOPES):
            return False
        if isinstance(p, ast.ClassDef):
            return True
    return False


def _py_key(scope, name: str) -> str:
    if scope is None:
        return name
    return f"{getattr(scope, 'name', '<lambda>')}.{name}"


# ---------------------------------------------------------------- yapcad grammar

def _import_yapcad_dsl():
    try:
        from yapcad import dsl  # noqa: F401
        return dsl
    except ImportError:
        src = os.environ.get("YAPCAD_SRC")
        if src and os.path.isdir(src):
            sys.path.insert(0, src)
            from yapcad import dsl  # noqa: F811
            return dsl
        raise ImportError(
            "yapcad.dsl is not importable; install yapCAD or set YAPCAD_SRC "
            "to its src/ directory (the yapcad grammar requires yapCAD's parser)")


def _scan_yapcad(source: str, path: str):
    dsl = _import_yapcad_dsl()
    from yapcad.dsl import ast as yast

    module = dsl.parse(dsl.tokenize(source, path), path, source)

    defined = {}
    used = set()
    for fn in module.functions:
        names_defined = {}
        names_used = set()
        _walk_yapcad(fn, yast, names_defined, names_used)
        for name, line in names_defined.items():
            defined.setdefault(f"{fn.name}.{name}", line)
        for name in names_used:
            used.add(f"{fn.name}.{name}")
    return defined, used


def _walk_yapcad(node, yast, defined, used):
    if isinstance(node, list):
        for item in node:
            _walk_yapcad(item, yast, defined, used)
        return
    if not isinstance(node, yast.AstNode):
        return

    if isinstance(node, yast.VarDecl):
        defined.setdefault(node.name, node.span.start.line)
        _walk_yapcad(node.initializer, yast, defined, used)
        return
    if isinstance(node, yast.AssignmentStatement):
        # `x = ...` rebinds x; it is not a use of x. Member/index targets
        # (x.y = ..., x[i] = ...) do read x.
        if not isinstance(node.target, yast.Identifier):
            _walk_yapcad(node.target, yast, defined, used)
        _walk_yapcad(node.value, yast, defined, used)
        return
    if isinstance(node, yast.Identifier):
        used.add(node.name)
        return
    if isinstance(node, (yast.PythonExpr, yast.PythonBlock)):
        # embedded Python can read any DSL local; be conservative
        used.update(_IDENT_RE.findall(node.code))
        return

    for f in dataclasses.fields(node):
        if f.name == "span":
            continue
        _walk_yapcad(getattr(node, f.name), yast, defined, used)


# ---------------------------------------------------------------- raw grammar

_RAW_DEF_RE = re.compile(
    r"^[ \t]*(?:let[ \t]+)?([A-Za-z_][A-Za-z0-9_]*)[ \t]*"
    r"(?::[ \t]*[A-Za-z_][A-Za-z0-9_\[\], \t.]*?)?[ \t]*(?::=|=)(?!=)",
    re.M,
)
_RAW_COMMENT_RE = re.compile(r"#[^\n]*|//[^\n]*")


def _scan_raw(source: str, path: str):
    # blank comments (preserving offsets) so names in comments neither
    # define nor use anything
    text = _RAW_COMMENT_RE.sub(lambda m: " " * len(m.group(0)), source)

    # paren depth at each offset: `width=3,` inside a call is a keyword
    # argument, not a binding
    depth = [0] * (len(text) + 1)
    d = 0
    for i, ch in enumerate(text):
        depth[i] = d
        if ch in "([{":
            d += 1
        elif ch in ")]}":
            d = max(0, d - 1)

    defined = {}
    blanks = []
    for m in _RAW_DEF_RE.finditer(text):
        if depth[m.start(1)] != 0:
            continue
        defined.setdefault(m.group(1), text[:m.start()].count("\n") + 1)
        blanks.append((m.start(1), m.end(1)))
    # blank out the defining occurrence so "xm_pocket := ..." is not a *use*
    body = list(text)
    for s, e in blanks:
        for i in range(s, e):
            body[i] = " "
    used = set(_IDENT_RE.findall("".join(body)))
    return defined, used


# ---------------------------------------------------------------- check

def resolve_grammar(path: str, grammar: str) -> str:
    if grammar != "auto":
        return grammar
    return "python" if path.endswith(".py") else "yapcad"


def check(path: str, grammar: str = "auto", allow=(), ignore_prefixes=("_",)) -> dict:
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        source = fh.read()

    grammar = resolve_grammar(path, grammar)
    if grammar == "raw":
        defined, used = _scan_raw(source, path)
    elif grammar == "yapcad":
        defined, used = _scan_yapcad(source, path)
    elif grammar == "python":
        defined, used = _scan_python(source, path)
    else:
        raise ValueError(f"unknown grammar {grammar!r}")

    allow = set(allow)
    unused = {}
    for key, line in defined.items():
        bare = key.rsplit(".", 1)[-1]
        if key in used or key in allow or bare in allow:
            continue
        if any(bare.startswith(p) for p in ignore_prefixes):
            continue
        unused[key] = line

    result = {
        "path": path,
        "grammar": grammar,
        "bindings_defined": len(defined),
        "unused": unused,
        "unused_count": len(unused),
        "pass": len(unused) == 0,
    }
    if grammar == "raw" and not defined and source.strip():
        # fail closed: a non-empty source with zero recognised bindings means
        # the heuristic does not understand this grammar, not that it is clean
        result["error"] = "raw grammar recognised no bindings; the source is in a grammar it does not understand"
        result["pass"] = False
    return result


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", nargs="+")
    ap.add_argument("--grammar", choices=("auto", "yapcad", "python", "raw"), default="auto")
    ap.add_argument("--allow", nargs="*", default=[],
                    help="names (bare or FUNC.name) that may be defined-but-unused")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    results = []
    for path in args.source:
        try:
            results.append(check(path, args.grammar, args.allow))
        except Exception as exc:  # parser errors from any grammar: fail closed
            results.append({"path": path, "error": f"{type(exc).__name__}: {exc}", "pass": False})

    if args.json:
        print(json.dumps(results if len(results) > 1 else results[0], indent=2))
    else:
        for r in results:
            if "error" in r:
                print(f"{r['path']}: ERROR {r['error']}")
                continue
            if r["unused"]:
                for name, line in sorted(r["unused"].items(), key=lambda kv: kv[1]):
                    print(f"{r['path']}:{line}: unused binding `{name}` — defined, never applied")
            else:
                print(f"{r['path']}: {r['bindings_defined']} binding(s) [{r['grammar']}], none unused")

    return 0 if all(r.get("pass") for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
