"""Inspeção local de filas e disco. Nunca exibe nomes ou caminhos dos arquivos."""
import argparse
import json
from datetime import datetime, timedelta, timezone
from shutil import disk_usage

from sqlalchemy import func, select

from app.config import settings
from app.db.models import ClinicalTest, PendingJob, PhysicalEvolution
from app.db.session import SessionLocal


def inspect_queue(db):
    now = datetime.now(timezone.utc)
    summary = {}
    for name, condition in {
        "waiting": PendingJob.available_at.is_not(None),
        "failed": PendingJob.available_at.is_(None),
        "late": PendingJob.available_at < now - timedelta(minutes=10),
        "deletes_retrying": (PendingJob.kind == "delete") & (PendingJob.attempts >= 3),
    }.items():
        summary[name] = db.scalar(select(func.count()).select_from(PendingJob).where(condition))
    summary["failed_ids"] = list(db.scalars(select(PendingJob.id).where(
        PendingJob.available_at.is_(None)).order_by(PendingJob.id).limit(50)))
    stats = disk_usage(settings.UPLOAD_DIR if settings.STORAGE_BACKEND == "local" else ".")
    summary["disk_free_pct"] = round(100 * stats.free / stats.total, 1)
    summary["alert"] = bool(summary["failed"] or summary["late"] or
                            summary["deletes_retrying"] or summary["disk_free_pct"] < 10)
    return summary


def requeue(db, job_id):
    job = db.get(PendingJob, job_id, with_for_update=True)
    if job is None or job.available_at is not None or job.kind not in ("clinical", "photo"):
        raise ValueError("tarefa encerrada ou ainda em andamento")
    model = ClinicalTest if job.kind == "clinical" else PhysicalEvolution
    record = db.get(model, int(job.target), with_for_update=True)
    if record is None:
        db.delete(job)
    elif job.kind == "clinical":
        if record.is_validated or (record.extracted_data or {}).get("status") != "failed":
            raise ValueError("exame já revisado ou em processamento")
        record.extracted_data = {**record.extracted_data, "status": "pending"}
    else:
        if (record.ai_analysis or {}).get("status") != "failed":
            raise ValueError("foto já analisada ou em processamento")
        record.ai_analysis = {"status": "pending"}
    job.available_at = datetime.now(timezone.utc)
    job.attempts = 0
    db.commit()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--retry", type=int, help="ID de uma análise que esgotou as tentativas")
    args = parser.parse_args()
    with SessionLocal() as db:
        if args.retry is not None:
            requeue(db, args.retry)
        state = inspect_queue(db)
        print(json.dumps(state))
        return 1 if state["alert"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
