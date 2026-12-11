**Injected bugs: 10 of 10 caught by the generated tests**

| Bug | Caught | Failing tests |
|---|---|---|
| `src/app/bingo_card.py:31  for word in words or []:  →  for word in words and []:` | yes | test_req_22_close_requires_the_host_token, test_req_23_closed_game_rejects_joins_but_keeps_the_leaderboard, test_req_1_create_game_without_an_account, test_req_5_words_come_from_the_selected_topic |
| `src/app/bingo_card.py:101  if len(row) == self.SIZE:  →  if len(row) != self.SIZE:` | yes | test_req_10_card_is_5x5_with_24_distinct_words_and_free_centre |
| `src/app/bingo_card.py:159  lines.append(("row", row, [row * self.SIZE + col for col in range(self.SIZE)]))  →  lines.append(("row", row, [row * self.SIZE - col for col in range(self.SIZE)]))` | yes | test_req_23_closed_game_rejects_joins_but_keeps_the_leaderboard, test_req_27_marks_and_bingos_do_not_leak_between_games, test_req_11_free_centre_counts_for_bingo, test_req_16_leaderboard_entry_shows_nickname_and_bingo_count |
| `src/app/game.py:116  if not key or key not in self._players:  →  if not key and key not in self._players:` | yes | test_req_27_players_are_only_visible_in_their_own_game, test_req_9_game_is_limited_to_200_players, test_req_13_rejects_marks_from_players_who_did_not_join |
| `src/app/leaderboard.py:31  -entry.bingo_count,  →  +entry.bingo_count,` | yes | test_req_16_players_are_ranked_by_bingo_count, test_req_16_ties_are_broken_by_the_earlier_latest_bingo, test_req_16_leaderboard_ordering_rule, test_req_16_snapshot_exposes_player_count_and_leaderboard |
| `src/app/main.py:49  if method == "GET" and path == "/topics":  →  if method != "GET" and path == "/topics":` | yes | test_req_19_full_json_flow_over_http |
| `src/app/main.py:60  if len(parts) == 2 and method == "GET":  →  if len(parts) == 2 or method == "GET":` | yes | test_req_19_full_json_flow_over_http |
| `src/app/main.py:80  if action == "mark" and method in ("POST", "PUT"):  →  if action != "mark" and method in ("POST", "PUT"):` | yes | test_req_19_full_json_flow_over_http, test_req_19_http_error_mapping |
| `src/app/main.py:101  if action == "close" and method == "POST":  →  if action == "close" and method != "POST":` | yes | test_req_19_full_json_flow_over_http, test_req_19_http_error_mapping |
| `src/app/word_list_client.py:34  path = "/topics/" + urllib.parse.quote(str(topic), safe="") + "/words"  →  path = "/topics/" + urllib.parse.quote(str(topic), safe="") - "/words"` | yes | test_req_4_words_are_served_per_topic, test_req_4_unknown_topic_raises_a_word_list_error, test_req_4_word_list_service_exposes_topics_and_words, test_req_5_game_creation_uses_the_local_json_word_list |
