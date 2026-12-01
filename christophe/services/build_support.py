from pathlib import Path
import subprocess

from pybuilder.errors import BuildFailedException
from karl.services.buildsupport import stage_sources, run_pytest


def verify_wheel(project, logger, reactor, module):
    python = reactor.python_env_registry['test'].executable
    wheel = next(Path(project.expand_path('$dir_dist', 'dist')).glob('*.whl'))
    subprocess.run([*python, '-m', 'pip', 'install', '--quiet', '--no-deps', '--force-reinstall', str(wheel)], check=True)
    code = '''
import importlib, os, tempfile
from pathlib import Path
with tempfile.TemporaryDirectory() as folder:
    os.environ['DATABASE_PATH'] = str(Path(folder) / 'wheel.db')
    from christophe.common import init_db
    init_db()
    module = importlib.import_module(MODULE)
    print('Installed module:', module.__file__)
    print('API routes:', len([r for r in module.app.routes if r.path.startswith('/api/')]))
'''.replace('MODULE', repr(module))
    result = subprocess.run([*python, '-c', code], cwd=project.expand_path('$dir_target'), capture_output=True, text=True)
    if result.returncode:
        raise BuildFailedException(result.stderr)
    for line in result.stdout.splitlines():
        logger.info(line)
