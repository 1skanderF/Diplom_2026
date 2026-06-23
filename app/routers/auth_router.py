from fastapi import APIRouter, Depends, HTTPException, status, Request, Response
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
from app.database import get_db
from app import models, schemas, auth
from app.utils.audit import log_action

router = APIRouter(prefix="/api/auth", tags=["Auth"])


@router.post("/token", response_model=schemas.Token)
async def login(
    request: Request,
    response: Response,
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db)
):
    user = auth.authenticate_user(db, form_data.username, form_data.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Неверный логин или пароль"
        )
    token = auth.create_access_token({"sub": user.username, "role": user.role})

    # Set cookie for browser sessions
    response.set_cookie(
        key="access_token",
        value=token,
        httponly=True,
        max_age=3600 * 8,
        samesite="lax"
    )

    log_action(db, "LOGIN", user_id=user.id, entity="users", entity_id=user.id,
               detail=f"Вход в систему: {user.username}",
               ip_address=request.client.host if request.client else None)

    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {"id": user.id, "username": user.username,
                 "full_name": user.full_name, "role": user.role}
    }


@router.post("/logout")
async def logout(response: Response, current_user: models.User = Depends(auth.get_current_user)):
    response.delete_cookie("access_token")
    return {"message": "Выход выполнен"}


@router.get("/me", response_model=schemas.UserOut)
async def get_me(current_user: models.User = Depends(auth.get_current_user)):
    return current_user
