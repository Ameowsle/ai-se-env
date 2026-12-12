'''Tests for the 5x5 Card (requirements REQ-7, REQ-8, REQ-11).'''

from app.card import Card, CENTRE, SIZE

WORDS = ['word%02d' % index for index in range(30)]


def _known_card():
    squares = ['w%d' % index for index in range(SIZE * SIZE)]
    squares[CENTRE] = None
    return Card(squares)


def _line_words(card, indices):
    return [card.squares[index] for index in indices if card.squares[index] is not None]


def test_req_7_card_build_creates_5x5_card_with_free_centre():
    '''REQ-7: The game service shall generate for each joining player a random 5x5 card filled with words from the selected topic's word list, with a free centre field.'''
    card = Card.build(WORDS)
    assert len(card.squares) == SIZE * SIZE
    assert card.squares[CENTRE] is None
    assert sum(1 for word in card.squares if word is not None) == 24
    assert all(word in WORDS for word in card.squares if word is not None)


def test_req_7_contains_word_but_not_free_centre():
    '''REQ-7/REQ-10: only real words are on the card; the free centre is not a word.'''
    card = _known_card()
    assert card.contains('w0') is True
    assert card.contains(None) is False
    assert card.contains('not-on-card') is False


def test_req_8_card_has_no_duplicate_words():
    '''REQ-8: The game service shall not place the same word more than once on a single card.'''
    card = Card.build(WORDS)
    placed = [word for word in card.squares if word is not None]
    assert len(placed) == len(set(placed))


def test_req_8_card_build_deduplicates_input_words():
    '''REQ-8: duplicated words in the topic do not become duplicates on the card.'''
    card = Card.build(['same', 'same', 'other', 'other'] + WORDS)
    placed = [word for word in card.squares if word is not None]
    assert len(placed) == len(set(placed))


def test_req_11_every_full_row_column_and_diagonal_is_a_bingo():
    '''REQ-11: The game service shall check bingos authoritatively, where a bingo is a completely marked row, column or diagonal of the player's card (free centre counts as marked).'''
    card = _known_card()
    lines = []
    for row in range(SIZE):
        lines.append([row * SIZE + col for col in range(SIZE)])
    for col in range(SIZE):
        lines.append([row * SIZE + col for row in range(SIZE)])
    lines.append([index * SIZE + index for index in range(SIZE)])
    lines.append([index * SIZE + (SIZE - 1 - index) for index in range(SIZE)])
    for line in lines:
        assert card.is_bingo(_line_words(card, line)) is True


def test_req_11_free_centre_counts_as_marked():
    '''REQ-11: the free centre square counts as marked for lines through the centre.'''
    card = _known_card()
    assert card.is_bingo(_line_words(card, [10, 11, 12, 13, 14])) is True
    assert card.is_bingo(_line_words(card, [2, 7, 12, 17, 22])) is True
    assert card.is_bingo(_line_words(card, [0, 6, 12, 18, 24])) is True
    assert card.is_bingo(_line_words(card, [4, 8, 12, 16, 20])) is True


def test_req_11_incomplete_line_is_not_a_bingo():
    '''REQ-11: an incomplete row, column or diagonal is not a bingo.'''
    card = _known_card()
    assert card.is_bingo(_line_words(card, range(5))[:-1]) is False
    assert card.is_bingo(_line_words(card, [2, 7, 12, 17, 22])[:-1]) is False
    assert card.is_bingo(_line_words(card, [0, 6, 12, 18, 24])[:-1]) is False
    assert card.is_bingo([]) is False
