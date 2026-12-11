# Implements: REQ-8, REQ-10, REQ-15, REQ-16, REQ-17, REQ-28
class GamePlayer:
    def __init__(self, nickname, card):
        self.nickname = nickname
        self.card = card
        self.bingos = []

    def record_bingos(self, new_bingos):
        for bingo in new_bingos:
            self.bingos.append(bingo)
        return len(self.bingos)

    def bingo_count(self):
        return len(self.bingos)

    def latest_bingo_time(self):
        if not self.bingos:
            return None
        return max(bingo.completed_at for bingo in self.bingos)
