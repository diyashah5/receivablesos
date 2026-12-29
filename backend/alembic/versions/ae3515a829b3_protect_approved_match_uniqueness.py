
"""protect approved match uniqueness

Revision ID: ae3515a829b3
Revises: 5d2664460260
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "ae3515a829b3"
down_revision: Union[str, Sequence[str], None] = "5d2664460260"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Store the bank credit and receipt directly on approval events.
    op.add_column(
        "review_event",
        sa.Column("bank_transaction_id", sa.Integer(), nullable=True),
    )
    op.add_column(
        "review_event",
        sa.Column("tally_receipt_id", sa.Integer(), nullable=True),
    )

    op.create_foreign_key(
        "fk_review_event_bank_transaction",
        "review_event",
        "bank_transaction",
        ["bank_transaction_id"],
        ["id"],
    )
    op.create_foreign_key(
        "fk_review_event_tally_receipt",
        "review_event",
        "tally_receipt",
        ["tally_receipt_id"],
        ["id"],
    )

    # Backfill existing approvals using their linked suggestions.
    op.execute(
        """
        UPDATE review_event AS re
        SET
            bank_transaction_id = ms.bank_transaction_id,
            tally_receipt_id = ms.tally_receipt_id
        FROM match_suggestion AS ms
        WHERE re.match_suggestion_id = ms.id
          AND re.event_type = 'approved'
        """
    )

    # A bank credit can appear in only one approved event.
    op.create_index(
        "uq_review_event_approved_bank_transaction",
        "review_event",
        ["bank_transaction_id"],
        unique=True,
        postgresql_where=sa.text(
            "event_type = 'approved'"
        ),
    )

    # A Tally receipt can appear in only one approved event.
    op.create_index(
        "uq_review_event_approved_tally_receipt",
        "review_event",
        ["tally_receipt_id"],
        unique=True,
        postgresql_where=sa.text(
            "event_type = 'approved'"
        ),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_review_event_approved_tally_receipt",
        table_name="review_event",
    )
    op.drop_index(
        "uq_review_event_approved_bank_transaction",
        table_name="review_event",
    )

    op.drop_constraint(
        "fk_review_event_tally_receipt",
        "review_event",
        type_="foreignkey",
    )
    op.drop_constraint(
        "fk_review_event_bank_transaction",
        "review_event",
        type_="foreignkey",
    )

    op.drop_column("review_event", "tally_receipt_id")
    op.drop_column("review_event", "bank_transaction_id")
