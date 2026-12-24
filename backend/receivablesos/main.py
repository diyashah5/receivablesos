from fastapi import FastAPI, HTTPException
from sqlalchemy import text

from receivablesos.db.session import engine

app = FastAPI(title="ReceivablesOS")


@app.get("/health")
def health_check():
    return {"status": "ok"}


@app.get("/health/db")
def database_health_check():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return {"status": "ok", "database": "connected"}
    except Exception:
        raise HTTPException(
            status_code=503,
            detail="Database connection failed",
        )