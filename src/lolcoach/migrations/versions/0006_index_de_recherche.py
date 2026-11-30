"""Index sur les colonnes filtrées par les requêtes courantes : joueurs à collecter (rang,
date de dernière collecte), parties classées solo, parties sans timeline, propositions de
l'IA à examiner, erreurs d'une partie.

L'index (puuid, code) des erreurs est remplacé par (puuid, match_id) : aucune requête ne
filtre sur le code, toutes cherchent les erreurs d'un joueur dans une ou plusieurs parties.

Révision : 0006
Précédente : 0005
"""

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index("ix_players_tier", "players", ["tier"])
    op.create_index("ix_players_last_fetched_at", "players", ["last_fetched_at"])
    op.create_index("ix_matches_queue_id", "matches", ["queue_id"])
    op.create_index("ix_matches_has_timeline_creation", "matches",
                    ["has_timeline", "game_creation"])
    op.create_index("ix_error_proposals_puuid_status", "error_proposals", ["puuid", "status"])
    op.create_index("ix_error_occurrences_puuid_match", "error_occurrences",
                    ["puuid", "match_id"])
    op.drop_index("ix_error_occurrences_puuid_code", "error_occurrences")


def downgrade() -> None:
    op.create_index("ix_error_occurrences_puuid_code", "error_occurrences", ["puuid", "code"])
    op.drop_index("ix_error_occurrences_puuid_match", "error_occurrences")
    op.drop_index("ix_error_proposals_puuid_status", "error_proposals")
    op.drop_index("ix_matches_has_timeline_creation", "matches")
    op.drop_index("ix_matches_queue_id", "matches")
    op.drop_index("ix_players_last_fetched_at", "players")
    op.drop_index("ix_players_tier", "players")
