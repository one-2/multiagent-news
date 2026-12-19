from ai_news.llm import prompts


def test_editorial_lens_prioritises_multiagent_systems():
    assert 'multi-agent AI systems' in prompts.EDITORIAL_LENS
    assert 'agent economies and markets' in prompts.EDITORIAL_LENS
    assert 'commercial or personal-agent deployments' in prompts.EDITORIAL_LENS
    assert 'race to superintelligence' not in prompts.ASSEMBLY_SYSTEM_PROMPT


def test_editor_receives_later_abstract_details():
    summary = 'a' * 600 + ' RESULT_MARKER'
    candidate = {'item_id': '1', 'url': 'https://example.org/paper',
                 'title': 'Paper', 'summary': summary}
    prompt = prompts.format_assembly_user_prompt([candidate], [], 3)
    assert 'RESULT_MARKER' in prompt


def test_selection_requires_evidence_of_multiagent_interaction():
    assert "standalone model safety findings" in prompts.ASSEMBLY_SYSTEM_PROMPT
    assert "Prefer a shorter" in prompts.ASSEMBLY_SYSTEM_PROMPT
    assert "do not assume recency or scale" in prompts.SCORING_SYSTEM_PROMPT
