"""PyBuilder configuration: Joey Saade | Asset Management service (Sprint II).

Run from this folder:
    pyb            prepare the build venvs, stage the service modules, run the pytest suite, build sdist and wheel,
                   then install the wheel into the clean test venv and import the service from it
    pyb package    the same, stopping after the distribution folder (target/dist/...) is assembled
    pyb clean      delete target/
"""
import sys
from pathlib import Path

from pybuilder.core import Author, after, init, task, use_plugin

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import buildsupport  # noqa: E402

use_plugin("python.core")
use_plugin("python.install_dependencies")
use_plugin("python.distutils")

name = "joey-saade-assets"
version = "2.0.0"
summary = "Asset Management service: security asset inventory, search and change history (Joey Saade)"
description = ("Maintains the organisation's security asset inventory with validated types, IP addresses, criticality, "
               "status and owner, role-based access, searchable fields and a full create/update/delete history.")
authors = [Author("Joey Saade", "")]
url = "https://github.com/chrs-005/ChristopheElChabab-JoeySaade-KarlKhouri"
default_task = ["publish"]

# Only what this service imports: its own module, the shared auth/database helper and the schema.
MODULES = {
    "joey": ["__init__.py", "common.py", "health.py", "assets.py", "schema.sql"],
}


@init
def set_properties(project):
    project.depends_on_requirements("requirements.txt")
    project.build_depends_on_requirements("requirements-dev.txt")
    project.set_property("dir_source_main_python", "target/staging")
    project.include_file("joey", "schema.sql")
    project.set_property("distutils_commands", ["sdist", "bdist_wheel"])
    project.set_property("distutils_classifiers", [
        "Programming Language :: Python :: 3.12",
        "Framework :: FastAPI",
        "Topic :: Security",
    ])


@after("prepare")
def stage_service_modules(project, logger):
    buildsupport.stage_sources(project, logger, MODULES)


@task("run_unit_tests", description="Run the Asset Management pytest suite")
def run_service_tests(project, logger, reactor):
    buildsupport.run_pytest(project, logger, reactor)


@after("publish")
def check_built_wheel(project, logger, reactor):
    buildsupport.verify_wheel(project, logger, reactor, "joey.assets")
