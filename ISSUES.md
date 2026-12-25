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

### [PERF] Finding a player's matches is slow
- **ID**: 001
- **Status**: open
- **Priority**: medium
- **Labels**: perf
- **Opened**: 2026-12-25
- Description: `League.matches(player=...)` tests `player in m.players()`, so `Match.players()` sorts the events and builds a de-duplicated player list for every match, with many `BasePlayer.__eq__` calls. `League.player_teams` and `League.events` are slowed too, as they call it. In `ilc-app` this contributes to blocking the event loop for 0.8 s when a player is loaded (ilc-app #088).
  - Proposed: add `Match.features(player) -> bool`, which checks the lineups and then the goals, cards and substitutions, stopping at the first match. Use it in `League.matches` and `League.update_player`.
  - Results must not change, including comparing names when both player IDs are 0. Test lineup-only, event-only, absent and zero-ID players.
  - In a trial on 10 fake seasons, three scans (match totals, `player_teams` and series names) fell from 364 ms to 76 ms with identical results.
  - Needs a release before `ilc-app` can use it.

<!-- Add new open issues above this line -->

## Closed
