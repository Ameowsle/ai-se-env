# Implements: REQ-20, CLS-SettlementRepository
"""Persistence for recorded repayments between members."""


class SettlementRepository:
    def __init__(self, db):
        self.db = db

    def list_settlements(self):
        rows = self.db.query(self._select_sql() + " ORDER BY s.date DESC, s.id DESC")
        return [self._build_settlement(row) for row in rows]

    def insert_settlement(self, from_id, to_id, amount_rappen, date):
        settlement_id = self.db.execute(
            "INSERT INTO settlements (from_id, to_id, amount_rappen, date) VALUES (?, ?, ?, ?)",
            (from_id, to_id, amount_rappen, date),
        )
        rows = self.db.query(self._select_sql() + " WHERE s.id = ?", (settlement_id,))
        return self._build_settlement(rows[0])

    def delete_settlement(self, settlement_id):
        deleted = self.db.execute("DELETE FROM settlements WHERE id = ?", (settlement_id,))
        return deleted > 0

    def _select_sql(self):
        return (
            "SELECT s.id AS id, s.from_id AS from_id, f.name AS from_name, "
            "s.to_id AS to_id, t.name AS to_name, s.amount_rappen AS amount_rappen, "
            "s.date AS date, s.created_at AS created_at "
            "FROM settlements s "
            "JOIN members f ON f.id = s.from_id "
            "JOIN members t ON t.id = s.to_id"
        )

    def _build_settlement(self, row):
        return {
            "id": row["id"],
            "from": {"id": row["from_id"], "name": row["from_name"]},
            "from_id": row["from_id"],
            "from_name": row["from_name"],
            "to": {"id": row["to_id"], "name": row["to_name"]},
            "to_id": row["to_id"],
            "to_name": row["to_name"],
            "amount_rappen": row["amount_rappen"],
            "amount": round(row["amount_rappen"] / 100, 2),
            "date": row["date"],
            "created_at": row["created_at"],
        }
