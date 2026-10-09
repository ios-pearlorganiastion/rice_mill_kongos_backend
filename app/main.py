from fastapi import FastAPI, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.auth.router import router as auth_router   
from app.core.database import get_db

app = FastAPI(title="Kognos Rice Mill API")

app.include_router(auth_router)                    


@app.get("/")
def home():
    return {"message": "CRM System API is running successfully"}


@app.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "connected"}