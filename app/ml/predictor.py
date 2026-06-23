import os
import numpy as np
import pandas as pd
import logging

logger = logging.getLogger(__name__)

# Абсолютный путь к папке outputs/ — всегда корректен независимо
# от того, из какой директории запускается приложение
_THIS_FILE = os.path.abspath(__file__)                  # .../app/ml/predictor.py
_APP_DIR   = os.path.dirname(os.path.dirname(_THIS_FILE))  # .../app/
_ROOT_DIR  = os.path.dirname(_APP_DIR)                      # .../churn_app/
MODEL_DIR  = os.getenv("MODEL_DIR", os.path.join(_ROOT_DIR, "outputs"))

_model = _scaler = _feature_names = None
_demo_mode = False


def _load_artifacts():
    global _model, _scaler, _feature_names, _demo_mode
    try:
        import joblib
        paths = {
            "model":   os.path.join(MODEL_DIR, "best_model.pkl"),
            "scaler":  os.path.join(MODEL_DIR, "scaler.pkl"),
            "features": os.path.join(MODEL_DIR, "feature_names.pkl"),
        }

        missing = [name for name, p in paths.items() if not os.path.exists(p)]
        if missing:
            # Подробное сообщение — сразу видно какого файла не хватает
            details = "\n  ".join(f"{k}: {v}  {'✅' if os.path.exists(v) else '❌ НЕ НАЙДЕН'}"
                                  for k, v in paths.items())
            raise FileNotFoundError(
                f"Не найдены файлы модели в {MODEL_DIR}:\n  {details}"
            )

        _model         = joblib.load(paths["model"])
        _scaler        = joblib.load(paths["scaler"])
        _feature_names = joblib.load(paths["features"])
        _demo_mode     = False
        logger.info("✅ Модель CatBoost загружена из: %s", MODEL_DIR)

    except Exception as e:
        logger.warning("⚠️  DEMO-режим: %s", e)
        _demo_mode = True


def _build_features(c: dict) -> pd.DataFrame:
    bal  = c.get("Balance", 50000)
    sal  = c.get("EstimatedSalary", 60000)
    age  = c.get("Age", 35)
    tenure   = c.get("Tenure", 3)
    products = c.get("NumOfProducts", 1)
    geo      = c.get("Geography", "France")
    return pd.DataFrame([{
        "CreditScore":            c.get("CreditScore", 650),
        "Gender":                 1 if c.get("Gender", "Male") == "Male" else 0,
        "Age":                    age,
        "Tenure":                 tenure,
        "Balance":                bal,
        "NumOfProducts":          products,
        "HasCrCard":              c.get("HasCrCard", 1),
        "IsActiveMember":         c.get("IsActiveMember", 1),
        "EstimatedSalary":        sal,
        "Geography_Germany":      1 if geo == "Germany" else 0,
        "Geography_Spain":        1 if geo == "Spain"   else 0,
        "Balance_Salary_Ratio":   bal / (sal + 1),
        "Age_Tenure_Interaction": age * tenure,
        "Products_per_Tenure":    products / (tenure + 1),
    }])


def _demo_predict(c: dict) -> float:
    score = 0.0
    age = c.get("Age", 35)
    if age > 40: score += 0.20
    if age > 55: score += 0.15
    if not c.get("IsActiveMember", 1): score += 0.25
    products = c.get("NumOfProducts", 1)
    if products >= 3: score += 0.30
    elif products == 1: score += 0.05
    bal, sal = c.get("Balance", 0), c.get("EstimatedSalary", 60000)
    if bal > 0 and bal / (sal + 1) > 1.5: score += 0.10
    if c.get("Geography", "France") == "Germany": score += 0.10
    if c.get("CreditScore", 650) < 500: score += 0.10
    elif c.get("CreditScore", 650) > 750: score -= 0.05
    if c.get("Tenure", 3) <= 1: score += 0.05
    if c.get("Gender", "Male") == "Female": score += 0.05
    return float(np.clip(score + np.random.normal(0, 0.03), 0.01, 0.99))


def predict(customer: dict) -> dict:
    global _model, _scaler, _feature_names, _demo_mode
    if _model is None and not _demo_mode:
        _load_artifacts()
    if _demo_mode:
        proba = _demo_predict(customer)
    else:
        df    = _build_features(customer)[_feature_names]
        proba = float(_model.predict_proba(_scaler.transform(df))[0][1])
    label = int(proba >= 0.5)
    risk  = "ВЫСОКИЙ" if proba >= 0.7 else "СРЕДНИЙ" if proba >= 0.4 else "НИЗКИЙ"
    return {
        "probability": round(proba, 4),
        "churn":       label,
        "risk_level":  risk,
        "decision":    "⚠ Клиент может уйти" if label else "✓ Клиент остаётся",
        "demo_mode":   _demo_mode,
    }


def is_demo() -> bool:
    if _model is None and not _demo_mode:
        _load_artifacts()
    return _demo_mode


def get_model_dir() -> str:
    """Возвращает путь к папке с моделями — удобно для диагностики."""
    return MODEL_DIR


def diagnose() -> dict:
    """Диагностика — показывает что лежит в outputs/ и что ожидается."""
    expected = ["best_model.pkl", "scaler.pkl", "feature_names.pkl"]
    existing = os.listdir(MODEL_DIR) if os.path.isdir(MODEL_DIR) else []
    return {
        "model_dir":    MODEL_DIR,
        "dir_exists":   os.path.isdir(MODEL_DIR),
        "files_found":  existing,
        "files_needed": expected,
        "missing":      [f for f in expected if f not in existing],
        "demo_mode":    is_demo(),
    }


def get_recommendations(customer: dict, proba: float) -> list:
    """
    Генерирует персонализированные рекомендации для удержания клиента
    на основе его профиля и факторов риска.
    """
    recs = []
    age             = customer.get("Age", 35)
    is_active       = customer.get("IsActiveMember", 1)
    products        = customer.get("NumOfProducts", 1)
    balance         = customer.get("Balance", 0)
    salary          = customer.get("EstimatedSalary", 60000)
    credit_score    = customer.get("CreditScore", 650)
    tenure          = customer.get("Tenure", 3)
    geo             = customer.get("Geography", "France")
    has_card        = customer.get("HasCrCard", 1)

    if proba < 0.4:
        return [{"icon": "✅", "priority": "low",
                 "title": "Клиент стабилен",
                 "text": "Вероятность оттока низкая. Поддерживайте текущий уровень обслуживания и периодически предлагайте акции лояльности."}]

    # Неактивный участник
    if not is_active:
        recs.append({
            "icon": "🔔", "priority": "high",
            "title": "Активировать участие",
            "text": "Клиент неактивен — это главный предиктор оттока. Предложите персональный бонус за совершение транзакций: повышенный кешбэк на 3 месяца или бесплатное обслуживание карты при активности."
        })

    # Мало продуктов
    if products == 1:
        recs.append({
            "icon": "📦", "priority": "high",
            "title": "Подключить дополнительный продукт",
            "text": "Клиент использует только 1 продукт банка. Предложите открыть вклад, оформить кредитную карту или инвестиционный счёт — клиенты с 2+ продуктами уходят в 3 раза реже."
        })
    elif products >= 3:
        recs.append({
            "icon": "⚠️", "priority": "high",
            "title": "Проверить удовлетворённость",
            "text": "Клиент с 3+ продуктами при высоком риске — возможно испытывает проблемы с обслуживанием. Инициируйте звонок персонального менеджера для выявления недовольства."
        })

    # Нулевой баланс при высоком риске
    if balance == 0 and proba >= 0.5:
        recs.append({
            "icon": "💰", "priority": "medium",
            "title": "Предложить вклад",
            "text": "Нулевой баланс на счёте снижает привязанность клиента к банку. Предложите вклад с повышенной ставкой на первые 3 месяца или накопительный счёт без ограничений."
        })

    # Германия — повышенный риск
    if geo == "Germany" and proba >= 0.5:
        recs.append({
            "icon": "🌍", "priority": "medium",
            "title": "Региональное предложение",
            "text": "Клиенты из Германии демонстрируют повышенный отток. Рассмотрите специальные условия: сниженные комиссии за международные переводы или программу привилегий для данного региона."
        })

    # Низкий кредитный рейтинг
    if credit_score < 550:
        recs.append({
            "icon": "📈", "priority": "medium",
            "title": "Программа улучшения рейтинга",
            "text": "Низкий кредитный рейтинг может ограничивать доступ клиента к продуктам банка. Предложите программу «Кредитный старт» с небольшим лимитом для улучшения кредитной истории."
        })

    # Возрастная группа риска
    if 40 <= age <= 60 and proba >= 0.6:
        recs.append({
            "icon": "👤", "priority": "medium",
            "title": "Персональный менеджер",
            "text": "Клиент в возрастной группе 40–60 лет с высоким риском. Назначьте персонального менеджера и запланируйте встречу для обсуждения финансовых целей и подбора подходящих продуктов."
        })

    # Короткий стаж
    if tenure <= 1 and proba >= 0.5:
        recs.append({
            "icon": "🤝", "priority": "medium",
            "title": "Программа для новых клиентов",
            "text": "Клиент обслуживается менее 1 года — критический период удержания. Предложите приветственный пакет: повышенный процент на вклад или бесплатное обслуживание на 6 месяцев."
        })

    # Нет кредитной карты
    if not has_card and proba >= 0.6:
        recs.append({
            "icon": "💳", "priority": "low",
            "title": "Предложить кредитную карту",
            "text": "Клиент без кредитной карты имеет меньшую привязанность к банку. Предложите карту с выгодным кешбэком или милями без годовой комиссии в первый год."
        })

    # Сортировка по приоритету
    order = {"high": 0, "medium": 1, "low": 2}
    recs.sort(key=lambda r: order.get(r["priority"], 3))

    return recs[:4]  # максимум 4 рекомендации
