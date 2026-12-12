"""Integración real. Usa esquema aislado; nunca trunca tablas de la aplicación."""
from pathlib import Path
import os
import secrets
import subprocess
import sys
import unittest
from unittest.mock import patch

from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session


@unittest.skipUnless(os.getenv('TEST_DATABASE_URL'), 'Configurar TEST_DATABASE_URL para pruebas PostgreSQL')
class PostgresTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema = 'mdz_test_' + secrets.token_hex(6)
        cls.admin_engine = create_engine(os.environ['TEST_DATABASE_URL'])
        with cls.admin_engine.begin() as conn:
            conn.execute(text(f'CREATE SCHEMA {cls.schema}'))
        url = make_url(os.environ['TEST_DATABASE_URL']).update_query_dict({'options': f'-csearch_path={cls.schema}'})
        cls.password = secrets.token_urlsafe(20)
        cls.cron_secret = secrets.token_urlsafe(40)
        cls.env_patch = patch.dict(os.environ, {
            'DATABASE_URL': url.render_as_string(hide_password=False),
            'WORKER_DATABASE_URL': url.render_as_string(hide_password=False),
            'MIGRATION_DATABASE_URL': url.render_as_string(hide_password=False),
            'CRON_SECRET': cls.cron_secret, 'VERCEL_ENV': 'production', 'ADMIN_USERNAME': 'prueba',
            'ADMIN_PASSWORD_HASH': PasswordHasher().hash(cls.password), 'SESSION_SECRET': secrets.token_urlsafe(40),
            'PUBLIC_URL': 'http://testserver', 'ENVIRONMENT': 'test', 'ENABLED_SOURCES': 'rem,calle'})
        cls.env_patch.start()
        from app.config import settings
        from app.db import engine, worker_engine
        settings.cache_clear()
        engine.cache_clear()
        worker_engine.cache_clear()
        subprocess.run([sys.executable, '-m', 'alembic', 'upgrade', 'head'], check=True)
        cls.db_engine = engine()
        from app.main import create_app
        cls.client = TestClient(create_app(), headers={'Origin': 'http://testserver'})

    @classmethod
    def tearDownClass(cls):
        cls.client.close()
        cls.db_engine.dispose()
        from app.db import worker_engine
        worker_engine().dispose()
        worker_engine.cache_clear()
        with cls.admin_engine.begin() as conn:
            conn.execute(text(f'DROP SCHEMA {cls.schema} CASCADE'))
        cls.admin_engine.dispose()
        cls.env_patch.stop()
        from app.config import settings
        from app.db import engine
        settings.cache_clear()
        engine.cache_clear()

    def setUp(self):
        from app.db import Base
        with self.db_engine.begin() as conn:
            for table in reversed(Base.metadata.sorted_tables):
                conn.execute(table.delete())
        self.client.cookies.clear()

    def login(self):
        response = self.client.post('/api/auth/login', json={'username': 'prueba', 'password': self.password})
        self.assertEqual(response.status_code, 200)
        return response.json()['csrf_token']

    def test_private_access_csrf_revocation_and_origin(self):
        self.assertEqual(self.client.get('/api/listings').status_code, 401)
        self.assertEqual(self.client.get('/api/runs').status_code, 401)
        csrf = self.login()
        self.assertEqual(self.client.post('/api/sync').status_code, 403)
        self.assertEqual(self.client.post('/api/sync', headers={'X-CSRF-Token': csrf, 'Origin': 'https://malicioso.example'}).status_code, 403)
        response = self.client.post('/api/sync', headers={'X-CSRF-Token': csrf})
        self.assertEqual(response.status_code, 202)
        self.assertEqual(self.client.post('/api/sync', headers={'X-CSRF-Token': csrf}).json()['id'], response.json()['id'])
        old_cookie = self.client.cookies.get('mdz_session')
        self.assertEqual(self.client.post('/api/auth/logout', headers={'X-CSRF-Token': csrf}).status_code, 200)
        self.client.cookies.set('mdz_session', old_cookie)
        self.assertEqual(self.client.get('/api/auth/me').status_code, 401)

    def test_login_rate_limit(self):
        for _ in range(10):
            self.assertEqual(self.client.post('/api/auth/login', json={'username':'prueba','password':'incorrecta'}).status_code, 401)
        self.assertEqual(self.client.post('/api/auth/login', json={'username':'prueba','password':self.password}).status_code, 429)

    def test_ingestion_idempotence_price_history_and_combined_filters(self):
        from app.connectors.parsers import parse_rem, parse_calle
        from app.models import Listing, PriceHistory
        from app.sync import upsert_listings
        fixtures = Path(__file__).parent / 'fixtures'
        rem = parse_rem((fixtures/'rem.html').read_text(encoding='utf-8'), 'https://realestatemendoza.com/ficha.php?prp_id=507&usr_id=115744')
        calle = parse_calle((fixtures/'calle.html').read_text(encoding='utf-8'), 'https://www.callepropiedades.com.ar/propiedad/234368_prueba/')
        with Session(self.db_engine) as db:
            self.assertEqual(upsert_listings(db,[rem,calle]),(2,0)); db.commit()
            self.assertEqual(upsert_listings(db,[rem,calle]),(0,0)); db.commit()
            first_seen = db.scalar(select(Listing).where(Listing.source=='rem')).first_seen_at
            self.assertEqual(db.scalar(select(func.count()).select_from(PriceHistory)), 2)
            rem.price = rem.price - 5000
            self.assertEqual(upsert_listings(db,[rem]),(0,1)); db.commit()
            self.assertEqual(db.scalar(select(func.count()).select_from(PriceHistory)), 3)
            self.assertEqual(db.scalar(select(Listing).where(Listing.source=='rem')).first_seen_at, first_seen)
        self.login()
        response = self.client.get('/api/listings?currency=USD&min_price=40000&max_price=60000&municipality=Godoy+Cruz&municipality=Capital&min_bedrooms=1&min_area=30&sort=price_asc')
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.json()['total'],1)
        self.assertEqual(response.json()['items'][0]['price'],'45000.00')
        self.assertEqual(self.client.get('/api/listings?min_price=1').status_code,422)

    def test_source_failure_does_not_prevent_other_source_and_queue_finishes(self):
        from app.connectors.parsers import parse_calle
        from app.connectors.base import FetchReport
        from app.connectors.http import SourceError
        from app.sync import run_sync, SYNC_LOCK
        fixtures = Path(__file__).parent / 'fixtures'
        listing = parse_calle((fixtures/'calle.html').read_text(encoding='utf-8'),'https://www.callepropiedades.com.ar/propiedad/234368_prueba/')
        class Bad:
            def __init__(self, config): self.report = FetchReport()
            def fetch_listings(self): raise SourceError('HTTP 403')
        class Good(Bad):
            def fetch_listings(self): self.report.found = 1; return [listing]
        csrf = self.login()
        self.client.post('/api/sync',headers={'X-CSRF-Token':csrf})
        with self.db_engine.connect() as connection:
            connection.execute(text('SELECT pg_advisory_lock(:key)'),{'key':SYNC_LOCK})
            connection.commit()
            self.assertEqual(run_sync(requested_only=True),'busy')
            connection.execute(text('SELECT pg_advisory_unlock(:key)'),{'key':SYNC_LOCK}); connection.commit()
        with patch('app.sync.CONNECTORS',{'rem':Bad,'calle':Good}):
            self.assertEqual(run_sync(requested_only=True),'partial')
        self.assertEqual(self.client.get('/api/listings?currency=USD').json()['total'],1)
        runs = self.client.get('/api/runs').json()
        self.assertEqual(runs['pending'],[])
        self.assertEqual(runs['runs'][0]['results'][0]['errors'],['HTTP 403'])
        self.assertEqual(runs['runs'][0]['results'][1]['new'],1)

    def test_schema_matches_migration_and_production_rejects_http(self):
        from alembic.autogenerate import compare_metadata
        from alembic.migration import MigrationContext
        from app.db import Base
        with self.db_engine.connect() as conn:
            self.assertEqual(compare_metadata(MigrationContext.configure(conn),Base.metadata),[])
        from app.config import settings
        from app.main import create_app
        with patch.dict(os.environ,{'ENVIRONMENT':'production','PUBLIC_URL':'https://testserver'}):
            settings.cache_clear()
            with TestClient(create_app()) as production:
                self.assertEqual(production.get('/api/auth/me').status_code,400)
            with TestClient(create_app(),base_url='https://testserver') as production:
                response = production.post('/api/auth/login',json={'username':'prueba','password':self.password},headers={'Origin':'https://testserver'})
                self.assertEqual(response.status_code,200)
                self.assertIn('Secure',response.headers['set-cookie'])
                self.assertIn('HttpOnly',response.headers['set-cookie'])
        settings.cache_clear()

    def test_cron_auth_only_enqueues_and_reuses_manual_request(self):
        from app.models import SyncRequest, SyncRun, Listing
        self.assertEqual(self.client.get('/api/cron/sync').status_code, 401)
        self.assertEqual(self.client.get('/api/cron/sync', headers={'Authorization':'Bearer incorrecto'}).status_code, 401)
        headers = {'Authorization': f'Bearer {self.cron_secret}'}
        response = self.client.get('/api/cron/sync', headers=headers)
        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.headers['Cache-Control'], 'no-store')
        self.assertEqual(self.client.get('/api/cron/sync', headers=headers).json()['id'], response.json()['id'])
        csrf = self.login()
        self.assertEqual(self.client.post('/api/sync', headers={'X-CSRF-Token':csrf}).json()['id'], response.json()['id'])
        with Session(self.db_engine) as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(SyncRequest)), 1)
            self.assertEqual(db.scalar(select(func.count()).select_from(SyncRun)), 0)
            self.assertEqual(db.scalar(select(func.count()).select_from(Listing)), 0)

    def test_cron_disabled_without_secret_and_in_vercel_preview(self):
        from app.config import settings
        from app.main import create_app
        for update in [{'cron_secret':None}, {'vercel_env':'preview'}]:
            config = settings().model_copy(update=update)
            with patch('app.main.settings', return_value=config), TestClient(create_app()) as client:
                self.assertEqual(client.get('/api/cron/sync', headers={'Authorization':f'Bearer {self.cron_secret}'}).status_code, 503)

    def test_graceful_interruption_requeues_and_releases_global_lock(self):
        from app.cancellation import ScrapeCancelled
        from app.connectors.base import FetchReport
        from app.models import SyncRequest, SyncRun
        from app.sync import run_sync, SYNC_LOCK
        class Cancelled:
            def __init__(self, config): self.report = FetchReport()
            def fetch_listings(self): raise ScrapeCancelled()
        csrf = self.login()
        request_id = self.client.post('/api/sync', headers={'X-CSRF-Token':csrf}).json()['id']
        with patch('app.sync.CONNECTORS', {'rem':Cancelled, 'calle':Cancelled}):
            self.assertEqual(run_sync(requested_only=True), 'interrupted')
        with Session(self.db_engine) as db:
            self.assertEqual(db.get(SyncRequest, request_id).status, 'queued')
            self.assertEqual(db.scalar(select(SyncRun)).status, 'interrupted')
        with self.db_engine.connect() as conn:
            self.assertTrue(conn.scalar(text('SELECT pg_try_advisory_lock(:key)'), {'key':SYNC_LOCK}))
            conn.execute(text('SELECT pg_advisory_unlock(:key)'), {'key':SYNC_LOCK}); conn.commit()

    def test_preview_cannot_start_a_scrape(self):
        from app.config import settings
        from app.main import create_app
        csrf = self.login()
        config = settings().model_copy(update={'vercel_env':'preview'})
        with patch('app.main.settings', return_value=config), TestClient(create_app(), headers={'Origin':'http://testserver'}) as client:
            client.cookies.update(self.client.cookies)
            self.assertEqual(client.post('/api/sync', headers={'X-CSRF-Token':csrf}).status_code, 503)
