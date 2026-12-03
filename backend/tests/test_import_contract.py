from __future__ import annotations

import ast
from pathlib import Path

DOMAIN_MODULES = frozenset(
    {"platform", "breaker_policy", "tracing", "jobs", "evaluation", "security"}
)


def _iter_imported_targets(tree: ast.AST) -> list[tuple[int, str]]:
    imports: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append((node.lineno, alias.name))
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.append((node.lineno, node.module))
    return imports


def test_domain_module_facade_import_contract() -> None:
    """Enforces that cross-module imports only target `app.<domain>.api`."""
    app_root = Path(__file__).resolve().parents[1] / "app"
    violations: list[str] = []

    for py_file in sorted(app_root.rglob("*.py")):
        rel_parts = py_file.relative_to(app_root).parts
        owner_domain = rel_parts[0] if len(rel_parts) > 1 and rel_parts[0] in DOMAIN_MODULES else None

        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for lineno, module_path in _iter_imported_targets(tree):
            parts = module_path.split(".")
            if len(parts) < 2 or parts[0] != "app":
                continue

            target_domain = parts[1]
            if target_domain not in DOMAIN_MODULES:
                continue

            # Same-domain internal imports are allowed
            if owner_domain == target_domain:
                continue

            # Cross-domain or top-level (main.py / worker.py / cli.py) imports must go through app.<domain>.api
            if parts != ["app", target_domain, "api"]:
                violations.append(
                    f"{py_file.relative_to(app_root)}:{lineno} imports '{module_path}' "
                    f"(must import from 'app.{target_domain}.api')"
                )

    assert not violations, "Module facade boundary violations detected:\n" + "\n".join(violations)
