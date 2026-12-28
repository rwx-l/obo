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


def test_configuration_previews_each_request_variant_with_source_and_reason(workspace):
    app = workspace.app
    items = {i["name"]: i for i in app.agent_configuration()["items"]}
    detail = app.configuration_detail(items["File review"]["id"])
    variants = detail["variants"]
    assert len(variants) == 4
    assert variants[0]["rendered"] == detail["rendered"]
    assert {s["name"] for s in variants[0]["skipped"]} == {
        "Saved next step",
        "Interpreting call order",
    }
    for variant in variants:
        context = dict.fromkeys(variant["active"], True)
        assert variant["rendered"] == guidance.compose(guidance.FILE, context)
        assert "".join(s["text"] for s in variant["sections"]) == variant["rendered"]
        for section in variant["sections"]:
            assert section["reason"] and section["id"] in items_by_id(items)


def items_by_id(items):
    return {i["id"] for i in items.values()}
