# Legacy shim — real DB session lives in app/db/session.py
from app.db.session import SessionLocal, engine  # noqa: F401
