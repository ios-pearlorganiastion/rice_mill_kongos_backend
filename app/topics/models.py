from sqlalchemy import Boolean, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base_model import AuditMixin
from app.core.database import Base


class Topic(Base, AuditMixin):
    """
    Topic model for CRM navigation and module hierarchy.
    Main topics have parent_id=None.
    Sub-topics reference their parent topic via parent_id.
    """
    __tablename__ = "topics"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    slug: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    route: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, index=True)
    order_index: Mapped[int] = mapped_column(Integer, default=0, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)

    parent_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("topics.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )

    # Relationships
    parent = relationship("Topic", remote_side=[id], back_populates="sub_topics")
    sub_topics = relationship(
        "Topic",
        back_populates="parent",
        cascade="all, delete-orphan",
        order_by="Topic.order_index",
    )

