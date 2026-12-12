from pathlib import Path
import hmac

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from .auth import COOKIE_NAME, authenticate, require_session
from .config import settings
from .connectors.common import MUNICIPALITIES
from .db import get_db
from .filters import Filters, filtered_query
from .models import Listing, LoginSession, SyncRequest, SyncRun
from .jobs import enqueue_sync
from .schemas import ListingOut, LoginInput


def create_app() -> FastAPI:
    config = settings()
    api = FastAPI(title='MDZ Home', docs_url=None, redoc_url=None, openapi_url=None)

    @api.middleware('http')
    async def security(request: Request, call_next):
        if config.environment == 'production' and request.url.scheme != 'https' and request.url.path != '/healthz':
            return JSONResponse({'detail': 'Se requiere HTTPS.'}, status_code=400)
        if request.url.path.startswith('/api/') and request.method not in ('GET', 'HEAD', 'OPTIONS'):
            if request.headers.get('origin', '').rstrip('/') != config.public_url.rstrip('/'):
                return JSONResponse({'detail': 'Origen no permitido.'}, status_code=403)
        response = await call_next(request)
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['Referrer-Policy'] = 'no-referrer'
        response.headers['Content-Security-Policy'] = "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' https: data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
        if request.url.path.startswith('/api/'):
            response.headers['Cache-Control'] = 'no-store'
        if config.environment == 'production':
            response.headers['Strict-Transport-Security'] = 'max-age=31536000'
        return response

    @api.get('/healthz')
    def health(db: Session = Depends(get_db)):
        try:
            db.execute(text('SELECT 1'))
        except Exception:
            return JSONResponse({'status': 'unavailable'}, status_code=503)
        return {'status': 'ok'}

    @api.post('/api/auth/login')
    def login(body: LoginInput, response: Response, db: Session = Depends(get_db)):
        token, session = authenticate(body.username, body.password, db)
        response.set_cookie(COOKIE_NAME, token, max_age=config.session_hours * 3600,
                            secure=config.environment == 'production', httponly=True, samesite='strict', path='/')
        return {'username': config.admin_username, 'csrf_token': session.csrf_token}

    @api.get('/api/auth/me')
    def me(session: LoginSession = Depends(require_session)):
        return {'username': config.admin_username, 'csrf_token': session.csrf_token}

    @api.post('/api/auth/logout')
    def logout(response: Response, session: LoginSession = Depends(require_session), db: Session = Depends(get_db)):
        db.delete(session)
        db.commit()
        response.delete_cookie(COOKIE_NAME, path='/', secure=config.environment == 'production', httponly=True, samesite='strict')
        return {'ok': True}

    @api.get('/api/options', dependencies=[Depends(require_session)])
    def options():
        return {'municipalities': MUNICIPALITIES, 'sources': config.enabled_sources.split(','), 'collection_operation': 'venta'}

    @api.get('/api/listings', dependencies=[Depends(require_session)])
    def listings(request: Request, db: Session = Depends(get_db)):
        values = dict(request.query_params)
        values['municipality'] = request.query_params.getlist('municipality')
        try:
            filters = Filters.model_validate(values)
        except ValidationError as exc:
            raise HTTPException(422, '; '.join(error['msg'] for error in exc.errors())) from None
        query = filtered_query(filters)
        total = db.scalar(select(func.count()).select_from(query.order_by(None).subquery()))
        rows = db.scalars(query.offset((filters.page - 1) * filters.page_size).limit(filters.page_size)).all()
        return {'items': [ListingOut.model_validate(row).model_dump(mode='json') for row in rows],
                'total': total, 'page': filters.page, 'page_size': filters.page_size}

    @api.get('/api/listings/{listing_id}', dependencies=[Depends(require_session)])
    def detail(listing_id: str, db: Session = Depends(get_db)):
        row = db.get(Listing, listing_id)
        if row is None:
            raise HTTPException(404, 'Publicación no encontrada.')
        return ListingOut.model_validate(row)

    @api.post('/api/sync', status_code=202, dependencies=[Depends(require_session)])
    def sync(db: Session = Depends(get_db)):
        if config.vercel_env in ('preview', 'development'):
            raise HTTPException(503, 'Scraping deshabilitado en previews de Vercel.')
        return enqueue_sync(db)

    @api.get('/api/cron/sync', status_code=202)
    def cron(request: Request, db: Session = Depends(get_db)):
        if config.cron_secret is None or config.vercel_env in ('preview', 'development'):
            raise HTTPException(503, 'Cron no habilitado en este entorno.')
        expected = f'Bearer {config.cron_secret.get_secret_value()}'.encode()
        if not hmac.compare_digest(request.headers.get('Authorization', '').encode(), expected):
            raise HTTPException(401, 'Autorización de cron inválida.')
        # Nunca ejecutar scrapers ni iniciar tareas en memoria dentro de la función.
        return enqueue_sync(db)

    @api.get('/api/runs', dependencies=[Depends(require_session)])
    def runs(db: Session = Depends(get_db)):
        recent = db.scalars(select(SyncRun).order_by(SyncRun.started_at.desc()).limit(10)).all()
        pending = db.scalars(select(SyncRequest).where(SyncRequest.status.in_(['queued', 'running']))).all()
        return {'runs': [{'id': r.id, 'started_at': r.started_at, 'finished_at': r.finished_at, 'status': r.status, 'results': r.results} for r in recent],
                'pending': [{'id': r.id, 'status': r.status, 'requested_at': r.requested_at} for r in pending]}

    static = Path(__file__).parent / 'static'
    if (static / 'assets').exists():
        api.mount('/assets', StaticFiles(directory=static / 'assets'), name='assets')

    @api.get('/')
    def index():
        if not (static / 'index.html').exists():
            return JSONResponse({'detail': 'Compilá el frontend o usá Vite en desarrollo.'}, status_code=503)
        return FileResponse(static / 'index.html', headers={'Cache-Control': 'no-cache'})

    return api
