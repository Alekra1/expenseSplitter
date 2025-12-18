from typing import List, Dict, Tuple

def calculate_settlements(participants: List[Dict[str, float]]) -> List[str]:
    """
    Calculates who owes whom to minimize transactions.
    Input: [{'name': 'Alex', 'paid': 20.0}, ...]
    Output: ['Alex owes Bob $15.00', ...]
    """
    if not participants:
        return []

    total_spent = sum(p['paid'] for p in participants)
    avg_spent = total_spent / len(participants)

    balances = []
    for p in participants:
        balances.append({'name': p['name'], 'balance': p['paid'] - avg_spent})

    # Sort by balance (ascending): Debtors first, Creditors last
    balances.sort(key=lambda x: x['balance'])

    settlements = []
    i = 0
    j = len(balances) - 1

    while i < j:
        debtor = balances[i]
        creditor = balances[j]

        # Ignore small residuals
        if abs(debtor['balance']) < 0.01:
            i += 1
            continue
        if abs(creditor['balance']) < 0.01:
            j -= 1
            continue

        amount = min(abs(debtor['balance']), creditor['balance'])
        
        settlements.append(f"{debtor['name']} owes {creditor['name']} ${amount:.2f}")

        balances[i]['balance'] += amount
        balances[j]['balance'] -= amount
        
        # Debtor is settled
        if abs(balances[i]['balance']) < 0.01:
            i += 1
        # Creditor is settled
        if abs(balances[j]['balance']) < 0.01:
            j -= 1

    return settlements
