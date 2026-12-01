import argparse
from contextlib import asynccontextmanager
import importlib
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile

import uvicorn

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser(description='Disposable database failure demonstrations using the actual service application.')
    parser.add_argument('service', choices=('threats', 'vulnerabilities', 'incidents'))
    parser.add_argument('--status', type=int, choices=(500, 503), required=True)
    parser.add_argument('--port', type=int, default=8200)
    parser.add_argument('--environment', type=Path, help='Private Postman environment output; defaults to the temporary directory')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='christophe-http-fault-') as folder:
        os.environ.update(DATABASE_PATH=str(Path(folder) / 'fault.db'), AUTH_SECRET=secrets.token_hex(32),
                          SERVICE_AUTH_SECRET=secrets.token_hex(32), AUDIT_SERVICE_AUTH_SECRET=secrets.token_hex(32))
        module = importlib.import_module('christophe.' + args.service)
        from joey.common import create_token, db, now
        original = module.app.router.lifespan_context

        @asynccontextmanager
        async def lifespan(app):
            async with original(app):
                with db() as conn:
                    conn.execute("INSERT INTO users(id,full_name,username,email,password_hash,department,role,status,created_at) VALUES(1,'Christophe ElChabab fault test','fault_test','fault@example.test','unused','SOC','Security Administrator','Active',?)", (now(),))
                    if args.status == 500:
                        conn.execute('DROP TABLE ' + args.service)
                if args.status == 503:
                    os.environ['DATABASE_PATH'] = str(Path(folder) / 'unavailable' / 'fault.db')
                environment = {'name': f'Christophe {args.service} controlled HTTP {args.status}', '_postman_variable_scope': 'environment', 'values': [
                    {'key': 'faultUrl', 'value': f'http://127.0.0.1:{args.port}', 'enabled': True},
                    {'key': 'faultService', 'value': args.service, 'enabled': True},
                    {'key': 'faultToken', 'value': create_token(1), 'type': 'secret', 'enabled': True}]}
                target = args.environment or Path(folder) / 'postman.environment.json'
                target.write_text(json.dumps(environment, indent=2), encoding='utf-8')
                print(f'Christophe ElChabab | {args.service} | controlled HTTP {args.status}', flush=True)
                print(f'Private Postman environment: {target}', flush=True)
                print('500: missing service table; 503: inaccessible database directory. Only the disposable database is affected.', flush=True)
                yield

        module.app.router.lifespan_context = lifespan
        uvicorn.run(module.app, host='127.0.0.1', port=args.port)


if __name__ == '__main__':
    main()
