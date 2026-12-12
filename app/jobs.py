from sqlalchemy import select, text
from sqlalchemy.orm import Session

from .models import SyncRequest


def enqueue_sync(db: Session) -> dict[str, str]:
    """Misma cola para el cron y la UI; repetidos concurrentes reutilizan pedido."""
    db.execute(text('SELECT pg_advisory_xact_lock(72103)'))
    pending = db.scalar(select(SyncRequest).where(SyncRequest.status.in_(['queued', 'running'])).limit(1))
    if pending is None:
        pending = SyncRequest()
        db.add(pending)
        db.flush()
    result = {'id': pending.id, 'status': pending.status}
    db.commit()
    return result
