"""Verify the reviewed offline scenario inputs before building a wheel."""

from pathlib import Path
from runpy import run_path

from setuptools import setup
from setuptools.command.build_py import build_py

ROOT = Path(__file__).resolve().parent


class VerifyScenarioFixtures(build_py):
    def run(self):
        manifest = run_path(str(ROOT / "tradebot" / "_lab_scenario_fixtures.py"))
        manifest["verified_build_inputs"](ROOT)
        super().run()


setup(cmdclass={"build_py": VerifyScenarioFixtures})
