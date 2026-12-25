#!/usr/bin/env python3
"""Score the candidates of a cached replay report with a model on an
OpenAI-compatible endpoint, with the pipeline's scoring prompt. For an
open-weight arm on a local server: no paid call, no database.

    python scripts/ab_scoring.py report.json --base-url http://127.0.0.1:PORT/v1 \\
        --model NAME --thinking off --out arm.json

Reference scores are the report's own, unless the stub provider wrote it.
"""
import argparse
import asyncio
import hashlib
import json
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ai_news import config  # noqa: E402
from ai_news.llm import prompts  # noqa: E402
from ai_news.llm.provider import (  # noqa: E402
    _SCORING_BATCH, ClaudeProvider, ScoreInput, _score_rows,
)


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _p95(values):
    return sorted(values)[int(0.95 * (len(values) - 1))] if values else None


async def run(report: dict, *, client, model: str, thinking: bool, concurrency: int,
              max_tokens: int) -> dict:
    candidates = report["candidates"]
    items = [ScoreInput(str(i), c["title"], c["url"], c.get("summary") or "", c.get("source") or "")
             for i, c in enumerate(candidates)]
    groups = [items[i:i + _SCORING_BATCH] for i in range(0, len(items), _SCORING_BATCH)]
    users = [prompts.format_scoring_user_prompt(ClaudeProvider._score_payload(g),
                                                summary_limit=config.SCORING_OPENROUTER_SUMMARY_CHARS)
             for g in groups]
    system = prompts.SCORING_SYSTEM_PROMPT
    sem = asyncio.Semaphore(concurrency)
    scores, calls = {}, []

    async def one(group, user):
        call = {"items": len(group), "error": None}
        async with sem:
            start = time.monotonic()
            try:
                response = await client.post("/chat/completions", json={
                    "model": model, "max_tokens": max_tokens,
                    "chat_template_kwargs": {"enable_thinking": thinking},
                    "messages": [{"role": "system", "content": system},
                                 {"role": "user", "content": user}]})
                response.raise_for_status()
                body = response.json()
                choice = body["choices"][0]
                call.update(finish_reason=choice.get("finish_reason"), **{
                    k: (body.get("usage") or {}).get(k)
                    for k in ("prompt_tokens", "completion_tokens")})
                rows = _score_rows(choice["message"].get("content") or "")
                wanted = {it.item_id for it in group}
                for row in rows:
                    if isinstance(row, dict) and str(row.get("item_id")) in wanted:
                        value = row.get("relevance_score")
                        if isinstance(value, (int, float)):
                            scores[str(row["item_id"])] = value
            except Exception as exc:
                call["error"] = type(exc).__name__
            call["seconds"] = round(time.monotonic() - start, 3)
        calls.append(call)

    await asyncio.gather(*(one(g, u) for g, u in zip(groups, users)))

    threshold = config.RELEVANCE_THRESHOLD
    reference = {} if report.get("provider") == "stub" else {
        str(i): c["score"] for i, c in enumerate(candidates) if c.get("score") is not None}
    shared = sorted(reference.keys() & scores.keys(), key=int)
    totals = [(c.get("prompt_tokens") or 0) + (c.get("completion_tokens") or 0)
              for c in calls if c.get("prompt_tokens")]
    return {
        "manifest": {"model": model, "thinking": "on" if thinking else "off",
                     "candidates_sha256": _sha(json.dumps([[i.title, i.url, i.summary] for i in items])),
                     "system_prompt_sha256": _sha(system), "concurrency": concurrency,
                     "max_tokens": max_tokens, "group_size": _SCORING_BATCH},
        "items": len(items), "scored": len(scores), "requests": len(calls),
        "errors": sum(c["error"] is not None for c in calls),
        "cut": sum(c.get("finish_reason") == "length" for c in calls),
        "tokens_per_request_p95": _p95(totals),
        "prompt_tokens": sum(c.get("prompt_tokens") or 0 for c in calls),
        "completion_tokens": sum(c.get("completion_tokens") or 0 for c in calls),
        "seconds_p95": _p95([c["seconds"] for c in calls]),
        "reference_compared": len(shared),
        "reference_same_keep_drop": sum(
            (reference[i] >= threshold) == (scores[i] >= threshold) for i in shared),
        "rows": [{"url": c["url"], "title": c["title"], "score": scores.get(str(i)),
                  "keep": None if str(i) not in scores else scores[str(i)] >= threshold,
                  "reference_score": reference.get(str(i))}
                 for i, c in enumerate(candidates)],
    }


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--thinking", choices=("on", "off"), required=True)
    parser.add_argument("--concurrency", type=int, default=32)
    parser.add_argument("--max-tokens", type=int, default=16000)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if httpx.URL(args.base_url).host not in ("127.0.0.1", "localhost"):
        parser.error("--base-url must be a local server: this script sends no paid call")
    async with httpx.AsyncClient(base_url=args.base_url, timeout=1800.0, trust_env=False) as client:
        result = await run(json.loads(args.report.read_text(encoding="utf-8")), client=client,
                           model=args.model, thinking=args.thinking == "on",
                           concurrency=args.concurrency, max_tokens=args.max_tokens)
    args.out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "rows"}, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
