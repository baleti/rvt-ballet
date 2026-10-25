"""Ships the flat reader modules plus their two data files next to them (modules locate data via __file__)."""
import os, shutil
from setuptools import setup
from setuptools.command.build_py import build_py

DATA = ['category_names.json', 'rvt_hints.json']


class BuildPy(build_py):
    def run(self):
        super().run()
        for f in DATA:
            shutil.copy(os.path.join(os.path.dirname(os.path.abspath(__file__)), f), os.path.join(self.build_lib, f))

    def get_outputs(self, include_bytecode=True):
        return list(super().get_outputs(include_bytecode)) + [os.path.join(self.build_lib, f) for f in DATA]


setup(cmdclass={'build_py': BuildPy})
