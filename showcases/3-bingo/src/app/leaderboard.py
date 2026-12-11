# Implements: REQ-16, REQ-17
class LeaderboardEntry:
    def __init__(self, nickname, bingo_count, latest_bingo_at):
        self.nickname = nickname
        self.bingo_count = bingo_count
        self.latest_bingo_at = latest_bingo_at

    def _to_dict(self):
        return {
            "nickname": self.nickname,
            "bingo_count": self.bingo_count,
            "latest_bingo_at": self.latest_bingo_at,
        }


class Leaderboard:
    def __init__(self):
        self._entries = []

    def update(self, players):
        entries = [
            LeaderboardEntry(
                player.nickname,
                player.bingo_count(),
                player.latest_bingo_time(),
            )
            for player in players
        ]
        entries.sort(
            key=lambda entry: (
                -entry.bingo_count,
                entry.latest_bingo_at
                if entry.latest_bingo_at is not None
                else float("inf"),
            )
        )
        self._entries = entries
        return entries

    def entries(self):
        return list(self._entries)
