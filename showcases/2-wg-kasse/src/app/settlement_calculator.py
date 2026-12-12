# Implements: REQ-18, CLS-SettlementCalculator
"""Deterministic greedy settle-up suggestions (at most n-1 transfers)."""


class SettlementCalculator:
    """Matches the largest debtor with the largest creditor until all balances are zero.

    Ties are broken alphabetically by member name, then by member id, so the
    result is deterministic. For n members with a non-zero balance the result
    contains at most n-1 transfers and leaves every member at zero.
    """

    def suggest_transfers(self, balances):
        debtors = []
        creditors = []
        for entry in balances or []:
            balance = int(entry.get("balance_rappen") or 0)
            name = str(entry.get("name") or "")
            member_id = entry.get("id")
            if balance < 0:
                debtors.append([-balance, name, member_id])
            elif balance > 0:
                creditors.append([balance, name, member_id])

        debtors.sort(key=lambda item: (-item[0], item[1], item[2]))
        creditors.sort(key=lambda item: (-item[0], item[1], item[2]))

        transfers = []
        debtor_index = 0
        creditor_index = 0
        while debtor_index < len(debtors) and creditor_index < len(creditors):
            debtor = debtors[debtor_index]
            creditor = creditors[creditor_index]
            amount = min(debtor[0], creditor[0])
            if amount > 0:
                transfers.append(
                    {
                        "from": debtor[2],
                        "from_name": debtor[1],
                        "to": creditor[2],
                        "to_name": creditor[1],
                        "amount": amount,
                    }
                )
                debtor[0] -= amount
                creditor[0] -= amount
            if debtor[0] == 0:
                debtor_index += 1
            if creditor[0] == 0:
                creditor_index += 1
        return transfers
