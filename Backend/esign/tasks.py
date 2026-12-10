"""Celery mirror of the in-process e-sign expiry sweep (T2)."""
from celery import shared_task


@shared_task(name='esign.sweep_expired', ignore_result=True)
def sweep_expired():
    """Beat path for `provider.expire_stale`; the in-process scheduler
    runs the same function where no Celery worker exists."""
    from .provider import expire_stale
    return expire_stale()
