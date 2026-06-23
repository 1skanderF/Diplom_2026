from sqlalchemy.orm import Session
from app import models
from typing import Optional

def log_action(db, action, user_id=None, entity=None, entity_id=None, detail=None, ip_address=None):
    db.add(models.AuditLog(user_id=user_id, action=action, entity=entity,
                           entity_id=entity_id, detail=detail, ip_address=ip_address))
    db.commit()
