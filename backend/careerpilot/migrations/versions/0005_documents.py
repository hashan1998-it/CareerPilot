"""documents

Revision ID: 0005
Revises: 0004
"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("documents", schema=None) as batch_op:
        batch_op.add_column(sa.Column("origin", sa.String(), nullable=False))
        batch_op.add_column(sa.Column("changes_json", sa.JSON(), nullable=True))
        batch_op.add_column(sa.Column("created_at", sa.DateTime(), nullable=False))
        batch_op.drop_column("docx_path")
        batch_op.drop_column("pdf_path")
        # No version of the app has written to this table yet, so it is empty.
        batch_op.create_check_constraint(
            batch_op.f("ck_documents_origin"), "origin IN ('profile', 'codex', 'edited')"
        )


def downgrade() -> None:
    with op.batch_alter_table("documents", schema=None) as batch_op:
        batch_op.drop_constraint(batch_op.f("ck_documents_origin"), type_="check")
        batch_op.add_column(sa.Column("pdf_path", sa.VARCHAR(), nullable=True))
        batch_op.add_column(sa.Column("docx_path", sa.VARCHAR(), nullable=True))
        batch_op.drop_column("created_at")
        batch_op.drop_column("changes_json")
        batch_op.drop_column("origin")
