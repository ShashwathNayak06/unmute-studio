from app.core.config import settings
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

engine = create_engine(
    str(settings.database_url),
    pool_pre_ping=True,
    connect_args={"connect_timeout": 3},
    hide_parameters=True,
)
Session = sessionmaker(engine, expire_on_commit=False)


def database():
    with Session() as db:
        yield db
