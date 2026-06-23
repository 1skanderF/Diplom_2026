from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import List, Optional
from app.database import get_db
from app import models, schemas, auth
from app.utils.audit import log_action

router = APIRouter(prefix="/api/customers", tags=["Customers"])
require_analyst = auth.require_role("admin", "analyst")


@router.get("/", response_model=List[schemas.CustomerOut])
async def list_customers(
    skip:      int = Query(0, ge=0),
    limit:     int = Query(100, ge=1, le=500),
    search:    Optional[str] = Query(None),
    geography: Optional[str] = Query(None),
    active:    Optional[bool] = Query(None),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    q = db.query(models.Customer)
    if search:
        q = q.filter(models.Customer.full_name.ilike(f"%{search}%"))
    if geography:
        q = q.filter(models.Customer.geography == geography)
    if active is not None:
        q = q.filter(models.Customer.is_active == active)

    customers = q.order_by(models.Customer.id.desc()).offset(skip).limit(limit).all()
    result = []
    for c in customers:
        preds = sorted(c.predictions, key=lambda x: x.created_at or 0, reverse=True)
        co = schemas.CustomerOut.model_validate(c)
        co.last_risk = preds[0].risk_level if preds else None
        co.last_probability = preds[0].probability if preds else None
        result.append(co)
    return result


@router.get("/{customer_id}", response_model=schemas.CustomerOut)
async def get_customer(
    customer_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    c = db.query(models.Customer).filter(models.Customer.id == customer_id).first()
    if not c:
        raise HTTPException(404, "Клиент не найден")
    preds = sorted(c.predictions, key=lambda x: x.created_at or 0, reverse=True)
    co = schemas.CustomerOut.model_validate(c)
    co.last_risk = preds[0].risk_level if preds else None
    co.last_probability = preds[0].probability if preds else None
    return co


@router.get("/{customer_id}/predictions", response_model=List[schemas.PredictionFull])
async def get_customer_predictions(
    customer_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    c = db.query(models.Customer).filter(models.Customer.id == customer_id).first()
    if not c:
        raise HTTPException(404, "Клиент не найден")
    preds = db.query(models.Prediction).filter(
        models.Prediction.customer_id == customer_id
    ).order_by(models.Prediction.created_at.desc()).all()
    result = []
    for p in preds:
        pf = schemas.PredictionFull.model_validate(p)
        pf.customer_name = c.full_name
        pf.analyst_name  = p.user.full_name if p.user else None
        result.append(pf)
    return result


@router.post("/", response_model=schemas.CustomerOut, status_code=201)
async def create_customer(
    data: schemas.CustomerCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_analyst)
):
    customer = models.Customer(**data.model_dump())
    db.add(customer)
    db.commit()
    db.refresh(customer)
    log_action(db, "CREATE_CUSTOMER", user_id=current_user.id, entity="customers",
               entity_id=customer.id, detail=f"Добавлен клиент: {customer.full_name}")
    co = schemas.CustomerOut.model_validate(customer)
    co.last_risk = None
    co.last_probability = None
    return co


@router.put("/{customer_id}", response_model=schemas.CustomerOut)
async def update_customer(
    customer_id: int,
    data: schemas.CustomerUpdate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_analyst)
):
    c = db.query(models.Customer).filter(models.Customer.id == customer_id).first()
    if not c:
        raise HTTPException(404, "Клиент не найден")
    for field, value in data.model_dump(exclude_none=True).items():
        setattr(c, field, value)
    db.commit()
    db.refresh(c)
    log_action(db, "UPDATE_CUSTOMER", user_id=current_user.id, entity="customers",
               entity_id=c.id, detail=f"Изменён клиент: {c.full_name}")
    preds = sorted(c.predictions, key=lambda x: x.created_at or 0, reverse=True)
    co = schemas.CustomerOut.model_validate(c)
    co.last_risk = preds[0].risk_level if preds else None
    co.last_probability = preds[0].probability if preds else None
    return co


@router.delete("/{customer_id}")
async def delete_customer(
    customer_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_analyst)
):
    c = db.query(models.Customer).filter(models.Customer.id == customer_id).first()
    if not c:
        raise HTTPException(404, "Клиент не найден")
    name = c.full_name
    db.delete(c)
    db.commit()
    log_action(db, "DELETE_CUSTOMER", user_id=current_user.id, entity="customers",
               entity_id=customer_id, detail=f"Удалён клиент: {name}")
    return {"message": f"Клиент {name} удалён"}
