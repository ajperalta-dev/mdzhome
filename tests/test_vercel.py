import json
from pathlib import Path
import signal
import tomllib
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from pydantic import SecretStr
from sqlalchemy.pool import NullPool

from app.config import Settings
from app.cancellation import ScrapeCancelled
from app.connectors.http import SourceHTTP


class VercelRuntimeTests(unittest.TestCase):
    def test_explicit_worker_and_migration_urls_preserve_tls(self):
        config = Settings(_env_file=None, database_url='postgres://user:dummy@pool.example/db?sslmode=require',
            worker_database_url='postgresql://user:dummy@direct.example/db?sslmode=require',
            migration_database_url='postgresql://admin:dummy@migration.example/db?sslmode=verify-full',
            admin_username='test', admin_password_hash='$argon2id$fixture', session_secret='x'*40,
            public_url='https://example.com')
        self.assertEqual(config.db_url, 'postgresql+psycopg://user:dummy@pool.example/db?sslmode=require')
        self.assertIn('@direct.example/', config.worker_db_url)
        self.assertTrue(config.migration_db_url.endswith('sslmode=verify-full'))
        from app.db import engine, worker_engine
        engine.cache_clear(); worker_engine.cache_clear()
        with patch('app.db.settings', return_value=config):
            web, worker = engine(), worker_engine()
            self.assertIsInstance(web.pool, NullPool)
            self.assertIsInstance(worker.pool, NullPool)
            self.assertNotEqual(web.url.host, worker.url.host)
            web.dispose(); worker.dispose()
        engine.cache_clear(); worker_engine.cache_clear()

    def test_http_shutdown_cancels_wait_and_closes_client_without_network(self):
        config = SimpleNamespace(scraper_user_agent='MDZHome/test',scraper_delay_seconds=2,
                                 rem_proxy_url=None,scraper_proxy_url=None)
        event = Event(); event.set()
        client = SourceHTTP('rem','https://realestatemendoza.com/',config,event)
        with patch.object(client.client, 'get') as get:
            with self.assertRaises(ScrapeCancelled):
                with client: pass
            get.assert_not_called()
        self.assertTrue(client.client.is_closed)

    def test_worker_does_not_take_new_jobs_after_stop_and_restores_signals(self):
        from app.worker import serve_worker
        event = Event()
        calls = []
        previous = signal.getsignal(signal.SIGTERM)
        def runner(**kwargs):
            calls.append(kwargs)
            signal.raise_signal(signal.SIGTERM)
            return 'interrupted'
        serve_worker(5, stop=event, runner=runner)
        self.assertTrue(event.is_set())
        self.assertEqual(len(calls),1)
        self.assertTrue(calls[0]['requested_only'])
        self.assertIs(signal.getsignal(signal.SIGTERM),previous)


class DeploymentFilesTests(unittest.TestCase):
    def test_vercel_and_docker_install_the_same_dependencies(self):
        root = Path(__file__).resolve().parents[1]
        if not (root/'pyproject.toml').exists():
            self.skipTest('Montar pyproject.toml para verificar dependencias de Vercel')
        project = tomllib.loads((root/'pyproject.toml').read_text())
        requirements = {line.strip() for line in (root/'requirements.txt').read_text().splitlines() if line.strip() and not line.startswith('#')}
        self.assertEqual(set(project['project']['dependencies']),requirements)
        self.assertEqual(project['tool']['vercel']['entrypoint'],'asgi:app')

    def test_vercel_points_to_short_cron_and_separate_docker_worker(self):
        root = Path(__file__).resolve().parents[1]
        if not (root/'vercel.json').exists():
            self.skipTest('Montar archivos de despliegue para validar el manifiesto')
        config = json.loads((root/'vercel.json').read_text())
        self.assertEqual(config['framework'],'fastapi')
        self.assertEqual(config['functions']['asgi.py']['maxDuration'],60)
        self.assertEqual(config['crons'],[{'path':'/api/cron/sync','schedule':'0 11 * * *'}])
        self.assertEqual(config['daemons']['scraper']['instances'],{'iad1':1})
        self.assertTrue((root/config['daemons']['scraper']['entrypoint']).exists())
