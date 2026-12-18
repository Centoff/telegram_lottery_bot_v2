from datetime import datetime, timezone
from typing import Optional, List
from sqlalchemy import (
    create_engine, Column, Integer, String, Text, Boolean, DateTime,
    ForeignKey, JSON, Float
)
from sqlalchemy.orm import (
    declarative_base, sessionmaker, relationship, Session
)
from sqlalchemy.sql import func

from bot.config.settings import settings

Base = declarative_base()


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    telegram_id = Column(Integer, unique=True, nullable=False, index=True)
    username = Column(String(255), nullable=True)
    first_name = Column(String(255), nullable=True)
    last_name = Column(String(255), nullable=True)
    is_admin = Column(Boolean, default=False)
    created_at = Column(DateTime, server_default=func.now())

    giveaways_participated = relationship(
        "Participation", back_populates="user"
    )
    giveaways_created = relationship(
        "Giveaway", back_populates="creator"
    )


class Admin(Base):
    __tablename__ = "admins"

    id = Column(Integer, primary_key=True)
    telegram_id = Column(Integer, unique=True, nullable=False, index=True)
    username = Column(String(255), nullable=True)
    first_name = Column(String(255), nullable=True)
    last_name = Column(String(255), nullable=True)
    added_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, server_default=func.now())


class Channel(Base):
    __tablename__ = "channels"

    id = Column(Integer, primary_key=True)
    title = Column(String(500), nullable=False)
    username = Column(String(255), nullable=True)
    channel_id = Column(Integer, unique=True, nullable=False, index=True)
    platform = Column(String(20), nullable=False)  # "telegram" or "max"
    created_at = Column(DateTime, server_default=func.now())


class Giveaway(Base):
    __tablename__ = "giveaways"

    id = Column(Integer, primary_key=True)
    title = Column(String(500), nullable=False)
    description = Column(Text, nullable=True)
    number_of_winners = Column(Integer, nullable=False, default=1)
    prizes = Column(JSON, nullable=True)  # [{"place": 1, "prize": "iPhone 15"}, ...]
    winner_prizes = Column(JSON, nullable=True)  # prizes for each place
    start_date = Column(DateTime, nullable=False)
    end_date = Column(DateTime, nullable=False)
    status = Column(String(20), default="scheduled")  # scheduled, active, completed, cancelled
    channels_to_post = Column(JSON, nullable=False)  # list of channel_ids
    channels_to_check = Column(JSON, nullable=True)  # list of channel_ids for subscription check
    photos = Column(JSON, nullable=True)  # list of photo_file_ids
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    message_ids = Column(JSON, nullable=True)  # message_ids in channels where giveaway was posted
    created_at = Column(DateTime, server_default=func.now())
    published_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)

    creator = relationship("User", back_populates="giveaways_created")
    participants = relationship(
        "Participation", back_populates="giveaway", cascade="all, delete-orphan"
    )
    winners = relationship(
        "Winner", back_populates="giveaway", cascade="all, delete-orphan"
    )


class Participation(Base):
    __tablename__ = "participations"

    id = Column(Integer, primary_key=True)
    giveaway_id = Column(Integer, ForeignKey("giveaways.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    subscribed = Column(Boolean, default=True)
    registered_at = Column(DateTime, server_default=func.now())
    removed_by_admin = Column(Boolean, default=False)
    removed_at = Column(DateTime, nullable=True)

    giveaway = relationship("Giveaway", back_populates="participants")
    user = relationship("User", back_populates="giveaways_participated")

    __table_args__ = (
        # One participation per user per giveaway
        # (giveaway_id, user_id),
    )


class Winner(Base):
    __tablename__ = "winners"

    id = Column(Integer, primary_key=True)
    giveaway_id = Column(Integer, ForeignKey("giveaways.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    place = Column(Integer, nullable=False)  # 1, 2, 3, etc.
    prize = Column(String(500), nullable=True)
    won_at = Column(DateTime, server_default=func.now())

    giveaway = relationship("Giveaway", back_populates="winners")
    user = relationship("User")


class GiveawayStats(Base):
    __tablename__ = "giveaway_stats"

    id = Column(Integer, primary_key=True)
    giveaway_id = Column(Integer, ForeignKey("giveaways.id"), nullable=False)
    total_participants = Column(Integer, default=0)
    valid_participants = Column(Integer, default=0)
    winners_count = Column(Integer, default=0)
    completed_at = Column(DateTime, nullable=True)

    giveaway = relationship("Giveaway")


class UserStats(Base):
    __tablename__ = "user_stats"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    total_giveaways_participated = Column(Integer, default=0)
    total_wins = Column(Integer, default=0)
    last_participation = Column(DateTime, nullable=True)

    user = relationship("User")


def get_engine():
    return create_engine(settings.database_url)


def get_session_factory(engine):
    return sessionmaker(bind=engine)


def init_db(engine):
    Base.metadata.create_all(bind=engine)
    _migrate_db(engine)


def _migrate_db(engine):
    """Add missing columns to existing tables."""
    import sqlite3
    from sqlalchemy import text
    
    with engine.connect() as conn:
        # Check if published_at column exists
        result = conn.execute(text(
            "PRAGMA table_info(giveaways)"
        )).fetchall()
        columns = [row[1] for row in result]
        
        if "published_at" not in columns:
            conn.execute(text(
                "ALTER TABLE giveaways ADD COLUMN published_at DATETIME"
            ))
            conn.commit()
            print("[migration] Added published_at column to giveaways")


def get_db_session(session_factory):
    return session_factory()
