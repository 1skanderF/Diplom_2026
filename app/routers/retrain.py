from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from sqlalchemy.orm import Session
from app.database import get_db
from app import models, auth
import os, json, io, threading

router = APIRouter(prefix="/api/retrain", tags=["Retrain"])

_retrain_status = {"state": "idle", "progress": 0, "message": "", "metrics": None, "error": None}
_lock = threading.Lock()


def _get_status():
    with _lock:
        return dict(_retrain_status)


def _set_status(**kw):
    with _lock:
        _retrain_status.update(kw)


def _do_retrain(csv_bytes: bytes, output_dir: str):
    try:
        import pandas as pd
        import numpy as np
        from sklearn.model_selection import train_test_split
        from sklearn.preprocessing import StandardScaler
        from sklearn.metrics import roc_auc_score, f1_score, recall_score, precision_score, accuracy_score
        from catboost import CatBoostClassifier
        import joblib

        _set_status(state="running", progress=5, message="Загрузка данных...")

        df = pd.read_csv(io.BytesIO(csv_bytes))

        # Validate required columns
        required = {"CreditScore","Geography","Gender","Age","Tenure",
                    "Balance","NumOfProducts","HasCrCard","IsActiveMember",
                    "EstimatedSalary","Exited"}
        missing_cols = required - set(df.columns)
        if missing_cols:
            raise ValueError(f"Отсутствуют колонки: {', '.join(missing_cols)}")
        if len(df) < 100:
            raise ValueError(f"Слишком мало данных: {len(df)} строк. Минимум 100.")

        _set_status(progress=15, message="Предобработка данных...")

        df = df.drop(columns=[c for c in ["RowNumber","CustomerId","Surname"] if c in df.columns])
        df["Gender"] = (df["Gender"] == "Male").astype(int)
        df = pd.get_dummies(df, columns=["Geography"])
        for col in ["Geography_Germany","Geography_Spain","Geography_France"]:
            if col not in df.columns:
                df[col] = 0
        if "Geography_France" in df.columns:
            df = df.drop(columns=["Geography_France"])

        df["Balance_Salary_Ratio"]   = df["Balance"] / (df["EstimatedSalary"] + 1)
        df["Age_Tenure_Interaction"] = df["Age"] * df["Tenure"]
        df["Products_per_Tenure"]    = df["NumOfProducts"] / (df["Tenure"] + 1)

        feature_names = [c for c in df.columns if c != "Exited"]
        X = df[feature_names]
        y = df["Exited"]

        _set_status(progress=25, message="Разбивка выборки...")
        X_train, X_test, y_train, y_test = train_test_split(
            X, y, test_size=0.2, random_state=42, stratify=y)

        _set_status(progress=35, message="Масштабирование признаков...")
        scaler = StandardScaler()
        X_train_sc = scaler.fit_transform(X_train)
        X_test_sc  = scaler.transform(X_test)

        _set_status(progress=45, message="Обучение CatBoost... (может занять 1–2 мин)")

        # Load old metrics for comparison
        old_metrics = None
        old_metrics_path = os.path.join(output_dir, "metrics_comparison.json")
        if os.path.exists(old_metrics_path):
            with open(old_metrics_path) as f:
                old_metrics = json.load(f)

        model = CatBoostClassifier(
            iterations=500, learning_rate=0.05, depth=6,
            auto_class_weights="Balanced", random_seed=42, verbose=0
        )
        model.fit(X_train_sc, y_train)

        _set_status(progress=80, message="Оценка качества...")
        y_pred  = model.predict(X_test_sc)
        y_proba = model.predict_proba(X_test_sc)[:, 1]

        new_metrics = {
            "roc_auc":   round(roc_auc_score(y_test, y_proba), 4),
            "f1":        round(f1_score(y_test, y_pred), 4),
            "recall":    round(recall_score(y_test, y_pred), 4),
            "precision": round(precision_score(y_test, y_pred), 4),
            "accuracy":  round(accuracy_score(y_test, y_pred), 4),
            "train_size": len(X_train),
            "test_size":  len(X_test),
        }

        _set_status(progress=90, message="Сохранение новой модели...")

        os.makedirs(output_dir, exist_ok=True)
        joblib.dump(model,         os.path.join(output_dir, "new_model.pkl"))
        joblib.dump(scaler,        os.path.join(output_dir, "new_scaler.pkl"))
        joblib.dump(feature_names, os.path.join(output_dir, "new_feature_names.pkl"))

        with open(old_metrics_path, "w") as f:
            json.dump(new_metrics, f)

        _set_status(
            state="done", progress=100,
            message="Обучение завершено успешно!",
            metrics={"new": new_metrics, "old": old_metrics},
            error=None
        )

    except Exception as e:
        _set_status(state="error", progress=0, message="Ошибка обучения", error=str(e))


@router.post("/start")
async def start_retrain(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.require_role("admin", "analyst"))
):
    status = _get_status()
    if status["state"] == "running":
        raise HTTPException(400, "Обучение уже запущено")

    content = await file.read()
    if len(content) < 100:
        raise HTTPException(400, "Файл пустой")

    _set_status(state="running", progress=0, message="Запуск...", metrics=None, error=None)

    from app.ml.predictor import MODEL_DIR
    thread = threading.Thread(target=_do_retrain, args=(content, MODEL_DIR), daemon=True)
    thread.start()

    from app.utils.audit import log_action
    log_action(db, "RETRAIN_START", user_id=current_user.id, entity="model",
               detail=f"Запущено дообучение. Файл: {file.filename}")

    return {"message": "Обучение запущено", "status": "running"}


@router.get("/status")
async def retrain_status(current_user: models.User = Depends(auth.require_role("admin", "analyst"))):
    return _get_status()


@router.post("/activate")
async def activate_new_model(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.require_role("admin", "analyst"))
):
    from app.ml.predictor import MODEL_DIR
    import joblib, shutil

    new_model = os.path.join(MODEL_DIR, "new_model.pkl")
    new_scaler = os.path.join(MODEL_DIR, "new_scaler.pkl")
    new_features = os.path.join(MODEL_DIR, "new_feature_names.pkl")

    for f in [new_model, new_scaler, new_features]:
        if not os.path.exists(f):
            raise HTTPException(400, "Новая модель не найдена. Сначала запустите обучение.")

    # Backup old
    for name in ["best_model.pkl", "scaler.pkl", "feature_names.pkl"]:
        src = os.path.join(MODEL_DIR, name)
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(MODEL_DIR, f"backup_{name}"))

    # Activate new
    shutil.move(new_model,    os.path.join(MODEL_DIR, "best_model.pkl"))
    shutil.move(new_scaler,   os.path.join(MODEL_DIR, "scaler.pkl"))
    shutil.move(new_features, os.path.join(MODEL_DIR, "feature_names.pkl"))

    # Reload predictor
    import app.ml.predictor as pred
    pred._model = pred._scaler = pred._feature_names = None
    pred._demo_mode = False

    from app.utils.audit import log_action
    log_action(db, "ACTIVATE_MODEL", user_id=current_user.id, entity="model",
               detail="Активирована новая дообученная модель")

    return {"message": "Новая модель активирована успешно"}


@router.post("/reset")
async def reset_status(current_user: models.User = Depends(auth.require_role("admin", "analyst"))):
    _set_status(state="idle", progress=0, message="", metrics=None, error=None)
    return {"message": "Статус сброшен"}
