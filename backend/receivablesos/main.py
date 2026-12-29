from fastapi import FastAPI, HTTPException
from sqlalchemy import text

from receivablesos.db.session import engine
from receivablesos.api.imports import router as imports_router
from receivablesos.api.investigation import router as investigation_router  # NEW
from receivablesos.api.matching import router as matching_router
from receivablesos.api.review import router as review_router
from receivablesos.api.audit import router as audit_router

app = FastAPI(title="ReceivablesOS")
app.include_router(imports_router)
app.include_router(investigation_router)  # NEW
app.include_router(matching_router)
app.include_router(review_router)
app.include_router(audit_router)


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