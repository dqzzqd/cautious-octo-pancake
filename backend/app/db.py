from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class Base(DeclarativeBase):
    pass


_engine = None
_session_factory = None


def configure(database_url: str) -> None:
    """按配置创建引擎并建表；测试里也会调用它切到临时库。"""
    global _engine, _session_factory
    if _engine is not None:
        _engine.dispose()
    connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
    _engine = create_engine(database_url, connect_args=connect_args, future=True)
    _session_factory = sessionmaker(bind=_engine, autoflush=False, expire_on_commit=False)
    # 确保所有模型已注册到 Base.metadata
    from . import models  # noqa: F401

    Base.metadata.create_all(_engine)


def get_db():
    if _session_factory is None:
        raise RuntimeError("数据库尚未初始化，请先调用 configure()")
    db: Session = _session_factory()
    try:
        yield db
    finally:
        db.close()
