# Implements: REQ-14, REQ-15, CLS-ExpenseRepository
"""Persistence for expenses and their per-participant shares."""


class ExpenseRepository:
    def __init__(self, db):
        self.db = db

    def list_expenses(self):
        rows = self.db.query(self._select_sql() + " ORDER BY e.date DESC, e.id DESC")
        shares = self._shares_by_expense()
        return [self._build_expense(row, shares.get(row["id"], [])) for row in rows]

    def get_expense(self, expense_id):
        rows = self.db.query(self._select_sql() + " WHERE e.id = ?", (expense_id,))
        if not rows:
            return None
        shares = self._shares_by_expense(expense_id)
        return self._build_expense(rows[0], shares.get(expense_id, []))

    def insert_expense(self, payer_id, amount_rappen, description, date, shares):
        expense_id = self.db.execute(
            "INSERT INTO expenses (payer_id, amount_rappen, description, date) "
            "VALUES (?, ?, ?, ?)",
            (payer_id, amount_rappen, description, date),
        )
        for member_id, share_rappen in shares.items():
            self.db.execute(
                "INSERT INTO expense_participants (expense_id, member_id, share_rappen) "
                "VALUES (?, ?, ?)",
                (expense_id, member_id, share_rappen),
            )
        return self.get_expense(expense_id)

    def delete_expense(self, expense_id):
        self.db.execute("DELETE FROM expense_participants WHERE expense_id = ?", (expense_id,))
        deleted = self.db.execute("DELETE FROM expenses WHERE id = ?", (expense_id,))
        return deleted > 0

    def _select_sql(self):
        return (
            "SELECT e.id AS id, e.payer_id AS payer_id, p.name AS payer_name, "
            "e.amount_rappen AS amount_rappen, e.description AS description, "
            "e.date AS date, e.created_at AS created_at "
            "FROM expenses e JOIN members p ON p.id = e.payer_id"
        )

    def _shares_by_expense(self, expense_id=None):
        sql = (
            "SELECT ep.expense_id AS expense_id, ep.member_id AS member_id, "
            "m.name AS name, ep.share_rappen AS share_rappen "
            "FROM expense_participants ep JOIN members m ON m.id = ep.member_id"
        )
        params = ()
        if expense_id is None:
            sql += " ORDER BY ep.expense_id, m.name"
        else:
            sql += " WHERE ep.expense_id = ? ORDER BY m.name"
            params = (expense_id,)
        grouped = {}
        for row in self.db.query(sql, params):
            grouped.setdefault(row["expense_id"], []).append(
                {
                    "id": row["member_id"],
                    "member_id": row["member_id"],
                    "name": row["name"],
                    "share_rappen": row["share_rappen"],
                }
            )
        return grouped

    def _build_expense(self, row, participants):
        return {
            "id": row["id"],
            "payer": {"id": row["payer_id"], "name": row["payer_name"]},
            "payer_id": row["payer_id"],
            "payer_name": row["payer_name"],
            "amount_rappen": row["amount_rappen"],
            "amount": round(row["amount_rappen"] / 100, 2),
            "description": row["description"],
            "date": row["date"],
            "created_at": row["created_at"],
            "participants": participants,
        }
