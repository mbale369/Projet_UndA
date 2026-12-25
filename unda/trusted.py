"""Exécute le moteur local à partir des octets dont l'empreinte a été vérifiée.

Python peut sinon préférer un __pycache__ ou un module ajouté dans engine/,
que le contrôle des fichiers .py ne voit pas.
"""
import hashlib
import importlib.abc
import importlib.util
import sys


class Engine(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def __init__(self, folder, pins):
        self.sources = {}
        for name, pin in pins.items():
            path = folder/name
            data = path.read_bytes()
            if (path.name != name or path.suffix != '.py' or path.stem in sys.stdlib_module_names
                    or hashlib.sha256(data).hexdigest() != pin):
                raise ValueError('Moteur local à reconstruire')
            self.sources[path.stem] = (str(path), data)

    def find_spec(self, name, path=None, target=None):
        if name not in self.sources:
            return None
        return importlib.util.spec_from_file_location(name, self.sources[name][0], loader=self)

    def create_module(self, spec):
        return None

    def exec_module(self, module):
        path, data = self.sources[module.__name__]
        exec(compile(data, path, 'exec', dont_inherit=True), module.__dict__)


def install(folder, pins):
    """First in line: nothing else on the path can take the name of an engine module."""
    engine = Engine(folder, pins)
    if any(name in sys.modules for name in engine.sources):
        raise ValueError('Moteur local à reconstruire')
    sys.meta_path.insert(0, engine)
