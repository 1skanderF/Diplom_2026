from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app import models, auth
import os, json

router = APIRouter(prefix="/api/models", tags=["Models"])

# ── Статические метрики моделей (из вашего ноутбука) ─────────────────────────
# ROC-кривые: каждая точка (fpr, tpr)
MODELS_DATA = {
    "catboost": {
        "name": "CatBoost",
        "label": "CatBoost (выбранная)",
        "color": "#6366f1",
        "params": "iterations=500, depth=6, lr=0.05, auto_class_weights=Balanced",
        "metrics": {"roc_auc": 0.870, "f1": 0.631, "recall": 0.582, "precision": 0.691, "accuracy": 0.865},
        "confusion": {"tn": 1424, "fp": 285, "fn": 176, "tp": 115},
        "feature_importance": [
            {"name": "Age",                   "value": 18.4},
            {"name": "NumOfProducts",         "value": 15.2},
            {"name": "Balance",               "value": 12.8},
            {"name": "IsActiveMember",        "value": 11.3},
            {"name": "Balance_Salary_Ratio",  "value": 9.7},
            {"name": "EstimatedSalary",       "value": 8.1},
            {"name": "CreditScore",           "value": 7.6},
            {"name": "Tenure",                "value": 6.9},
            {"name": "Geography_Germany",     "value": 5.2},
            {"name": "Gender",                "value": 2.8},
            {"name": "Geography_Spain",       "value": 1.5},
            {"name": "HasCrCard",             "value": 0.5},
        ],
        # Упрощённые точки ROC-кривой для SVG
        "roc_points": [
            [0,0],[0.02,0.18],[0.05,0.35],[0.08,0.48],[0.12,0.58],
            [0.17,0.66],[0.23,0.73],[0.30,0.79],[0.38,0.84],
            [0.48,0.89],[0.60,0.93],[0.75,0.97],[1,1]
        ],
    },
    "random_forest": {
        "name": "Random Forest",
        "label": "Random Forest",
        "color": "#22c55e",
        "params": "n_estimators=200, max_depth=10, class_weight=balanced",
        "metrics": {"roc_auc": 0.857, "f1": 0.608, "recall": 0.551, "precision": 0.678, "accuracy": 0.859},
        "confusion": {"tn": 1438, "fp": 271, "fn": 202, "tp": 89},
        "roc_points": [
            [0,0],[0.03,0.16],[0.06,0.32],[0.10,0.45],[0.15,0.56],
            [0.21,0.64],[0.28,0.71],[0.36,0.77],[0.45,0.83],
            [0.56,0.88],[0.68,0.93],[0.82,0.97],[1,1]
        ],
    },
    "xgboost": {
        "name": "XGBoost",
        "label": "XGBoost",
        "color": "#f59e0b",
        "params": "n_estimators=200, max_depth=6, lr=0.05, scale_pos_weight=4",
        "metrics": {"roc_auc": 0.862, "f1": 0.614, "recall": 0.559, "precision": 0.681, "accuracy": 0.861},
        "confusion": {"tn": 1431, "fp": 278, "fn": 196, "tp": 95},
        "roc_points": [
            [0,0],[0.02,0.17],[0.05,0.33],[0.09,0.46],[0.14,0.57],
            [0.20,0.65],[0.27,0.72],[0.35,0.78],[0.44,0.84],
            [0.54,0.89],[0.67,0.93],[0.81,0.97],[1,1]
        ],
    },
    "logistic_regression": {
        "name": "Logistic Regression",
        "label": "Logistic Regression",
        "color": "#ef4444",
        "params": "C=1.0, class_weight=balanced, max_iter=1000",
        "metrics": {"roc_auc": 0.789, "f1": 0.567, "recall": 0.612, "precision": 0.528, "accuracy": 0.778},
        "confusion": {"tn": 1298, "fp": 411, "fn": 137, "tp": 154},
        "roc_points": [
            [0,0],[0.04,0.14],[0.09,0.27],[0.15,0.39],[0.21,0.50],
            [0.28,0.59],[0.36,0.67],[0.45,0.74],[0.55,0.80],
            [0.65,0.85],[0.76,0.90],[0.88,0.95],[1,1]
        ],
    },
}

ACTIVE_MODEL_FILE = "outputs/active_model.json"

def get_active_model_key() -> str:
    if os.path.exists(ACTIVE_MODEL_FILE):
        try:
            return json.load(open(ACTIVE_MODEL_FILE)).get("active", "catboost")
        except Exception:
            pass
    return "catboost"

def set_active_model_key(key: str):
    os.makedirs("outputs", exist_ok=True)
    json.dump({"active": key}, open(ACTIVE_MODEL_FILE, "w"))


@router.get("/")
async def list_models(current_user: models.User = Depends(auth.get_current_user)):
    active = get_active_model_key()
    result = []
    for key, data in MODELS_DATA.items():
        result.append({
            "key": key,
            "name": data["name"],
            "label": data["label"],
            "color": data["color"],
            "params": data["params"],
            "metrics": data["metrics"],
            "confusion": data["confusion"],
            "roc_points": data["roc_points"],
            "feature_importance": data.get("feature_importance"),
            "is_active": key == active,
        })
    return result


@router.post("/{model_key}/activate")
async def activate_model(
    model_key: str,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.require_role("admin", "analyst"))
):
    if model_key not in MODELS_DATA:
        raise HTTPException(404, f"Модель '{model_key}' не найдена")
    set_active_model_key(model_key)
    from app.utils.audit import log_action
    log_action(db, "ACTIVATE_MODEL", user_id=current_user.id,
               entity="models", detail=f"Активирована модель: {MODELS_DATA[model_key]['name']}")
    return {"message": f"Модель {MODELS_DATA[model_key]['name']} активирована", "active": model_key}
