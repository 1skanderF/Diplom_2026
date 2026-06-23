from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from typing import List, Optional
from app.database import get_db
from app import models, schemas, auth

router = APIRouter(prefix="/api/audit", tags=["Audit"])
require_admin = auth.require_role("admin")


@router.get("/", response_model=List[schemas.AuditOut])
async def list_audit(
    skip:   int = Query(0, ge=0),
    limit:  int = Query(100, ge=1, le=500),
    action: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_admin)
):
    q = db.query(models.AuditLog)
    if action:
        q = q.filter(models.AuditLog.action == action.upper())
    logs = q.order_by(models.AuditLog.created_at.desc()).offset(skip).limit(limit).all()
    result = []
    for log in logs:
        ao = schemas.AuditOut.model_validate(log)
        ao.username = log.user.username if log.user else "система"
        result.append(ao)
    return result
