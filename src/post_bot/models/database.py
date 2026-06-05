"""数据库引擎与会话管理."""
from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Generator, Optional

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, declarative_base, sessionmaker

from ..config import get_config

Base = declarative_base()

_engine = None
_session_factory = None


def get_engine():
    """获取数据库引擎（单例）."""
    global _engine
    if _engine is None:
        config = get_config()
        db_url = config.database.url
        if db_url.startswith("sqlite"):
            db_path = Path(db_url.replace("sqlite:///", ""))
            db_path.parent.mkdir(parents=True, exist_ok=True)
        _engine = create_engine(
            db_url,
            echo=config.database.echo,
            future=True,
            connect_args={"check_same_thread": False} if db_url.startswith("sqlite") else {},
        )
    return _engine


def get_session_factory() -> sessionmaker:
    """获取会话工厂（单例）."""
    global _session_factory
    if _session_factory is None:
        _session_factory = sessionmaker(
            bind=get_engine(), expire_on_commit=False, future=True
        )
    return _session_factory


@contextmanager
def get_session() -> Generator[Session, None, None]:
    """获取数据库会话的上下文管理器."""
    factory = get_session_factory()
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def init_db() -> None:
    """初始化数据库，创建所有表."""
    from . import all_models  # noqa: F401
    Base.metadata.create_all(get_engine())


def reset_db() -> None:
    """重置数据库（删除所有表并重新创建）."""
    from . import all_models  # noqa: F401
    Base.metadata.drop_all(get_engine())
    Base.metadata.create_all(get_engine())
