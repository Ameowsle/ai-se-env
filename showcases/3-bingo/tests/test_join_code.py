'''Tests for join code generation (REQ-3).'''

from app.generators import JoinCodeGenerator

AMBIGUOUS = set('0O1I')


def test_req_3_join_code_is_short_and_unambiguous():
    '''REQ-3: join codes are at most 8 characters from an unambiguous alphabet.'''
    generator = JoinCodeGenerator()

    codes = [generator.generate(set()) for _ in range(300)]

    for code in codes:
        assert 0 < len(code) <= 8
        assert code == code.upper()
        assert code.isalnum()
        assert not (set(code) & AMBIGUOUS)


def test_req_3_join_codes_do_not_repeat_among_open_games():
    '''REQ-3 / REQ-2: generated codes never collide with an open code.'''
    generator = JoinCodeGenerator()
    open_codes = set()

    for _ in range(200):
        code = generator.generate(open_codes)
        assert code not in open_codes
        open_codes.add(code)

    assert len(open_codes) == 200


def test_req_3_generator_avoids_the_codes_that_are_already_in_use():
    '''REQ-3: the only remaining free code is returned when all others are taken.'''
    generator = JoinCodeGenerator()
    generator.ALPHABET = 'ABC'
    generator.LENGTH = 1

    assert generator.generate({'A', 'B'}) == 'C'


def test_req_3_generated_codes_are_accepted_case_insensitively_by_the_service():
    '''REQ-3: a generated code can be entered in any case.'''
    import pytest

    from app.errors import WordListError
    from app.game_service import GameService

    topic = 'software-engineering'
    words = [f'Buzzword {i}' for i in range(1, 31)]

    class Client:
        def get_topics(self):
            return [topic]

        def fetch_words(self, requested):
            if requested != topic:
                raise WordListError('unknown topic')
            return list(words)

    service = GameService(word_list_client=Client())
    created = service.create_game(topic)
    code = created['join_code']

    joined = service.join_game(code.lower(), 'alice')
    assert joined['player_count'] == 1

    with pytest.raises(Exception):
        service.join_game(code.upper().replace(code.upper()[0], 'X'), 'bob')
