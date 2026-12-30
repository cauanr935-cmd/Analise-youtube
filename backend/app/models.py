from datetime import UTC, date, datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

EMBEDDING_DIM = 768


def utcnow() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    type_annotation_map = {datetime: DateTime(timezone=True)}


def video_fk() -> Mapped[str]:
    return mapped_column(ForeignKey("videos.id", ondelete="CASCADE"), primary_key=True)


class Channel(Base):
    __tablename__ = "channels"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    title: Mapped[str] = mapped_column(Text)
    subscribers: Mapped[int | None] = mapped_column(BigInteger)
    niche: Mapped[str | None] = mapped_column(String(64))
    language: Mapped[str] = mapped_column(String(16), default="pt-BR")
    uploads_playlist_id: Mapped[str | None] = mapped_column(String(64))
    fetched_at: Mapped[datetime] = mapped_column(default=utcnow, index=True)


class Video(Base):
    __tablename__ = "videos"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    channel_id: Mapped[str] = mapped_column(ForeignKey("channels.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text, default="")
    hashtags: Mapped[list] = mapped_column(JSONB, default=list)
    tags: Mapped[list] = mapped_column(JSONB, default=list)
    duration_s: Mapped[int] = mapped_column(Integer)
    category_id: Mapped[str | None] = mapped_column(String(8))
    published_at: Mapped[datetime] = mapped_column(index=True)
    thumbnail_url: Mapped[str] = mapped_column(Text, default="")
    title_hash: Mapped[str | None] = mapped_column(String(64))
    thumb_hash: Mapped[str | None] = mapped_column(String(64))
    changed: Mapped[bool] = mapped_column(Boolean, default=False)
    fetched_at: Mapped[datetime] = mapped_column(default=utcnow, index=True)


class VideoStat(Base):
    __tablename__ = "video_stats"
    __table_args__ = (UniqueConstraint("video_id", "collected_on"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    video_id: Mapped[str] = mapped_column(ForeignKey("videos.id", ondelete="CASCADE"), index=True)
    collected_at: Mapped[datetime] = mapped_column(default=utcnow)
    collected_on: Mapped[date] = mapped_column(Date)
    day_mark: Mapped[int | None] = mapped_column(Integer)
    views: Mapped[int | None] = mapped_column(BigInteger)
    likes: Mapped[int | None] = mapped_column(BigInteger)
    comments: Mapped[int | None] = mapped_column(BigInteger)


class ThumbFeatures(Base):
    __tablename__ = "thumb_features"
    video_id: Mapped[str] = video_fk()
    extractor_version: Mapped[str] = mapped_column(String(32))
    features: Mapped[dict] = mapped_column(JSONB)
    embedding = mapped_column(Vector(EMBEDDING_DIM), nullable=True)


class TitleFeatures(Base):
    __tablename__ = "title_features"
    video_id: Mapped[str] = video_fk()
    extractor_version: Mapped[str] = mapped_column(String(32))
    features: Mapped[dict] = mapped_column(JSONB)
    embedding = mapped_column(Vector(EMBEDDING_DIM), nullable=True)


class DerivedMetric(Base):
    __tablename__ = "derived_metrics"
    video_id: Mapped[str] = video_fk()
    channel_normal: Mapped[float] = mapped_column(Float)
    multiplier: Mapped[float] = mapped_column(Float)
    likes_per_k: Mapped[float | None] = mapped_column(Float)
    comments_per_k: Mapped[float | None] = mapped_column(Float)
    basis: Mapped[str] = mapped_column(String(16))  # "total" ou "day28"
    formula_version: Mapped[str] = mapped_column(String(16))
    computed_at: Mapped[datetime] = mapped_column(default=utcnow)


class Pattern(Base):
    __tablename__ = "patterns"
    signature: Mapped[str] = mapped_column(String(200), primary_key=True)
    kind: Mapped[str] = mapped_column(String(16))
    name: Mapped[str] = mapped_column(Text)
    custom_name: Mapped[str | None] = mapped_column(Text)
    niche: Mapped[str] = mapped_column(String(64), default="", primary_key=True)
    size_band: Mapped[str] = mapped_column(String(32), default="", primary_key=True)
    median_multiplier: Mapped[float] = mapped_column(Float)
    lift: Mapped[float] = mapped_column(Float)
    ci_low: Mapped[float] = mapped_column(Float)
    ci_high: Mapped[float] = mapped_column(Float)
    n_videos: Mapped[int] = mapped_column(Integer)
    n_channels: Mapped[int] = mapped_column(Integer)
    examples: Mapped[list] = mapped_column(JSONB, default=list)
    computed_at: Mapped[datetime] = mapped_column(default=utcnow)


class Evaluation(Base):
    __tablename__ = "evaluations"
    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    request: Mapped[dict] = mapped_column(JSONB)
    result: Mapped[dict] = mapped_column(JSONB)
    published_video_id: Mapped[str | None] = mapped_column(String(32))
    published_at: Mapped[datetime | None]
    actual: Mapped[dict] = mapped_column(JSONB, default=dict)  # {"1": {...}, "28": {...}}


class QuotaLog(Base):
    __tablename__ = "quota_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    day: Mapped[date] = mapped_column(Date, index=True)  # dia no fuso do Pacífico
    bucket: Mapped[str] = mapped_column(String(16))
    method: Mapped[str] = mapped_column(String(32))
    units: Mapped[int] = mapped_column(Integer)


class JobRun(Base):
    __tablename__ = "job_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    job: Mapped[str] = mapped_column(String(64))
    started_at: Mapped[datetime] = mapped_column(default=utcnow)
    ok: Mapped[bool] = mapped_column(Boolean)
    detail: Mapped[str] = mapped_column(Text, default="")
