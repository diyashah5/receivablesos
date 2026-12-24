import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from receivablesos.db.base import Base
from receivablesos.db.session import settings


@pytest.fixture
def db():
    # Always target the dedicated test database, never the development DB.
    url = make_url(settings.database_url).set(database="receivables_test")

    if url.database != "receivables_test":
        raise RuntimeError("Refusing to run tests outside receivables_test")

    engine = create_engine(url)

    try:
        Base.metadata.drop_all(engine)
        Base.metadata.create_all(engine)

        with Session(engine) as session:
            yield session
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()
