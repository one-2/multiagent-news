import json
import re

import httpx

from scripts.ab_scoring import run


async def test_scoring_arm_reports_agreement_cuts_and_errors():
    calls = []

    def answer(request):
        body = json.loads(request.content)
        calls.append(body)
        ids = re.findall(r"item_id\W+(\d+)", body["messages"][1]["content"])
        if "12" in ids:  # the second group fails
            return httpx.Response(500)
        rows = [{"item_id": i, "relevance_score": 90 if i == "0" else 5} for i in ids]
        return httpx.Response(200, json={
            "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(rows)}}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 20}})

    report = {"provider": "claude", "candidates": [
        {"title": f"t{i}", "url": f"https://e/{i}", "summary": "s", "score": 80} for i in range(14)]}
    async with httpx.AsyncClient(transport=httpx.MockTransport(answer),
                                 base_url="http://127.0.0.1/v1") as client:
        out = await run(report, client=client, model="m", thinking=False,
                        concurrency=2, max_tokens=100)
    assert (out["requests"], out["errors"], out["scored"]) == (2, 1, 12)
    assert (out["reference_compared"], out["reference_same_keep_drop"]) == (12, 1)
    assert out["tokens_per_request_p95"] == 120
    assert out["manifest"]["thinking"] == "off"
    assert calls[0]["chat_template_kwargs"] == {"enable_thinking": False}
