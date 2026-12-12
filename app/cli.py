import argparse
from getpass import getpass
import logging
import os
import time
import secrets

from .config import settings


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=['web', 'worker', 'sync', 'hash-password', 'migrate', 'secret'])
    parser.add_argument('--migrate', action='store_true', help='Aplicar migraciones antes de iniciar el worker')
    args = parser.parse_args()
    if args.migrate and args.command != 'worker':
        parser.error('--migrate sólo se admite con worker')
    if args.command == 'secret':
        print(secrets.token_urlsafe(48))
        return
    if args.command == 'hash-password':
        from .auth import hasher
        password = getpass('Contraseña (mínimo 12 caracteres): ')
        if len(password) < 12 or password != getpass('Repetí la contraseña: '):
            parser.error('Se necesitan 12 caracteres y confirmación idéntica')
        print(hasher.hash(password))
        return
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(name)s %(message)s')
    logging.getLogger('httpx').setLevel(logging.WARNING)
    config = settings()
    if args.command == 'migrate' or args.migrate:
        if config.vercel_env in ('preview', 'development'):
            parser.error('Migración automática deshabilitada en previews de Vercel')
        from alembic import command
        from alembic.config import Config
        command.upgrade(Config('alembic.ini'), 'head')
        if args.command == 'migrate':
            return
    if args.command == 'web':
        import uvicorn
        uvicorn.run('app.main:create_app', factory=True, host='0.0.0.0', port=int(os.getenv('PORT', '8000')),
                    proxy_headers=True, forwarded_allow_ips=os.getenv('FORWARDED_ALLOW_IPS', '127.0.0.1'))
    else:
        from .sync import run_sync
        if args.command == 'sync':
            status = run_sync()
            print(status)
            raise SystemExit(0 if status == 'complete' else 2 if status in ('partial', 'busy') else 1)
        if config.vercel_env in ('preview', 'development'):
            parser.error('Worker deshabilitado en previews de Vercel')
        from .worker import serve_worker
        serve_worker(config.worker_poll_seconds)


if __name__ == '__main__':
    main()
