from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List
from app.database import get_db
from app import models, schemas, auth
from app.utils.audit import log_action

router = APIRouter(prefix="/api/users", tags=["Users"])
require_admin = auth.require_role("admin")


@router.get("/", response_model=List[schemas.UserOut])
async def list_users(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_admin)
):
    return db.query(models.User).order_by(models.User.id).all()


@router.post("/", response_model=schemas.UserOut, status_code=201)
async def create_user(
    data: schemas.UserCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_admin)
):
    if db.query(models.User).filter(models.User.username == data.username).first():
        raise HTTPException(400, "Пользователь с таким логином уже существует")
    if data.role not in ("admin", "analyst", "viewer"):
        raise HTTPException(400, "Недопустимая роль")

    user = models.User(
        username=data.username,
        full_name=data.full_name,
        email=data.email,
        hashed_password=auth.hash_password(data.password),
        role=data.role,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    log_action(db, "CREATE_USER", user_id=current_user.id, entity="users",
               entity_id=user.id, detail=f"Создан пользователь: {user.username} ({user.role})")
    return user


@router.put("/{user_id}", response_model=schemas.UserOut)
async def update_user(
    user_id: int,
    data: schemas.UserUpdate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_admin)
):
    user = db.query(models.User).filter(models.User.id == user_id).first()
    if not user:
        raise HTTPException(404, "Пользователь не найден")

    if data.full_name is not None: user.full_name = data.full_name
    if data.email     is not None: user.email     = data.email
    if data.role      is not None: user.role      = data.role
    if data.is_active is not None: user.is_active = data.is_active
    if data.password  is not None: user.hashed_password = auth.hash_password(data.password)

    db.commit()
    db.refresh(user)
    log_action(db, "UPDATE_USER", user_id=current_user.id, entity="users",
               entity_id=user.id, detail=f"Изменён пользователь: {user.username}")
    return user


@router.delete("/{user_id}")
async def delete_user(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_admin)
):
    if user_id == current_user.id:
        raise HTTPException(400, "Нельзя удалить себя")
    user = db.query(models.User).filter(models.User.id == user_id).first()
    if not user:
        raise HTTPException(404, "Пользователь не найден")
    db.delete(user)
    db.commit()
    log_action(db, "DELETE_USER", user_id=current_user.id, entity="users",
               entity_id=user_id, detail=f"Удалён пользователь: {user.username}")
    return {"message": f"Пользователь {user.username} удалён"}
