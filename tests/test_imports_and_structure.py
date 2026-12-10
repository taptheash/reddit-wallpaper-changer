"""Catches the 'app won't even start' class of bugs: import errors and the
duplicate-definition corruption that py_compile lets through."""

import ast
import importlib
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "src"


@pytest.mark.parametrize("module", [
    "config_manager", "image_sources", "wallpaper_setter", "wallpaper_manager",
])
def test_core_modules_import(module):
    importlib.import_module(module)


def test_settings_gui_imports():
    pytest.importorskip("tkinter")
    importlib.import_module("settings_gui")


@pytest.mark.parametrize("module", ["system_tray", "main"])
def test_tray_modules_import(module):
    try:
        importlib.import_module(module)
    except Exception as e:  # pystray needs a desktop session; on Windows it always has one
        if "display" in str(e).lower() or "xlib" in str(e).lower():
            pytest.skip(f"no desktop session here: {e}")
        raise


def _duplicates(tree):
    found = []
    scopes = [tree] + [n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]
    for scope in scopes:
        seen = {}
        for node in scope.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                if node.name in seen:
                    owner = getattr(scope, "name", "<module>")
                    found.append(f"{owner}.{node.name} (lines {seen[node.name]} and {node.lineno})")
                seen[node.name] = node.lineno
    return found


@pytest.mark.parametrize("path", sorted(SRC.glob("*.py")), ids=lambda p: p.name)
def test_no_duplicate_definitions(path):
    """A second def with the same name silently replaces the first."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    assert _duplicates(tree) == []
