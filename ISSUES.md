# Issues

<!--
  Local issue tracker — plain markdown, no external tooling required.

  Usage:
  - Add new issues under "Open", using the next sequential ID.
  - Move an issue to "Closed" when resolved; add a Resolution line.
  - Reference issue IDs in commit messages, e.g. "Fixes #003: ..."
  - Keep labels to a small, consistent set (see below).

  Suggested labels: bug, feature, refactor, docs, chore, ux, perf
  Suggested priorities: high, medium, low
-->

## Open

<!-- Add new open issues above this line -->

## Closed

### [FEATURE] Add privacy fields to bookmarks and users
- **ID**: 005
- **Status**: closed
- **Closed**: 2026-12-28
- **Priority**: high
- **Labels**: feature
- **Opened**: 2026-12-28
- Description: Let users keep bookmarks private and hide their username on shared ones, with account-wide defaults. First step of ilc-api #021 and ilc-app #092.
  - `Bookmark`: add `shared: bool = False` (others can open the link) and `show_username: bool = False` (they see the owner's username).
  - `UserPublic`, and so `User`: add `share_bookmarks: bool = False` and `show_username: bool = False`, the defaults for new bookmarks. They don't affect bookmarks already saved.
  - `False` is always the private choice, so stored bookmarks and users without the fields load as private. No migration is needed.
  - The models only hold the values: `ilc-api` applies the defaults and enforces access.
  - Test the defaults, documents without the fields, and a `model_dump` round trip. Update the docstrings and `CHANGELOG.md`.
  - Needs a release before `ilc-api` and `ilc-app` can use it.
- Resolution: Fixed in `9006429`. Added `Bookmark.shared`, `Bookmark.show_username`, `UserPublic.share_bookmarks` and `UserPublic.show_username`, all defaulting to `False`, with tests, docs and a changelog entry under Unreleased.
  - Still needs a release before `ilc-api` (#021) and `ilc-app` (#092) can use it.

### [PERF] Finding a player's matches is slow
- **ID**: 001
- **Status**: closed
- **Closed**: 2026-12-26
- **Priority**: medium
- **Labels**: perf
- **Opened**: 2026-12-25
- Description: `League.matches(player=...)` tests `player in m.players()`, so `Match.players()` sorts the events and builds a de-duplicated player list for every match, with many `BasePlayer.__eq__` calls. `League.player_teams` and `League.events` are slowed too, as they call it. In `ilc-app` this contributes to blocking the event loop for 0.8 s when a player is loaded (ilc-app #088).
  - Proposed: add `Match.features(player) -> bool`, which checks the lineups and then the goals, cards and substitutions, stopping at the first match. Use it in `League.matches` and `League.update_player`.
  - Results must not change, including comparing names when both player IDs are 0. Test lineup-only, event-only, absent and zero-ID players.
  - In a trial on 10 fake seasons, three scans (match totals, `player_teams` and series names) fell from 364 ms to 76 ms with identical results.
  - Needs a release before `ilc-app` can use it.
- Resolution: Fixed in `cb2f27c`. Added `Match.features`, used by `League.matches` and `League.update_player`. Results are identical on 10 seeded fake seasons (3,528 matches). Median of 7 runs, 200 player searches, Python 3.13 (3.15):
  - `matches(player=...)`: 1,836 ms → 288 ms, 6.4x faster (2,830 → 403 ms, 7.0x).
  - `player_teams`: 1,856 ms → 300 ms, 6.2x (2,840 → 414 ms, 6.9x).
  - `events`: 1,933 ms → 371 ms, 5.2x (2,944 → 515 ms, 5.7x).
  - `update_player`: 1,878 ms → 307 ms, 6.1x (2,856 → 430 ms, 6.6x).
  - Still needs a release before `ilc-app` can use it.

### [PERF] Parsing leagues spends most of its time in garbage collection
- **ID**: 002
- **Status**: closed
- **Closed**: 2026-12-26
- **Priority**: high
- **Labels**: perf
- **Opened**: 2026-12-26
- Description: Validating a `League` creates a very large number of small objects, which triggers repeated full garbage collections. `ilc-app` parses every response with `League(**doc) for doc in r.json()` inside async handlers, and `ilc-api` builds `League(**doc)` in its league, team, h2h and player routes, so both block their event loops. This is probably a larger part of ilc-app #088 than #001.
  - In a trial on 10 fake seasons (2,732 matches, 12.7 MB of JSON), `json.loads` plus `League(**doc)` took 637 ms on Python 3.15 and 538 ms on 3.13. With garbage collection paused it took 124 ms and 121 ms.
  - Validating the JSON directly with `TypeAdapter(list[League]).validate_json` took 415 ms, or about 80 ms with collection paused.
  - Proposed: add a helper that parses a JSON list of leagues with a shared `TypeAdapter`, for `ilc-app` to use on `r.content`. `ilc-api` reads dicts from MongoDB, so only the garbage collection saving applies there.
  - Decide whether the helper pauses collection or the consumers do. `gc.disable()` affects the whole process, so it must be restored in a `finally`, only if it was enabled before, and be safe with threads.
  - Results and validation errors must not change. Measure peak memory as well as time.
  - Needs a release before `ilc-app` can use the helper.
- Resolution: Fixed in `11daf87`. Added `parse_leagues` (`validate_json` with collection paused; invalid input is re-run through `League(**doc)` so exceptions are identical) and `gc_paused`, a public, thread-safe context manager for consumers that build from dicts. The package pauses collection, so consumers don't call `gc.disable()` themselves. Results are identical on 10 seeded fake seasons (3,528 matches, 17 MB of JSON). Median of 15 runs, Python 3.13 (3.15):
  - `ilc-app` path (`json.loads` + `League(**doc)` → `parse_leagues`): 802 → 225 ms, 3.6x faster (978 → 114 ms, 8.6x).
  - `ilc-api` path (`League(**doc)` from dicts → inside `gc_paused`): 645 → 200 ms, 3.2x (753 → 88 ms, 8.6x).
  - Part of the collection is deferred, not avoided. Including 200,000 later allocations in each run, the saving is smaller: `ilc-app` path 925 → 656 ms, 29% less (1,062 → 673 ms, 37%); `ilc-api` path 831 → 688 ms, 17% (882 → 754 ms, 15%). The parse figures are the time the event loop is blocked by the call itself.
  - Peak memory: `ilc-app` path traced peak 280 → 192 MiB (288 → 201), peak RSS growth 317 → 302 MiB (322 → 307). The `ilc-api` path is unchanged.
  - Still needs a release, and changes in `ilc-app` and `ilc-api` to call these.

### [PERF] `League.match_players` is quadratic
- **ID**: 003
- **Status**: closed
- **Closed**: 2026-12-26
- **Priority**: high
- **Labels**: perf
- **Opened**: 2026-12-26
- Description: `League.match_players()` tests `p not in players` against a growing list, so every appearance is compared with up to every player in the league through `BasePlayer.__eq__`. `ilc-api` calls it without a team for each `/league/{league_id}/{year}` request, blocking the event loop for about 0.1 s for an 18-team season. It also slows the `ilc-app` tests (ilc-app #030).
  - Proposed: track seen players in a set keyed by `player_id`, or by `name` when the ID is 0, which matches `BasePlayer.__eq__`. Put the key in one private helper shared with #004. Don't add `BasePlayer.__hash__`, as players are mutable.
  - Results must not change, including the order and which name variant is kept (the first). Test zero-ID players and name variants.
  - In a trial on 10 fake seasons, unfiltered calls fell from 893 ms to 72 ms with identical results, or to 40 ms with #004 as well. Calls for one team gain little (7.8 ms to 5.1 ms).
  - Consumers need no code changes, only the new release.
- Resolution: Fixed in `9b0af61`. `League.match_players` now keeps players in a dict keyed by the private `_player_key` helper, keeping the order and the first name variant. Results are identical on 10 seeded fake seasons (3,528 matches). Median of 7 runs, one call per season, Python 3.13 (3.15):
  - Unfiltered: 1,247 → 99 ms, 12.6x faster (2,021 → 146 ms, 13.9x). That is about 10 ms a season on 3.13.
  - One team: 9.9 → 6.7 ms, 1.5x (14.4 → 9.3 ms, 1.5x).
  - Consumers need only the new release.

### [PERF] `Match.players` compares every event player with the whole list
- **ID**: 004
- **Status**: closed
- **Closed**: 2026-12-26
- **Priority**: low
- **Labels**: perf
- **Opened**: 2026-12-26
- Description: `Match.players()` tests `player not in p` for every player in every event, scanning up to the full list of lineup players each time. It is called for every match by `League.match_players` (#003), and by the `ilc-api` player route and `_load_player` in `ilc-app`.
  - Proposed: use the same set of seen keys as #003. Lineup players must still be returned as they are, without removing duplicates, and events must stay in time order.
  - In a trial on 10 fake seasons, calling it for all 2,732 matches fell from 69 ms to 36 ms with identical results.
  - Callers that only ask whether one player features should use `Match.features` (#001) instead.
- Resolution: Fixed in `61ab82c`. `Match.players` now tracks seen players with the `_player_key` helper shared with #003. Lineup players are still returned as they are, and events stay in time order. Results are identical on 10 seeded fake seasons (3,528 matches). Median of 7 runs, all matches, Python 3.13 (3.15):
  - `Match.players()`: 94 → 48 ms, 2.0x faster (138 → 62 ms, 2.2x).
  - `Match.players(team=...)`: 56 → 46 ms, 1.2x (77 → 59 ms, 1.3x).
  - `League.match_players()`, on top of #003: 99 → 53 ms, 1.9x (146 → 70 ms, 2.1x). With both fixes it is 23x faster than before (1,247 → 53 ms; 29x on 3.15).
