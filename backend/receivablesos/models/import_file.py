
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from receivablesos.db.base import Base


class ImportFile(Base):
    __tablename__ = "import_file"

    __table_args__ = (
        CheckConstraint(
            "file_kind IN ('tally_daybook', 'bank_csv')",
            name="ck_import_file_kind",
        ),
        CheckConstraint(
            "row_count >= 0",
            name="ck_import_file_row_count",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    file_kind: Mapped[str] = mapped_column(String(20), nullable=False)
    original_name: Mapped[str] = mapped_column(String(255), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    imported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    row_count: Mapped[int] = mapped_column(Integer, nullable=False)
