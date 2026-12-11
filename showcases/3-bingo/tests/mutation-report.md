**Injected bugs: 7 of 10 caught by the generated tests**

| Bug | Caught | Failing tests |
|---|---|---|
| `src/app/card.py:20  pool = list(dict.fromkeys(words or []))  →  pool = list(dict.fromkeys(words and []))` | yes | test_req_7_card_build_creates_5x5_card_with_free_centre, test_req_8_card_has_no_duplicate_words, test_req_8_card_build_deduplicates_input_words, test_req_3_finished_join_code_is_rejected_with_readable_error |
| `src/app/card.py:35  return word is not None and word in self.squares  →  return word is not None or word in self.squares` | yes | test_req_7_contains_word_but_not_free_centre, test_req_10_mark_for_word_not_on_card_is_rejected |
| `src/app/card.py:47  return True  →  return False` | yes | test_req_11_every_full_row_column_and_diagonal_is_a_bingo, test_req_11_free_centre_counts_as_marked, test_req_11_diagonal_bingo_is_verified |
| `src/app/card.py:50  return False  →  return True` | yes | test_req_11_incomplete_line_is_not_a_bingo, test_req_3_finished_join_code_is_rejected_with_readable_error, test_req_11_and_req_12_first_bingo_declares_winner_and_finishes_round, test_req_11_free_centre_counts_for_a_column_bingo |
| `src/app/game.py:79  return (nickname or "").strip().casefold()  →  return (nickname and "").strip().casefold()` | yes | test_req_24_find_player_is_case_insensitive_and_returns_same_session, test_req_21_supports_200_players_in_one_game |
| `src/app/game_service.py:99  while True:  →  while False:` | yes | test_req_1_host_opens_game_and_receives_join_code, test_req_2_player_joins_with_code_and_nickname_without_account, test_req_3_closed_join_code_is_rejected_with_readable_error, test_req_3_finished_join_code_is_rejected_with_readable_error |
| `src/app/main.py:62  path = parsed.path or "/"  →  path = parsed.path and "/"` | **no** |  |
| `src/app/main.py:106  nickname = (query.get("nickname") or [""])[0]  →  nickname = (query.get("nickname") and [""])[0]` | **no** |  |
| `src/app/main.py:179  print("Lecture Bingo running on http://%s:%d" % (args.host, args.port), flush=True)  →  print("Lecture Bingo running on http://%s:%d" % (args.host, args.port), flush=False)` | **no** |  |
| `src/app/word_list_service.py:27  "word_count": len(data.get("words") or []),  →  "word_count": len(data.get("words") and []),` | yes | test_req_6_serves_topics_as_json_read_from_files |

A bug that no test catches points to a missing or too weak test.
