import os
from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker

# Railway совместимый путь к БД
# Если задана переменная DATABASE_URL — используем её
# Иначе SQLite в /tmp (Railway) или локально в ./churn.db
DATABASE_URL = os.getenv("DATABASE_URL")

if DATABASE_URL is None:
    # Определяем папку: /tmp на Railway (есть переменная RAILWAY_ENVIRONMENT),
    # текущая папка при локальном запуске
    if os.getenv("RAILWAY_ENVIRONMENT"):
        db_path = "/tmp/churn.db"
    else:
        db_path = "./churn.db"
    DATABASE_URL = f"sqlite:///{db_path}"

# SQLite требует check_same_thread=False
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
