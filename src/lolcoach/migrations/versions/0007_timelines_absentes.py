"""Timelines absentes : Riot répond 404 pour certaines parties, à chaque demande. Le
complément des timelines les redemandait à chaque passage ; elles prenaient la place des
parties plus anciennes. Après 3 réponses 404, une partie n'est plus redemandée.

Les parties déjà collectées partent de 0 : chacune sera redemandée au plus 3 fois.

Révision : 0007
Précédente : 0006
"""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("matches") as batch:
        batch.add_column(sa.Column("timeline_absences", sa.SmallInteger, nullable=False,
                                   server_default="0"))


def downgrade() -> None:
    with op.batch_alter_table("matches") as batch:
        batch.drop_column("timeline_absences")
