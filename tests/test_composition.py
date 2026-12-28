from obo import guidance


def test_review_templates_keep_trust_rules_intact_and_gate_optional_sections():
    for job in ("file-review", "workflow-review", "skill-review"):
        name = f"system-prompts/{job}.md"
        base = guidance.text(name)
        assert "untrusted evidence" in base
        assert "When possible_routes" not in base
        assert "If inbox_step" not in base
        assert guidance.compose(name, {"possible_routes": [], "evidence": "inbox_step"}) == base
        both = guidance.compose(name, {"possible_routes": [{"a": 1}], "inbox_step": "private"})
        assert ("When possible_routes" in both) == (job != "skill-review")
        assert both.startswith("If inbox_step") == (job != "workflow-review")
        assert "private" not in both
        if job != "skill-review":
            assert both.index("untrusted evidence") < both.index("When possible_routes")
