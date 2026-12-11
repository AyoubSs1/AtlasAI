from sqlalchemy import create_engine

from app.config.settings import DATABASE_URL, ENV_FILE

if not DATABASE_URL:
    raise ValueError(f"DATABASE_URL is not set. Expected .env at: {ENV_FILE}")


engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    hide_parameters=True,
)
