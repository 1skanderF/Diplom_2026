from pydantic import BaseModel, Field, EmailStr
from typing import Optional, List
from datetime import datetime


# ── Auth ──────────────────────────────────────────────
class Token(BaseModel):
    access_token: str
    token_type: str
    user: dict


class UserCreate(BaseModel):
    username:  str  = Field(..., min_length=3, max_length=50)
    full_name: str  = Field(..., min_length=2)
    email:     str
    password:  str  = Field(..., min_length=6)
    role:      str  = Field("analyst")

class UserUpdate(BaseModel):
    full_name: Optional[str] = None
    email:     Optional[str] = None
    role:      Optional[str] = None
    is_active: Optional[bool] = None
    password:  Optional[str] = None

class UserOut(BaseModel):
    id: int; username: str; full_name: str; email: str
    role: str; is_active: bool; created_at: datetime
    class Config: from_attributes = True


# ── Customer ──────────────────────────────────────────
class CustomerCreate(BaseModel):
    full_name:        str   = Field(..., example="Иван Петров")
    email:            Optional[str]  = None
    phone:            Optional[str]  = None
    account_number:   Optional[str]  = None
    credit_score:     int   = Field(..., ge=300, le=850)
    geography:        str   = Field(..., example="France")
    gender:           str   = Field(..., example="Male")
    age:              int   = Field(..., ge=18, le=100)
    tenure:           int   = Field(..., ge=0, le=10)
    balance:          float = Field(..., ge=0)
    num_of_products:  int   = Field(..., ge=1, le=4)
    has_cr_card:      bool  = True
    is_active_member: bool  = True
    estimated_salary: float = Field(..., ge=0)

class CustomerUpdate(BaseModel):
    full_name:        Optional[str]   = None
    email:            Optional[str]   = None
    phone:            Optional[str]   = None
    account_number:   Optional[str]   = None
    credit_score:     Optional[int]   = None
    geography:        Optional[str]   = None
    gender:           Optional[str]   = None
    age:              Optional[int]   = None
    tenure:           Optional[int]   = None
    balance:          Optional[float] = None
    num_of_products:  Optional[int]   = None
    has_cr_card:      Optional[bool]  = None
    is_active_member: Optional[bool]  = None
    estimated_salary: Optional[float] = None
    is_active:        Optional[bool]  = None

class CustomerOut(BaseModel):
    id: int; full_name: str; email: Optional[str]; phone: Optional[str]
    account_number: Optional[str]; credit_score: int; geography: str
    gender: str; age: int; tenure: int; balance: float
    num_of_products: int; has_cr_card: bool; is_active_member: bool
    estimated_salary: float; is_active: bool; created_at: datetime
    last_risk: Optional[str] = None
    last_probability: Optional[float] = None
    class Config: from_attributes = True


# ── Prediction ────────────────────────────────────────
class PredictRequest(BaseModel):
    customer_id:      Optional[int]   = None
    CreditScore:      int   = Field(..., ge=300, le=850)
    Geography:        str
    Gender:           str
    Age:              int   = Field(..., ge=18, le=100)
    Tenure:           int   = Field(..., ge=0, le=10)
    Balance:          float = Field(..., ge=0)
    NumOfProducts:    int   = Field(..., ge=1, le=4)
    HasCrCard:        int   = Field(..., ge=0, le=1)
    IsActiveMember:   int   = Field(..., ge=0, le=1)
    EstimatedSalary:  float = Field(..., ge=0)
    notes:            Optional[str] = None

class RecommendationItem(BaseModel):
    icon: str; priority: str; title: str; text: str

class PredictionOut(BaseModel):
    id: int; probability: float; churn: int
    risk_level: str; decision: str; created_at: datetime
    customer_id: Optional[int]; notes: Optional[str]
    recommendations: Optional[List[dict]] = None
    class Config: from_attributes = True

class PredictionFull(BaseModel):
    id: int; credit_score: int; geography: str; gender: str; age: int
    tenure: int; balance: float; num_of_products: int; has_cr_card: bool
    is_active_member: bool; estimated_salary: float; probability: float
    churn: int; risk_level: str; decision: str; notes: Optional[str]
    created_at: datetime; customer_id: Optional[int]
    customer_name: Optional[str] = None; analyst_name: Optional[str] = None
    class Config: from_attributes = True


# ── Batch ─────────────────────────────────────────────
class BatchResult(BaseModel):
    total: int; saved: int; failed: int
    results: List[dict]


# ── Stats ─────────────────────────────────────────────
class StatsOut(BaseModel):
    total: int; churned: int; stayed: int
    avg_prob: float; high_risk: int; mid_risk: int; low_risk: int


# ── Audit ─────────────────────────────────────────────
class AuditOut(BaseModel):
    id: int; action: str; entity: Optional[str]; entity_id: Optional[int]
    detail: Optional[str]; ip_address: Optional[str]; created_at: datetime
    username: Optional[str] = None
    class Config: from_attributes = True
