# Multi-Agent News

This repository makes a daily news digest on multi-agent AI. The editions are shown at
https://multiagentbay.org/news.html and are published as static pages (with an RSS feed) on the
`gh-pages` branch.

It is an adapted copy of [Integuide/ai-news](https://github.com/Integuide/ai-news) by
[Integuide](https://integuide.com), used under the MIT licence (see `LICENSE`). Integuide did not write,
check or endorse our editions.

What we changed:
- Sources: a new list of sources on multi-agent AI (labs, research feeds, arXiv, blogs, web-search scouts), and the original list retired.
- Editorial lens: selection aims at agents that interact (swarms, agent societies, markets, agent security).
- Settings: the Vibes, Check-ins, ICYMI and Releases sections are off; the editor does no extra research.
- Publishing: a GitHub Actions workflow runs the pipeline each day at 21:30 UTC (08:30 GMT+11) and writes static editions and `feed.xml` to `gh-pages`. The workflow runs the code on the `dev` branch.
- Tests: a CI workflow runs the test suite on pull requests to `dev` and `main`.
- Dev tools: a cached three-source run (`ai_news/scripts/dev_cached_run.py`) and a source-connectivity check.

The text below is the README of the original project. Sentences that no longer apply are corrected.

---

# Integuide AI News

The code behind [Integuide AI News](https://news.integuide.com): "A daily email
digest of the most important AI developments from a short-timeline, ASI-pilled
perspective."

Each morning it gathers items from a curated list of sources (feeds, sites,
Hacker News, LessWrong, X, prediction markets and web-search scouts), scores
them, and has an editor model assemble an edition. The maintainer reviews a
preview by email and can reply in plain English with changes before it goes
out. A small web service runs the signup, the archive, an RSS feed, a podcast
of each edition and a read-only MCP server.

The original project is made by [Integuide](https://integuide.com). This repository
holds our adapted copy. We do not run the signup, the email or the podcast
of the original site.

## Run the tests

You need Python 3.12. The suite runs on SQLite with a stubbed model, so it
needs no database, no API keys and no network.

```bash
cd ai_news
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pip install -e ../packages/shared
pytest tests -q
cd ..
```

## Run it for real

The app refuses to start without a Postgres `DATABASE_URL` and an
`ANTHROPIC_API_KEY`. Copy `ai_news/.env.example` to `ai_news/.env` and set
them. Mailgun is optional: without it, emails are logged instead of sent.

```bash
cd ai_news
python dev_server.py                       # the web service
python scripts/run_daily.py --dry-run      # the whole pipeline, no email sent
```

`ai_news/deploy/systemd/` has the timers the live site uses. A full run on
the production model mix costs real money; set `AI_DEFAULT_MODEL` to a cheap
model while you experiment.

## Make it your own

The topic lives in a few places: the editorial lens and every prompt in
`ai_news/ai_news/llm/prompts.py`, the sources in `ai_news/ai_news/sources/seed.py`,
and every setting in `ai_news/ai_news/config.py`. Optional parts (prediction
markets, X, the podcast, reader comments) are switched by settings.

## Contributing

Issues and pull requests are welcome here. For the original project, use
[Integuide/ai-news](https://github.com/Integuide/ai-news).

## Licence

MIT (see `LICENSE`). The audio edition is ported from Michael
Noetel's MIT-licensed project (`ai_news/ai_news/audio/LICENSE-integuide-audio`).
The fonts are under the SIL Open Font License (`ai_news/server/static/fonts/licenses/`).
