from fastapi import FastAPI, Request, Depends
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from sqlalchemy import func
import os

from app.database import engine, get_db, Base
from app import models, auth
from app.routers import auth_router, users, customers, predictions, audit

Base.metadata.create_all(bind=engine)

db_seed = next(get_db())
auth.create_default_users(db_seed)
db_seed.close()

app = FastAPI(
    title="ChurnGuard API",
    description="Информационная система прогнозирования оттока клиентов банка",
    version="2.0.0",
)

app.include_router(auth_router.router)
app.include_router(users.router)
app.include_router(customers.router)
app.include_router(predictions.router)
app.include_router(audit.router)

os.makedirs("app/static", exist_ok=True)
app.mount("/static", StaticFiles(directory="app/static"), name="static")
templates = Jinja2Templates(directory="app/templates")


def _ctx(request: Request, db: Session, **extra):
    user = None
    token = request.cookies.get("access_token")
    if token:
        from app.auth import decode_token
        payload = decode_token(token)
        if payload:
            user = db.query(models.User).filter(
                models.User.username == payload.get("sub"),
                models.User.is_active == True
            ).first()
    return {"request": request, "current_user": user, **extra}


@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request, db: Session = Depends(get_db)):
    ctx = _ctx(request, db)
    if ctx["current_user"]:
        return RedirectResponse("/dashboard")
    return templates.TemplateResponse(request, "login.html", {})


@app.get("/logout")
async def logout_page():
    resp = RedirectResponse("/login")
    resp.delete_cookie("access_token")
    return resp


@app.get("/", response_class=HTMLResponse)
async def index(request: Request, db: Session = Depends(get_db)):
    return RedirectResponse("/dashboard")


@app.get("/dashboard", response_class=HTMLResponse)
async def dashboard(request: Request, db: Session = Depends(get_db)):
    ctx = _ctx(request, db)
    if not ctx["current_user"]:
        return RedirectResponse("/login")
    total   = db.query(models.Prediction).count()
    churned = db.query(models.Prediction).filter(models.Prediction.churn == 1).count()
    avg_p   = db.query(func.avg(models.Prediction.probability)).scalar() or 0
    high    = db.query(models.Prediction).filter(models.Prediction.risk_level == "ВЫСОКИЙ").count()
    mid     = db.query(models.Prediction).filter(models.Prediction.risk_level == "СРЕДНИЙ").count()
    low     = db.query(models.Prediction).filter(models.Prediction.risk_level == "НИЗКИЙ").count()
    recent  = db.query(models.Prediction).order_by(models.Prediction.created_at.desc()).limit(8).all()
    total_customers = db.query(models.Customer).count()
    ctx.update(total=total, churned=churned, stayed=total-churned,
               avg_prob=round(float(avg_p)*100,1),
               high=high, mid=mid, low=low, recent=recent,
               total_customers=total_customers)
    return templates.TemplateResponse(request, "dashboard.html", ctx)


@app.get("/predict", response_class=HTMLResponse)
async def predict_page(request: Request, db: Session = Depends(get_db)):
    ctx = _ctx(request, db)
    if not ctx["current_user"]:
        return RedirectResponse("/login")
    ctx["customer_list"] = db.query(models.Customer).filter(
        models.Customer.is_active == True).order_by(models.Customer.full_name).all()
    return templates.TemplateResponse(request, "predict.html", ctx)


@app.get("/customers", response_class=HTMLResponse)
async def customers_page(request: Request, db: Session = Depends(get_db)):
    ctx = _ctx(request, db)
    if not ctx["current_user"]:
        return RedirectResponse("/login")
    return templates.TemplateResponse(request, "customers.html", ctx)


@app.get("/history", response_class=HTMLResponse)
async def history_page(request: Request, db: Session = Depends(get_db)):
    ctx = _ctx(request, db)
    if not ctx["current_user"]:
        return RedirectResponse("/login")
    return templates.TemplateResponse(request, "history.html", ctx)


@app.get("/batch", response_class=HTMLResponse)
async def batch_page(request: Request, db: Session = Depends(get_db)):
    ctx = _ctx(request, db)
    if not ctx["current_user"]:
        return RedirectResponse("/login")
    return templates.TemplateResponse(request, "batch.html", ctx)


@app.get("/users-page", response_class=HTMLResponse)
async def users_page(request: Request, db: Session = Depends(get_db)):
    ctx = _ctx(request, db)
    if not ctx["current_user"] or ctx["current_user"].role != "admin":
        return RedirectResponse("/dashboard")
    return templates.TemplateResponse(request, "users.html", ctx)


@app.get("/audit-page", response_class=HTMLResponse)
async def audit_page_view(request: Request, db: Session = Depends(get_db)):
    ctx = _ctx(request, db)
    if not ctx["current_user"] or ctx["current_user"].role != "admin":
        return RedirectResponse("/dashboard")
    return templates.TemplateResponse(request, "audit.html", ctx)


# Models comparison page
from app.routers import models_router as models_route

app.include_router(models_route.router)


@app.get("/models-page", response_class=HTMLResponse)
async def models_page(request: Request, db: Session = Depends(get_db)):
    ctx = _ctx(request, db)
    if not ctx["current_user"]:
        return RedirectResponse("/login")
    return templates.TemplateResponse(request, "models.html", ctx)

# Retrain
from app.routers import retrain as retrain_router
app.include_router(retrain_router.router)

@app.get("/retrain", response_class=HTMLResponse)
async def retrain_page(request: Request, db: Session = Depends(get_db)):
    ctx = _ctx(request, db)
    if not ctx["current_user"]:
        return RedirectResponse("/login")
    if ctx["current_user"].role not in ["admin", "analyst"]:
        return RedirectResponse("/dashboard")
    return templates.TemplateResponse(request, "retrain.html", ctx)
