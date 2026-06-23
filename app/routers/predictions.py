from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from sqlalchemy import func
from typing import List, Optional
import csv, io
from app.database import get_db
from app import models, schemas, auth
from app.ml import predictor
from app.utils.audit import log_action
from app.utils.export import predictions_to_csv, predictions_to_xlsx

router = APIRouter(prefix="/api/predictions", tags=["Predictions"])
require_analyst = auth.require_role("admin", "analyst")


def _save_prediction(db, data: dict, user_id: int, customer_id: Optional[int], notes: Optional[str]) -> models.Prediction:
    result = predictor.predict(data)
    customer = db.query(models.Customer).filter(models.Customer.id == customer_id).first() if customer_id else None

    record = models.Prediction(
        customer_id      = customer_id,
        user_id          = user_id,
        credit_score     = data["CreditScore"],
        geography        = data["Geography"],
        gender           = data["Gender"],
        age              = data["Age"],
        tenure           = data["Tenure"],
        balance          = data["Balance"],
        num_of_products  = data["NumOfProducts"],
        has_cr_card      = bool(data["HasCrCard"]),
        is_active_member = bool(data["IsActiveMember"]),
        estimated_salary = data["EstimatedSalary"],
        probability      = result["probability"],
        churn            = result["churn"],
        risk_level       = result["risk_level"],
        decision         = result["decision"],
        notes            = notes,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


@router.post("/", response_model=schemas.PredictionOut, status_code=201)
async def predict_churn(
    req: schemas.PredictRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_analyst)
):
    data = req.model_dump(exclude={"customer_id", "notes"})
    # normalize keys
    data = {k: v for k, v in data.items()}
    record = _save_prediction(db, data, current_user.id, req.customer_id, req.notes)

    log_action(db, "PREDICT", user_id=current_user.id, entity="predictions",
               entity_id=record.id,
               detail=f"Вероятность: {record.probability:.2%} | Риск: {record.risk_level}",
               ip_address=request.client.host if request.client else None)

    from app.ml.predictor import get_recommendations
    raw = req.model_dump(exclude={'customer_id', 'notes'})
    # Convert schema keys to predictor keys
    key_map = {
        'credit_score': 'CreditScore', 'geography': 'Geography',
        'gender': 'Gender', 'age': 'Age', 'tenure': 'Tenure',
        'balance': 'Balance', 'num_of_products': 'NumOfProducts',
        'has_cr_card': 'HasCrCard', 'is_active_member': 'IsActiveMember',
        'estimated_salary': 'EstimatedSalary',
    }
    data_for_recs = {key_map.get(k, k): v for k, v in raw.items()}
    recs = get_recommendations(data_for_recs, record.probability)
    resp = {c.name: getattr(record, c.name) for c in record.__table__.columns}
    resp['recommendations'] = recs
    return resp


@router.post("/batch", response_model=schemas.BatchResult)
async def batch_predict(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_analyst)
):
    """
    Пакетное предсказание из CSV.
    Колонки CSV: full_name,CreditScore,Geography,Gender,Age,Tenure,Balance,
                 NumOfProducts,HasCrCard,IsActiveMember,EstimatedSalary
    """
    if not file.filename.endswith(".csv"):
        raise HTTPException(400, "Только CSV файлы")

    content = await file.read()
    try:
        text = content.decode("utf-8-sig")
    except Exception:
        text = content.decode("latin-1")

    reader = csv.DictReader(io.StringIO(text))
    required = {"CreditScore","Geography","Gender","Age","Tenure",
                "Balance","NumOfProducts","HasCrCard","IsActiveMember","EstimatedSalary"}

    results, failed, saved = [], 0, 0
    for i, row in enumerate(reader):
        try:
            if not required.issubset(row.keys()):
                raise ValueError(f"Отсутствуют колонки: {required - set(row.keys())}")

            # Find or create customer
            customer = None
            if row.get("full_name"):
                customer = db.query(models.Customer).filter(
                    models.Customer.full_name == row["full_name"]
                ).first()
                if not customer:
                    customer = models.Customer(
                        full_name        = row["full_name"],
                        credit_score     = int(row["CreditScore"]),
                        geography        = row["Geography"],
                        gender           = row["Gender"],
                        age              = int(row["Age"]),
                        tenure           = int(row["Tenure"]),
                        balance          = float(row["Balance"]),
                        num_of_products  = int(row["NumOfProducts"]),
                        has_cr_card      = row["HasCrCard"] in ("1","True","true","yes","да"),
                        is_active_member = row["IsActiveMember"] in ("1","True","true","yes","да"),
                        estimated_salary = float(row["EstimatedSalary"]),
                    )
                    db.add(customer)
                    db.commit()
                    db.refresh(customer)

            data = {
                "CreditScore":     int(row["CreditScore"]),
                "Geography":       row["Geography"],
                "Gender":          row["Gender"],
                "Age":             int(row["Age"]),
                "Tenure":          int(row["Tenure"]),
                "Balance":         float(row["Balance"]),
                "NumOfProducts":   int(row["NumOfProducts"]),
                "HasCrCard":       int(row["HasCrCard"] in ("1","True","true","yes","да")),
                "IsActiveMember":  int(row["IsActiveMember"] in ("1","True","true","yes","да")),
                "EstimatedSalary": float(row["EstimatedSalary"]),
            }
            record = _save_prediction(db, data, current_user.id,
                                      customer.id if customer else None, None)
            results.append({
                "row": i + 1,
                "name": row.get("full_name", "—"),
                "probability": record.probability,
                "risk_level": record.risk_level,
                "churn": record.churn,
                "status": "ok"
            })
            saved += 1
        except Exception as e:
            failed += 1
            results.append({"row": i + 1, "name": row.get("full_name","—"),
                            "status": "error", "error": str(e)})

    log_action(db, "BATCH_PREDICT", user_id=current_user.id, entity="predictions",
               detail=f"Пакет: {saved} успешно, {failed} ошибок из {file.filename}")
    return {"total": saved + failed, "saved": saved, "failed": failed, "results": results}


@router.get("/", response_model=List[schemas.PredictionFull])
async def list_predictions(
    skip:       int = Query(0, ge=0),
    limit:      int = Query(100, ge=1, le=500),
    risk_level: Optional[str] = Query(None),
    churn_only: bool = Query(False),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    q = db.query(models.Prediction)
    if risk_level:
        q = q.filter(models.Prediction.risk_level == risk_level.upper())
    if churn_only:
        q = q.filter(models.Prediction.churn == 1)
    preds = q.order_by(models.Prediction.created_at.desc()).offset(skip).limit(limit).all()

    result = []
    for p in preds:
        pf = schemas.PredictionFull.model_validate(p)
        pf.customer_name = p.customer.full_name if p.customer else None
        pf.analyst_name  = p.user.full_name if p.user else None
        result.append(pf)
    return result


@router.get("/stats", response_model=schemas.StatsOut)
async def get_stats(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    total   = db.query(models.Prediction).count()
    churned = db.query(models.Prediction).filter(models.Prediction.churn == 1).count()
    avg_p   = db.query(func.avg(models.Prediction.probability)).scalar() or 0
    high    = db.query(models.Prediction).filter(models.Prediction.risk_level == "ВЫСОКИЙ").count()
    mid     = db.query(models.Prediction).filter(models.Prediction.risk_level == "СРЕДНИЙ").count()
    low     = db.query(models.Prediction).filter(models.Prediction.risk_level == "НИЗКИЙ").count()
    return {"total": total, "churned": churned, "stayed": total - churned,
            "avg_prob": round(float(avg_p), 4), "high_risk": high, "mid_risk": mid, "low_risk": low}


@router.get("/export/csv")
async def export_csv(
    risk_level: Optional[str] = Query(None),
    churn_only: bool = Query(False),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    q = db.query(models.Prediction)
    if risk_level:
        q = q.filter(models.Prediction.risk_level == risk_level.upper())
    if churn_only:
        q = q.filter(models.Prediction.churn == 1)
    preds = q.order_by(models.Prediction.created_at.desc()).all()
    log_action(db, "EXPORT_CSV", user_id=current_user.id, entity="predictions",
               detail=f"Экспорт {len(preds)} записей в CSV")
    data = predictions_to_csv(preds)
    return StreamingResponse(
        io.BytesIO(data),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=churn_predictions.csv"}
    )


@router.get("/export/xlsx")
async def export_xlsx(
    risk_level: Optional[str] = Query(None),
    churn_only: bool = Query(False),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    q = db.query(models.Prediction)
    if risk_level:
        q = q.filter(models.Prediction.risk_level == risk_level.upper())
    if churn_only:
        q = q.filter(models.Prediction.churn == 1)
    preds = q.order_by(models.Prediction.created_at.desc()).all()
    log_action(db, "EXPORT_XLSX", user_id=current_user.id, entity="predictions",
               detail=f"Экспорт {len(preds)} записей в Excel")
    data = predictions_to_xlsx(preds)
    return StreamingResponse(
        io.BytesIO(data),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=churn_predictions.xlsx"}
    )


@router.delete("/{pred_id}")
async def delete_prediction(
    pred_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_analyst)
):
    p = db.query(models.Prediction).filter(models.Prediction.id == pred_id).first()
    if not p:
        raise HTTPException(404, "Запись не найдена")
    db.delete(p)
    db.commit()
    return {"message": f"Запись #{pred_id} удалена"}


@router.get("/model-info")
async def model_info(current_user: models.User = Depends(auth.get_current_user)):
    return {
        "model": "CatBoost", "features": 14, "demo_mode": predictor.is_demo(),
        "roc_auc": 0.870, "f1_score": 0.6312, "recall": 0.5823,
        "description": "Предсказание оттока клиентов банка"
    }


@router.get("/diagnose", summary="Диагностика загрузки модели")
async def diagnose_model(current_user: models.User = Depends(auth.get_current_user)):
    """Показывает что лежит в папке outputs/ и чего не хватает."""
    from app.ml.predictor import diagnose
    return diagnose()
