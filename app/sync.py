import logging
from dataclasses import asdict
from threading import Event

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from .config import settings
from .connectors.http import SourceError
from .connectors.registry import CONNECTORS
from .db import worker_engine
from .cancellation import ScrapeCancelled
from .models import Listing, PriceHistory, SyncRequest, SyncRun, now
from .schemas import ListingData

log = logging.getLogger('mdz.sync')
SYNC_LOCK = 72102


def upsert_listings(db: Session, listings: list[ListingData]) -> tuple[int, int]:
    added = updated = 0
    for data in listings:
        values = data.model_dump()
        values['url'] = str(data.url)
        listing = db.scalar(select(Listing).where(Listing.source == data.source, Listing.external_id == data.external_id))
        if listing is None:
            listing = Listing(**values)
            db.add(listing)
            db.flush()
            added += 1
            db.add(PriceHistory(listing_id=listing.id, price=data.price, currency=data.currency))
        else:
            changed_price = listing.price != data.price or listing.currency != data.currency
            changed = any(getattr(listing, key) != value for key, value in values.items())
            if changed_price:
                db.add(PriceHistory(listing_id=listing.id, price=data.price, currency=data.currency))
            for key, value in values.items():
                setattr(listing, key, value)
            listing.last_seen_at = now()
            listing.status = 'activa'
            updated += int(changed)
    return added, updated


def run_sync(*, requested_only: bool = False, stop_event: Event | None = None) -> str:
    config = settings()
    if config.vercel_env in ('preview', 'development'):
        raise RuntimeError('El worker online sólo se ejecuta en Production, no en previews de Vercel.')
    db_engine = worker_engine()
    with db_engine.connect() as lock_connection:
        acquired = lock_connection.scalar(text('SELECT pg_try_advisory_lock(:key)'), {'key': SYNC_LOCK})
        lock_connection.commit()
        if not acquired:
            return 'busy'
        try:
            with Session(db_engine, expire_on_commit=False) as db:
                # Si tenemos el lock, ningún otro sync está vivo. Recuperar corridas interrumpidas.
                for stale in db.scalars(select(SyncRun).where(SyncRun.status == 'running')):
                    stale.status, stale.finished_at = 'interrupted', now()
                for stale in db.scalars(select(SyncRequest).where(SyncRequest.status == 'running')):
                    stale.status = 'interrupted'
                request = db.scalar(select(SyncRequest).where(SyncRequest.status == 'queued').order_by(SyncRequest.requested_at).limit(1)) if requested_only else None
                if requested_only and request is None:
                    db.commit()
                    return 'idle'
                if request:
                    request.status = 'running'
                run = SyncRun(request_id=request.id if request else None)
                db.add(run)
                db.commit()
                run_id = run.id
            results = []
            for name in config.enabled_sources.split(','):
                connector = CONNECTORS[name](config)
                connector.stop_event = stop_event
                try:
                    if stop_event is not None and stop_event.is_set():
                        raise ScrapeCancelled()
                    listings = connector.fetch_listings()
                    with Session(db_engine) as db:
                        added, updated = upsert_listings(db, listings)
                        db.commit()
                    result = {'source': name, **asdict(connector.report), 'new': added, 'updated': updated, 'inactive': 0}
                except ScrapeCancelled:
                    with Session(db_engine) as db:
                        run = db.get(SyncRun, run_id)
                        run.status, run.finished_at = 'interrupted', now()
                        if run.request_id:
                            db.get(SyncRequest, run.request_id).status = 'queued'
                        db.commit()
                    log.info('sync_interrupted: pedido preservado para otro worker')
                    return 'interrupted'
                except Exception as exc:
                    error = str(exc) if isinstance(exc, SourceError) else 'Error interno de la fuente; revisar implementación o base de datos'
                    result = {'source': name, 'complete': False, 'pages': connector.report.pages,
                              'found': 0, 'new': 0, 'updated': 0, 'inactive': 0, 'skipped': 0, 'errors': [error]}
                results.append(result)
                log.info('source_result %s', result)
                # Persistir el progreso aunque la siguiente fuente se interrumpa.
                with Session(db_engine) as db:
                    run = db.get(SyncRun, run_id)
                    run.results = list(results)
                    db.commit()
            status = 'complete' if all(r['complete'] for r in results) else 'partial' if any(r['found'] for r in results) else 'failed'
            with Session(db_engine) as db:
                run = db.get(SyncRun, run_id)
                run.status, run.finished_at = status, now()
                if run.request_id:
                    db.get(SyncRequest, run.request_id).status = status
                db.commit()
            return status
        finally:
            lock_connection.execute(text('SELECT pg_advisory_unlock(:key)'), {'key': SYNC_LOCK})
            lock_connection.commit()
