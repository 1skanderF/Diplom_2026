from sqlalchemy import Column, Integer, Float, String, DateTime, Boolean, ForeignKey, Text
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.database import Base


class User(Base):
    """Пользователи системы с ролями"""
    __tablename__ = "users"

    id           = Column(Integer, primary_key=True, index=True)
    username     = Column(String, unique=True, index=True, nullable=False)
    full_name    = Column(String, nullable=False)
    email        = Column(String, unique=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    role         = Column(String, default="analyst")   # admin | analyst | viewer
    is_active    = Column(Boolean, default=True)
    created_at   = Column(DateTime(timezone=True), server_default=func.now())

    predictions  = relationship("Prediction", back_populates="user")
    audit_logs   = relationship("AuditLog", back_populates="user")


class Customer(Base):
    """База клиентов банка"""
    __tablename__ = "customers"

    id               = Column(Integer, primary_key=True, index=True)
    full_name        = Column(String, nullable=False)
    email            = Column(String, nullable=True)
    phone            = Column(String, nullable=True)
    account_number   = Column(String, unique=True, nullable=True)

    # Features
    credit_score     = Column(Integer)
    geography        = Column(String)
    gender           = Column(String)
    age              = Column(Integer)
    tenure           = Column(Integer)
    balance          = Column(Float)
    num_of_products  = Column(Integer)
    has_cr_card      = Column(Boolean, default=True)
    is_active_member = Column(Boolean, default=True)
    estimated_salary = Column(Float)

    # Meta
    is_active        = Column(Boolean, default=True)
    created_at       = Column(DateTime(timezone=True), server_default=func.now())
    updated_at       = Column(DateTime(timezone=True), onupdate=func.now())

    predictions      = relationship("Prediction", back_populates="customer")


class Prediction(Base):
    """История предсказаний"""
    __tablename__ = "predictions"

    id               = Column(Integer, primary_key=True, index=True)
    customer_id      = Column(Integer, ForeignKey("customers.id"), nullable=True)
    user_id          = Column(Integer, ForeignKey("users.id"), nullable=True)

    # Snapshot features at time of prediction
    credit_score     = Column(Integer)
    geography        = Column(String)
    gender           = Column(String)
    age              = Column(Integer)
    tenure           = Column(Integer)
    balance          = Column(Float)
    num_of_products  = Column(Integer)
    has_cr_card      = Column(Boolean)
    is_active_member = Column(Boolean)
    estimated_salary = Column(Float)

    # Results
    probability      = Column(Float)
    churn            = Column(Integer)
    risk_level       = Column(String)
    decision         = Column(String)
    notes            = Column(Text, nullable=True)

    created_at       = Column(DateTime(timezone=True), server_default=func.now())

    customer         = relationship("Customer", back_populates="predictions")
    user             = relationship("User", back_populates="predictions")


class AuditLog(Base):
    """Журнал действий пользователей"""
    __tablename__ = "audit_logs"

    id          = Column(Integer, primary_key=True, index=True)
    user_id     = Column(Integer, ForeignKey("users.id"), nullable=True)
    action      = Column(String, nullable=False)   # LOGIN, PREDICT, CREATE_CUSTOMER, etc.
    entity      = Column(String, nullable=True)    # customers, predictions, users
    entity_id   = Column(Integer, nullable=True)
    detail      = Column(Text, nullable=True)
    ip_address  = Column(String, nullable=True)
    created_at  = Column(DateTime(timezone=True), server_default=func.now())

    user        = relationship("User", back_populates="audit_logs")
