"""Offline-only diagnostic tooling for AeroSpatial session streams.

A legacy flat module name owns the implementation when both public names
exist. Grouped imports of that file are bound to the same module object.
"""
from importlib import import_module as _import_module
from importlib.util import find_spec as _find_spec, spec_from_file_location as _file_spec
from pathlib import Path as _Path
import sys as _sys

__version__ = "0.4.0"


def _execute_legacy_entry(namespace, flat):
    # runpy requests code without importing the target. Preserve the flat
    # package context for relative imports and the normal __main__ guards.
    spec = _find_spec(flat)
    namespace.update(__package__=spec.parent, __spec__=spec,
                     __file__=spec.origin, __loader__=spec.loader)
    exec(spec.loader.get_code(flat), namespace)


class _GroupedAlias:
    def __init__(self, flat):
        self.flat = flat

    def create_module(self, spec):
        return None

    def exec_module(self, placeholder):
        # Replacing the entry, rather than returning the canonical object
        # from create_module, keeps importlib from overwriting its spec/name.
        _sys.modules[placeholder.__name__] = _import_module(self.flat)

    def get_code(self, fullname):
        return compile(
            "from aerospatial_tools import _execute_legacy_entry\n"
            f"_execute_legacy_entry(globals(), {self.flat!r})\n",
            "<aerospatial import alias>", "exec",
        )


class _GroupedAliasFinder:
    def __init__(self, aliases):
        self.aliases = aliases

    def find_spec(self, fullname, path=None, target=None):
        match = self.aliases.get(fullname)
        if match is not None:
            flat, origin = match
            return _file_spec(fullname, origin, loader=_GroupedAlias(flat))
        return None


def _install_grouped_aliases():
    root = _Path(__file__).resolve().parent
    directories = [directory for directory in sorted(root.iterdir())
                   if directory.is_dir() and (directory / "__init__.py").is_file()]
    aliases = {}
    owned_names = set()
    for directory in (root, *directories):
        if directory != root and str(directory) not in __path__:
            __path__.append(str(directory))
        for file in sorted(directory.glob("*.py")):
            name = file.stem
            if name in owned_names or name in ("__main__", "__init__"):
                continue
            owned_names.add(name)
            if directory != root:
                aliases[f"{__name__}.{directory.name}.{name}"] = (f"{__name__}.{name}", file)
    aliases[f"{__name__}.Data.audit_rules"] = aliases[f"{__name__}.Observation.audit_rules"]
    global _alias_finder
    previous = globals().get("_alias_finder")
    if previous in _sys.meta_path:
        _sys.meta_path.remove(previous)
    _alias_finder = _GroupedAliasFinder(aliases)
    _sys.meta_path.insert(0, _alias_finder)


_install_grouped_aliases()
