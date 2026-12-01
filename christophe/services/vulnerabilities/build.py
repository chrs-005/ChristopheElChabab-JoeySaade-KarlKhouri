import sys
from pathlib import Path
from pybuilder.core import Author, after, init, task, use_plugin

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from christophe.services import build_support

use_plugin('python.core')
use_plugin('python.install_dependencies')
use_plugin('python.distutils')
name = 'christophe-elchabab-vulnerabilities'
version = '2.0.0'
summary = 'Vulnerability Management - Christophe ElChabab'
authors = [Author('Christophe ElChabab', 'cge24@mail.aub.edu')]
url = 'https://github.com/chrs-005/ChristopheElChabab-JoeySaade-KarlKhouri'
default_task = ['publish']
MODULES = {'joey': ['__init__.py', 'common.py', 'schema.sql'], 'christophe': ['__init__.py', 'common.py', 'delivery.py', 'schema.sql', 'vulnerabilities.py']}


@init
def configure(project):
    project.depends_on_requirements('requirements.txt')
    project.build_depends_on_requirements('requirements-dev.txt')
    project.set_property('dir_source_main_python', 'target/staging')
    project.set_property('distutils_commands', ['sdist', 'bdist_wheel'])
    project.include_file('joey', 'schema.sql')
    project.include_file('christophe', 'schema.sql')


@after('prepare')
def stage(project, logger):
    build_support.stage_sources(project, logger, MODULES)


@task('run_unit_tests')
def tests(project, logger, reactor):
    build_support.run_pytest(project, logger, reactor)


@after('publish')
def check_wheel(project, logger, reactor):
    build_support.verify_wheel(project, logger, reactor, 'christophe.vulnerabilities')
