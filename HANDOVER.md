# Handover: multiagent-news

Fork of Integuide/ai-news retargeted at multi-agent / large-scale multi-agent news (swarms, agent societies, agent social networks, agent markets, commercial agent deployments).

## Done (on main)
- `ai_news/ai_news/sources/seed.py` rewritten: labs, largeagentsystems.org orgs, papers (las-new-papers feed, arXiv cs.MA/cs.GT, LessWrong, HN), ~45 Substacks, 4 web_search scouts, large RETIRED_SOURCE_KEYS set.
- `config.py`: Vibes, Check-ins, ICYMI, Releases off; editor research 0; medium effort. MCP, funding, Manifold left on.
- `ai_news/scripts/dev_cached_run.py`: cached 3-source dev harness (`--keys`, `--refresh`, `--live`). Stub-LLM run verified (ingested 9, kept 5, assembled 3).
- Issues #1 (optimise las-new-papers), #2 (X follow list), #3 (benchmark cost before 2-day cadence).

## Known problems / TODO
1. `EDITORIAL_LENS` in `llm/prompts.py` (~line 175) is still the old general-safety lens; retarget to multi-agent (earlier replace failed; view exact lines first).
2. 13 failing tests in `tests/test_sources.py` (reference retired keys: transluce, generalist, cerebras, guidelight, aisi_us_caisi, aisi_eu, transformer_circuits, benjamintodd, lawfare, chinatalk, hf_papers, good_ancestors, plus reconcile test). Full pytest is slow; run in background.
3. Verify new source rows live (HTML `link_pattern`s for swarmcha.se, palaestra, cooperative_ai, flair, idai are guesses; not all Substack feeds probed).
4. Update README title/description.
5. X: no ingestion; build follow list in `x_seed.py` (handles unverified).
6. Benchmark `--live` 3-source runs with Haiku (`AI_DEFAULT_MODEL=claude-haiku-5-5`); prior full run cost ~$18-28/day. Then set every-2-days timers (`ai_news/deploy/systemd`).
7. Issues not added to Project 5 (token lacks project scope).
8. Upstream PRs later for any missing module toggles.

## Running
Venv: `ai_news/.venv` (in original ai-news clone). `python ai_news/scripts/dev_cached_run.py`.
