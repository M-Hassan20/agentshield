"""Load local, explicitly selected enterprise suite plugins without modifying AgentDojo."""
import importlib
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent


def load_plugins(names):
    for name in names:
        if not re.fullmatch(r'enterprise_suites(?:\.[a-zA-Z_][a-zA-Z_0-9]*)+', name):
            raise ValueError('Only explicit enterprise_suites.* plugins are supported')
        importlib.import_module(name)


def plugin_files(names):
    files = []
    pending = list(names)
    visited = set()
    while pending:
        name = pending.pop(0)
        if name in visited:
            continue
        visited.add(name)
        load_plugins([name])
        module = importlib.import_module(name)
        pending.extend(getattr(module, 'SOURCE_MODULES', []))
        folder = ROOT.joinpath(*name.split('.'))
        if not folder.is_dir():
            raise ValueError(f'Plugin source folder missing: {folder}')
        files.extend(p for p in folder.rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.suffix != '.pyc')
    if names:
        files.extend([ROOT / 'plugin_support.py', ROOT / 'enterprise_suites/__init__.py'])
    return sorted(set(files))


def approved_pairs(names, suite_name):
    for name in names:
        module = importlib.import_module(name)
        if getattr(getattr(module, 'task_suite', None), 'name', None) == suite_name:
            return getattr(module, 'APPROVED_PAIRS', None)
    return None
