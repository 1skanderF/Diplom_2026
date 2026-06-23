# ChurnGuard

Информационная система прогнозирования оттока клиентов банка на основе CatBoost.

## Локальный запуск

```bash
pip install -r requirements.txt
python run.py
```

Открыть: http://localhost:8000

Учётные данные по умолчанию:
- admin / admin123
- analyst / analyst123  
- viewer / viewer123

## Деплой на Railway

### 1. Загрузить код в GitHub
```bash
git init
git add .
git commit -m "Initial commit"
git remote add origin https://github.com/ВАШ_ЛОГИН/churnguard.git
git push -u origin main
```

### 2. Создать проект на Railway
- Зайти на railway.app → New Project → Deploy from GitHub repo
- Выбрать репозиторий churnguard

### 3. Задать переменные окружения
Railway Dashboard → твой проект → Variables → Add Variable:

| Переменная | Значение |
|---|---|
| SECRET_KEY | любая случайная строка 32+ символа |

PORT Railway выставит автоматически — не трогай.

### 4. Добавить модели ML (опционально)
Если хочешь реальные предсказания (не demo-режим):
- Railway Dashboard → твой проект → Volumes → Create Volume
- Mount path: `/app/outputs`
- Загрузить туда best_model.pkl, scaler.pkl, feature_names.pkl через Railway CLI:
```bash
railway run -- cp ./outputs/best_model.pkl /app/outputs/
railway run -- cp ./outputs/scaler.pkl /app/outputs/
railway run -- cp ./outputs/feature_names.pkl /app/outputs/
```

Без моделей система работает в demo-режиме — все функции доступны, предсказания генерируются эвристически.

## Структура проекта

```
churn_app/
├── app/
│   ├── main.py          # точка входа FastAPI
│   ├── auth.py          # JWT аутентификация
│   ├── database.py      # подключение к БД
│   ├── models.py        # модели SQLAlchemy
│   ├── schemas.py       # схемы Pydantic
│   ├── routers/         # эндпоинты API
│   ├── ml/              # модуль предсказания
│   ├── templates/       # HTML страницы
│   └── utils/           # вспомогательные функции
├── outputs/             # папка для ML-моделей
├── requirements.txt
├── Procfile             # команда запуска для Railway
└── railway.json         # конфигурация Railway
```
