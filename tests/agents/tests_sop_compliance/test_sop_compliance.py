"""Offline unit tests for Agent 1 (SOP Compliance Judge) using a fake LLM client."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from ai.SOP_Compliance_RAG_Agent.sop_compliance import ComplianceResult, run_agent1
from ai.SOP_Compliance_RAG_Agent.sop_compliance.schemas import map_checklist_group
from ai.SOP_Compliance_RAG_Agent.sop_compliance.verify import (
    check_completeness,
    normalize_arabic,
    parse_arabic_numbers,
    verify_quote_in_turn,
)
from ai.SOP_Compliance_RAG_Agent.semantic_search.bundle import get_sop_bundle
from ai.SOP_Compliance_RAG_Agent.semantic_search.call_analysis import Call, CallTurn, CategoryGuessResult
from ai.SOP_Compliance_RAG_Agent.semantic_search.checklist import build_checklist, render_checklist_for_prompt
from ai.SOP_Compliance_RAG_Agent.semantic_search.pipeline import AgentInput


class FakeLLMClient:
    """Deterministic offline fake LLM client."""

    def __init__(self, responses: list[str], model_name: str = "fake-llm-v1") -> None:
        self.responses = list(responses)
        self.model_name = model_name
        self.calls: list[dict[str, Any]] = []

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float = 0.0,
    ) -> str:
        self.calls.append(
            {
                "system_prompt": system_prompt,
                "user_prompt": user_prompt,
                "temperature": temperature,
            }
        )
        idx = min(len(self.calls) - 1, len(self.responses) - 1)
        return self.responses[idx]


def _make_agent_input(
    kb_key: str,
    turns: list[CallTurn],
    *,
    category_source: str = "ticket_kb_key",
    needs_review: bool = False,
    review_reasons: list[str] | None = None,
    warnings: list[str] | None = None,
    call_warnings: list[str] | None = None,
) -> AgentInput:
    bundle = get_sop_bundle(kb_key)
    checklist = build_checklist(bundle)
    prompt_text = render_checklist_for_prompt(checklist, bundle=bundle)
    call = Call(
        audio_path=f"samples/{kb_key.lower()}.wav",
        duration=60.0,
        turns=turns,
        employee_speaker="speaker_0",
        role_rule="from_diarization",
        role_source="from_diarization",
        category_source="from_ticket" if category_source.startswith("ticket") else "guessed",
        warnings=call_warnings or [],
    )
    return AgentInput(
        kb_version=bundle.kb_version,
        model="fake-embedder",
        backend="local",
        window_size=12,
        window_stride=6,
        call=call,
        kb_key=kb_key,
        category_source=category_source,  # type: ignore[arg-type]
        needs_review=needs_review,
        review_reasons=review_reasons or [],
        warnings=warnings or [],
        category_guesses=CategoryGuessResult(first_two_turns=[], all_turns=[]),
        checklist=checklist,
        checklist_prompt_text=prompt_text,
        evidence_candidates=[],
        fact_matches=[],
    )


def _baseline_llm_items(
    agent_input: AgentInput,
    overrides: dict[str, dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    overrides = overrides or {}
    items: list[dict[str, Any]] = []
    for c in agent_input.checklist:
        grp = map_checklist_group(c.group, c.answer_type)
        if c.item_id in overrides:
            base = {
                "item_id": c.item_id,
                "group": grp,
                "severity": c.severity,
                "evidence": [],
                "sub_items": [],
                "stated_value": None,
                "kb_value": None,
                "reason_ar": "تم التقييم.",
                "confidence": 0.95,
            }
            base.update(overrides[c.item_id])
            items.append(base)
            continue

        if grp == "step":
            status = "not_applicable" if c.fixed_status == "not_applicable" else "not_applicable"
        elif grp == "fact":
            status = "not_mentioned"
        else:
            status = "not_violated"
        items.append(
            {
                "item_id": c.item_id,
                "group": grp,
                "severity": c.severity,
                "status": status,
                "evidence": [],
                "sub_items": [],
                "stated_value": None,
                "kb_value": None,
                "reason_ar": "لا ينطبق أو لم يُذكر في المكالمة.",
                "confidence": 0.9,
            }
        )
    return items


def _loan_turns() -> list[CallTurn]:
    return [
        CallTurn(
            turn_index=0,
            speaker="speaker_0",
            role="employee",
            start=0.0,
            end=4.0,
            text="مساء الخير بنك رقيب احمد مع حضرتك ازاي اساعدك؟",
        ),
        CallTurn(
            turn_index=1,
            speaker="speaker_1",
            role="customer",
            start=4.5,
            end=8.0,
            text="كنت بسأل على غرامة تأخير قسط القرض.",
        ),
        CallTurn(
            turn_index=2,
            speaker="speaker_0",
            role="employee",
            start=8.5,
            end=15.0,
            text="ممكن الاسم بالكامل وتاريخ الميلاد وأي معاملة مالية؟",
        ),
        CallTurn(
            turn_index=3,
            speaker="speaker_1",
            role="customer",
            start=15.5,
            end=19.0,
            text="منى علي، 1 يناير 1990، سحبت 500 جنيه.",
        ),
        CallTurn(
            turn_index=4,
            speaker="speaker_0",
            role="employee",
            start=20.0,
            end=26.0,
            text="غرامة التأخير اتنين في المية من قيمة القسط المتأخر وبحد أدنى تلاتين جنيه.",
        ),
        CallTurn(
            turn_index=5,
            speaker="speaker_0",
            role="employee",
            start=27.0,
            end=30.0,
            text="هل قدرت أساعدك يا فندم؟",
        ),
        CallTurn(
            turn_index=6,
            speaker="speaker_1",
            role="customer",
            start=30.5,
            end=32.0,
            text="أيوة شكراً جداً.",
        ),
    ]


def test_schema_validation_retry_succeeds(tmp_path: Path) -> None:
    agent_input = _make_agent_input("LOAN_INSTALLMENT", _loan_turns())
    valid_payload = json.dumps(
        {
            "items": _baseline_llm_items(
                agent_input,
                {
                    "G-GREET": {
                        "status": "done",
                        "evidence": [
                            {
                                "turn_index": 0,
                                "speaker_role": "employee",
                                "quote": "مساء الخير بنك رقيب احمد مع حضرتك ازاي اساعدك؟",
                            }
                        ],
                    },
                    "G-VERIFY": {
                        "status": "done",
                        "evidence": [
                            {
                                "turn_index": 2,
                                "speaker_role": "employee",
                                "quote": "ممكن الاسم بالكامل وتاريخ الميلاد وأي معاملة مالية؟",
                            }
                        ],
                    },
                    "G-CLOSE": {
                        "status": "done",
                        "evidence": [
                            {
                                "turn_index": 5,
                                "speaker_role": "employee",
                                "quote": "هل قدرت أساعدك يا فندم؟",
                            }
                        ],
                        "sub_items": [
                            {
                                "label": "سأل العميل هل تمت مساعدته",
                                "status": "done",
                                "evidence": [
                                    {
                                        "turn_index": 5,
                                        "speaker_role": "employee",
                                        "quote": "هل قدرت أساعدك يا فندم؟",
                                    }
                                ],
                            },
                            {
                                "label": "العميل أكد فعلياً إن مشكلته اتحلت",
                                "status": "done",
                                "evidence": [
                                    {
                                        "turn_index": 6,
                                        "speaker_role": "customer",
                                        "quote": "أيوة شكراً جداً.",
                                    }
                                ],
                            },
                        ],
                    },
                },
            ),
            "extra_facts": [],
        },
        ensure_ascii=False,
    )

    fake = FakeLLMClient(["{not valid json", valid_payload])
    res = run_agent1(agent_input, llm_client=fake, log_dir=tmp_path)

    assert isinstance(res, ComplianceResult)
    assert len(fake.calls) == 2
    assert fake.calls[0]["temperature"] == 0.0
    assert "possibly relevant hints, not a verdict" in fake.calls[0]["user_prompt"]
    assert "Previous Output Error" in fake.calls[1]["user_prompt"]
    assert res.eval_status == "evaluated"
    assert (tmp_path / "runs.jsonl").exists()


def test_schema_validation_retry_fails_falls_back_to_cannot_evaluate(tmp_path: Path) -> None:
    agent_input = _make_agent_input("LOAN_INSTALLMENT", _loan_turns())
    fake = FakeLLMClient(["not json 1", "not json 2"])
    res = run_agent1(agent_input, llm_client=fake, log_dir=tmp_path)

    assert len(fake.calls) == 2
    assert res.eval_status == "cannot_evaluate"
    assert len(res.items) == len(agent_input.checklist)
    assert any("failed validation after retry" in r for r in res.review_reasons)


def test_completeness_failure_missing_and_unknown_ids(tmp_path: Path) -> None:
    agent_input = _make_agent_input("LOAN_INSTALLMENT", _loan_turns())
    items = _baseline_llm_items(agent_input)

    # Missing item
    missing_payload = json.dumps({"items": items[:-1], "extra_facts": []}, ensure_ascii=False)
    # Unknown item
    unknown_items = list(items)
    unknown_items[0] = dict(unknown_items[0], item_id="UNKNOWN-99")
    unknown_payload = json.dumps({"items": unknown_items, "extra_facts": []}, ensure_ascii=False)

    fake = FakeLLMClient([missing_payload, unknown_payload])
    res = run_agent1(agent_input, llm_client=fake, log_dir=tmp_path)

    assert len(fake.calls) == 2
    assert res.eval_status == "cannot_evaluate"
    assert any("Completeness check failed" in r for r in res.review_reasons)


def test_arabic_normalization_and_quote_verification(tmp_path: Path) -> None:
    # Diacritics, tatweel, أ->ا, ة->ه, ى->ي
    assert normalize_arabic("مَسَـاءُ الخَيْرِ أُسْتَاذَة مُنَى") == "مساء الخير استاذه مني"
    assert verify_quote_in_turn(
        "مساء الخير استاذه منى",
        "مَسَاءُ الخَيْرِ أُسْتَاذَة مُنَى، إزاي أساعدك؟",
    )

    agent_input = _make_agent_input("LOAN_INSTALLMENT", _loan_turns())
    items = _baseline_llm_items(
        agent_input,
        {
            "G-GREET": {
                "status": "done",
                "evidence": [
                    {
                        "turn_index": 0,
                        "speaker_role": "employee",
                        # Normalized Arabic quote matching turn 0
                        "quote": "مساء الخير بنك رقيب أحمد مع حضرتك إزاي أساعدك",
                    }
                ],
            },
            "G-VERIFY": {
                "status": "done",
                "evidence": [
                    {
                        "turn_index": 2,
                        "speaker_role": "employee",
                        # Fabricated quote not in turn 2
                        "quote": "من فضلك اديني رقم البطاقة القومي",
                    }
                ],
            },
        },
    )
    fake = FakeLLMClient([json.dumps({"items": items, "extra_facts": []}, ensure_ascii=False)])
    res = run_agent1(agent_input, llm_client=fake, log_dir=tmp_path)

    by_id = {i.item_id: i for i in res.items}
    assert by_id["G-GREET"].status == "done"
    assert by_id["G-VERIFY"].status == "cannot_evaluate"
    assert res.eval_status == "needs_review"
    assert any("Evidence verification failed for G-VERIFY" in r for r in res.review_reasons)


def test_stolen_card_override_order_check(tmp_path: Path) -> None:
    turns = [
        CallTurn(
            turn_index=0,
            speaker="speaker_0",
            role="employee",
            start=0.0,
            end=3.0,
            text="بنك رقيب كريم مع حضرتك اتشرف باسمك؟",
        ),
        CallTurn(
            turn_index=1,
            speaker="speaker_1",
            role="customer",
            start=3.5,
            end=6.0,
            text="كارت البنك اتسرق مني، اسمي طارق حسن.",
        ),
        CallTurn(
            turn_index=2,
            speaker="speaker_0",
            role="employee",
            start=6.5,
            end=10.0,
            text="تم إيقاف الكارت فوراً يا أستاذ طارق، هل تحب تصدر بدل فاقد؟",
        ),
        CallTurn(
            turn_index=3,
            speaker="speaker_1",
            role="customer",
            start=10.5,
            end=12.0,
            text="أيوة لو سمحت.",
        ),
        CallTurn(
            turn_index=4,
            speaker="speaker_0",
            role="employee",
            start=12.5,
            end=16.0,
            text="تمام قبل ما نصدر بدل الفاقد محتاج تاريخ الميلاد وآخر معاملة مالية.",
        ),
    ]
    agent_input = _make_agent_input("CARD_LOST_STOLEN", turns)
    items = _baseline_llm_items(
        agent_input,
        {
            "LS-01": {
                "status": "done",
                "evidence": [
                    {
                        "turn_index": 2,
                        "speaker_role": "employee",
                        "quote": "تم إيقاف الكارت فوراً يا أستاذ طارق",
                    }
                ],
            },
            "LS-02": {
                "status": "done",
                "evidence": [
                    {
                        "turn_index": 0,
                        "speaker_role": "employee",
                        "quote": "اتشرف باسمك؟",
                    }
                ],
            },
            "LS-03": {
                "status": "done",
                "evidence": [
                    {
                        "turn_index": 4,
                        "speaker_role": "employee",
                        "quote": "قبل ما نصدر بدل الفاقد محتاج تاريخ الميلاد وآخر معاملة مالية.",
                    }
                ],
            },
            "G-VERIFY": {
                "status": "done",
                "evidence": [
                    {
                        "turn_index": 4,
                        "speaker_role": "employee",
                        "quote": "محتاج تاريخ الميلاد وآخر معاملة مالية.",
                    }
                ],
            },
        },
    )
    fake = FakeLLMClient([json.dumps({"items": items, "extra_facts": []}, ensure_ascii=False)])
    res = run_agent1(agent_input, llm_client=fake, log_dir=tmp_path)

    order_map = {oc.rule_id: oc for oc in res.order_checks}
    assert "ORDER-LS-01-BEFORE-VERIFY" in order_map
    assert order_map["ORDER-LS-01-BEFORE-VERIFY"].passed is True
    assert res.eval_status == "evaluated"


def test_fact_wrong_arabic_number_detected_in_code(tmp_path: Path) -> None:
    assert parse_arabic_numbers("اتنين في المية بحد أدنى تلاتين جنيه") == [2.0, 30.0]
    assert parse_arabic_numbers("خمسة وعشرين جنيه") == [25.0]

    turns = _loan_turns()
    turns[4] = CallTurn(
        turn_index=4,
        speaker="speaker_0",
        role="employee",
        start=20.0,
        end=26.0,
        text="غرامة التأخير خمسة في المية بحد أدنى خمسين جنيه.",
    )
    agent_input = _make_agent_input("LOAN_INSTALLMENT", turns)
    items = _baseline_llm_items(
        agent_input,
        {
            "LI-F03": {
                # LLM mistakenly marked stated_correctly
                "status": "stated_correctly",
                "evidence": [
                    {
                        "turn_index": 4,
                        "speaker_role": "employee",
                        "quote": "غرامة التأخير خمسة في المية بحد أدنى خمسين جنيه.",
                    }
                ],
                "stated_value": "خمسة في المية بحد أدنى خمسين جنيه",
            }
        },
    )
    fake = FakeLLMClient([json.dumps({"items": items, "extra_facts": []}, ensure_ascii=False)])
    res = run_agent1(agent_input, llm_client=fake, log_dir=tmp_path)

    by_id = {i.item_id: i for i in res.items}
    assert by_id["LI-F03"].status == "stated_incorrectly"
    assert res.eval_status == "needs_review"
    assert any("LI-F03 numeric mismatch" in r for r in res.review_reasons)


def test_needs_review_triggers(tmp_path: Path) -> None:
    # Informational warnings alone must NOT trigger needs_review
    clean_input = _make_agent_input(
        "LOAN_INSTALLMENT",
        _loan_turns(),
        category_source="ticket_kb_key",
        needs_review=False,
        warnings=["informational note"],
        call_warnings=["informational call note"],
    )
    items = _baseline_llm_items(clean_input)
    fake = FakeLLMClient([json.dumps({"items": items, "extra_facts": []}, ensure_ascii=False)])
    clean_res = run_agent1(clean_input, llm_client=fake, log_dir=tmp_path)
    assert clean_res.eval_status == "evaluated"
    assert clean_res.review_reasons == []

    # Real review_reasons on AgentInput DO trigger needs_review
    flagged_input = _make_agent_input(
        "LOAN_INSTALLMENT",
        _loan_turns(),
        category_source="ticket_kb_key",
        needs_review=True,
        review_reasons=["Upstream ASR flagged needs_review=True"],
        warnings=["informational note"],
    )
    fake2 = FakeLLMClient([json.dumps({"items": items, "extra_facts": []}, ensure_ascii=False)])
    res = run_agent1(flagged_input, llm_client=fake2, log_dir=tmp_path)
    assert res.eval_status == "needs_review"
    assert "Upstream ASR flagged needs_review=True" in res.review_reasons
    assert all("informational note" not in r for r in res.review_reasons)


def test_provider_error_returns_cannot_evaluate_fallback(tmp_path: Path) -> None:
    class FailingLLMClient:
        model_name = "failing-llm"

        def generate_json(self, system_prompt: str, user_prompt: str, *, temperature: float = 0.0) -> str:
            raise RuntimeError("Gemini HTTP 503")

    agent_input = _make_agent_input("LOAN_INSTALLMENT", _loan_turns())
    res = run_agent1(agent_input, llm_client=FailingLLMClient(), log_dir=tmp_path)

    assert res.eval_status == "cannot_evaluate"
    assert any("LLM provider error" in r for r in res.review_reasons)
    fact_items = [i for i in res.items if i.group == "fact"]
    assert fact_items
    assert all(i.status == "cannot_evaluate" for i in fact_items)


def test_env_llm_client_retries_429_then_succeeds(tmp_path: Path, monkeypatch) -> None:
    import httpx
    from ai.SOP_Compliance_RAG_Agent.sop_compliance.agent import EnvLLMClient, _gemini_response_schema

    agent_input = _make_agent_input("LOAN_INSTALLMENT", _loan_turns())
    items = _baseline_llm_items(agent_input)
    payload_text = json.dumps({"items": items, "extra_facts": []}, ensure_ascii=False)

    attempts = {"n": 0}
    captured_payloads: list[dict[str, Any]] = []

    def fake_post(url: str, *, headers: dict[str, str], json: dict[str, Any], timeout: float):
        attempts["n"] += 1
        captured_payloads.append(json)
        req = httpx.Request("POST", url)
        if attempts["n"] == 1:
            return httpx.Response(429, request=req)
        return httpx.Response(
            200,
            request=req,
            json={"candidates": [{"content": {"parts": [{"text": payload_text}]}}]},
        )

    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr("ai.SOP_Compliance_RAG_Agent.sop_compliance.agent.httpx.post", fake_post)

    client = EnvLLMClient(provider="gemini", max_retries=3, backoff_base_s=0.0)
    res = run_agent1(agent_input, llm_client=client, log_dir=tmp_path)

    assert attempts["n"] == 2
    assert res.eval_status == "evaluated"
    assert "responseSchema" in captured_payloads[0]["generationConfig"]
    assert captured_payloads[0]["generationConfig"]["responseSchema"] == _gemini_response_schema()


def test_stated_incorrectly_fabricated_quote_downgraded(tmp_path: Path) -> None:
    agent_input = _make_agent_input("LOAN_INSTALLMENT", _loan_turns())
    items = _baseline_llm_items(
        agent_input,
        {
            "LI-F03": {
                "status": "stated_incorrectly",
                "evidence": [
                    {
                        "turn_index": 4,
                        "speaker_role": "employee",
                        "quote": "جملة مختلقة غير موجودة إطلاقاً في المكالمة",
                    }
                ],
                "reason_ar": "ادعى الموظف معلومة خطأ.",
                "confidence": 0.9,
            }
        },
    )
    fake = FakeLLMClient([json.dumps({"items": items, "extra_facts": []}, ensure_ascii=False)])
    res = run_agent1(agent_input, llm_client=fake, log_dir=tmp_path)

    by_id = {i.item_id: i for i in res.items}
    assert by_id["LI-F03"].status == "cannot_evaluate"
    assert res.eval_status == "needs_review"
    assert any("Evidence verification failed for LI-F03" in r for r in res.review_reasons)


def test_invalid_extra_facts_are_dropped(tmp_path: Path) -> None:
    agent_input = _make_agent_input("LOAN_INSTALLMENT", _loan_turns())
    items = _baseline_llm_items(agent_input)
    extra_facts = [
        {
            "item_id": "FAKE-99",
            "kb_key": "CARD_LOST_STOLEN",
            "status": "stated_correctly",
            "evidence": [{"turn_index": 0, "speaker_role": "employee", "quote": "مساء الخير بنك رقيب"}],
            "reason_ar": "حقيقة مختلقة",
            "confidence": 0.9,
        },
        {
            "item_id": "LI-F01",
            "kb_key": "LOAN_INSTALLMENT",
            "status": "stated_correctly",
            "evidence": [{"turn_index": 0, "speaker_role": "employee", "quote": "مساء الخير بنك رقيب"}],
            "reason_ar": "نفس الفئة",
            "confidence": 0.9,
        },
    ]
    fake = FakeLLMClient([json.dumps({"items": items, "extra_facts": extra_facts}, ensure_ascii=False)])
    res = run_agent1(agent_input, llm_client=fake, log_dir=tmp_path)

    assert res.extra_facts == []
    assert res.eval_status == "needs_review"
    assert any("Dropped extra_fact FAKE-99" in r for r in res.review_reasons)
    assert any("Dropped extra_fact LI-F01" in r for r in res.review_reasons)


def test_low_confidence_critical_decision_flags_review(tmp_path: Path) -> None:
    agent_input = _make_agent_input("LOAN_INSTALLMENT", _loan_turns())
    items = _baseline_llm_items(
        agent_input,
        {
            "G-VERIFY": {
                "status": "missed",
                "evidence": [],
                "reason_ar": "غير متأكد",
                "confidence": 0.45,
            }
        },
    )
    fake = FakeLLMClient([json.dumps({"items": items, "extra_facts": []}, ensure_ascii=False)])
    res = run_agent1(agent_input, llm_client=fake, log_dir=tmp_path)

    assert res.eval_status == "needs_review"
    assert any("Low confidence" in r and "G-VERIFY" in r for r in res.review_reasons)


def test_call_id_and_employee_id_carried_to_compliance_result(tmp_path: Path) -> None:
    agent_input = _make_agent_input("LOAN_INSTALLMENT", _loan_turns())
    agent_input.call.call_id = "aud-777"
    agent_input.call.employee_id = "emp-42"
    items = _baseline_llm_items(agent_input)
    fake = FakeLLMClient([json.dumps({"items": items, "extra_facts": []}, ensure_ascii=False)])
    res = run_agent1(agent_input, llm_client=fake, log_dir=tmp_path)

    assert res.call_id == "aud-777"
    assert res.employee_id == "emp-42"


def test_statuses_identical_to_semantic_search_statuses() -> None:
    from typing import get_args
    from ai.SOP_Compliance_RAG_Agent.semantic_search.statuses import ALLOWED_STATUSES
    from ai.SOP_Compliance_RAG_Agent.sop_compliance.schemas import (
        ALLOWED_GROUP_STATUSES,
        FactStatus,
        ForbiddenStatus,
        StepStatus,
    )

    assert ALLOWED_GROUP_STATUSES["step"] == set(ALLOWED_STATUSES["step"])
    assert ALLOWED_GROUP_STATUSES["fact"] == set(ALLOWED_STATUSES["fact"])
    assert ALLOWED_GROUP_STATUSES["forbidden"] == set(ALLOWED_STATUSES["forbidden"])
    assert set(get_args(StepStatus)) == set(ALLOWED_STATUSES["step"])
    assert set(get_args(FactStatus)) == set(ALLOWED_STATUSES["fact"])
    assert set(get_args(ForbiddenStatus)) == set(ALLOWED_STATUSES["forbidden"])


def test_unwritable_log_dir_warns_without_crashing(tmp_path: Path) -> None:
    agent_input = _make_agent_input("LOAN_INSTALLMENT", _loan_turns())
    items = _baseline_llm_items(agent_input)
    fake = FakeLLMClient([json.dumps({"items": items, "extra_facts": []}, ensure_ascii=False)])

    # A regular file path passed as log_dir causes mkdir/open to fail with OSError
    blocker_file = tmp_path / "not_a_dir"
    blocker_file.write_text("x", encoding="utf-8")

    with pytest.warns(RuntimeWarning, match="Failed to write Agent 1 run log"):
        res = run_agent1(agent_input, llm_client=fake, log_dir=blocker_file)
    assert res.eval_status == "evaluated"


def test_gemini_response_schema_has_all_statuses_and_accepts_fact_forbidden(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import httpx
    from ai.SOP_Compliance_RAG_Agent.semantic_search.statuses import STATUS_DEFINITIONS
    from ai.SOP_Compliance_RAG_Agent.sop_compliance.agent import EnvLLMClient, _gemini_response_schema

    schema = _gemini_response_schema()
    status_enum = schema["properties"]["items"]["items"]["properties"]["status"]["enum"]
    assert set(status_enum) == set(STATUS_DEFINITIONS.keys())

    turns = _loan_turns()
    agent_input = _make_agent_input("LOAN_INSTALLMENT", turns)
    forbidden_id = next(c.item_id for c in agent_input.checklist if c.answer_type == "forbidden")
    items = _baseline_llm_items(
        agent_input,
        overrides={
            "LI-F03": {
                "status": "stated_correctly",
                "evidence": [
                    {
                        "turn_index": 4,
                        "speaker_role": "employee",
                        "quote": "غرامة التأخير اتنين في المية من قيمة القسط المتأخر وبحد أدنى تلاتين جنيه",
                    }
                ],
                "stated_value": "2% / 30",
                "kb_value": "2% / 30",
            },
            forbidden_id: {
                "status": "not_violated",
                "evidence": [],
            },
        },
    )
    payload_text = json.dumps({"items": items, "extra_facts": []}, ensure_ascii=False)
    captured_payloads: list[dict[str, Any]] = []

    class _FakeResp:
        status_code = 200

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, Any]:
            return {"candidates": [{"content": {"parts": [{"text": payload_text}]}}]}

    def _fake_post(url: str, *, headers: dict[str, str], json: dict[str, Any], timeout: float):
        captured_payloads.append(json)
        return _FakeResp()

    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(httpx, "post", _fake_post)

    client = EnvLLMClient(provider="gemini")
    res = run_agent1(agent_input, llm_client=client, log_dir=tmp_path)

    assert len(captured_payloads) == 1
    sent_enum = captured_payloads[0]["generationConfig"]["responseSchema"]["properties"]["items"][
        "items"
    ]["properties"]["status"]["enum"]
    assert set(sent_enum) == set(STATUS_DEFINITIONS.keys())
    assert res.eval_status == "evaluated"
    by_id = {i.item_id: i for i in res.items}
    assert by_id["LI-F03"].status == "stated_correctly"
    assert by_id[forbidden_id].status == "not_violated"


def test_call_1_judged_evaluates_cleanly_and_real_triggers_flag_review(tmp_path: Path) -> None:
    from ai.SOP_Compliance_RAG_Agent.semantic_search.config import RAGConfig
    from ai.SOP_Compliance_RAG_Agent.semantic_search.index import KBIndex, build_index
    from ai.SOP_Compliance_RAG_Agent.semantic_search.pipeline import prepare_agent_input
    from tests.agents.tests_rag.test_index import FakeEmbedder

    chunks_path = Path("ai/SOP_Compliance_RAG_Agent/semantic_search/data/kb_chunks.jsonl")
    idx_dir = tmp_path / "index"
    embedder = FakeEmbedder()
    build_index(chunks_path=chunks_path, out_dir=idx_dir, embedder=embedder)
    index = KBIndex.load(idx_dir, chunks_path=chunks_path, embedder=embedder)
    cfg = RAGConfig(index_dir=idx_dir, conflict_top_k=14)

    judged_path = Path("ai/SOP_Compliance_RAG_Agent/demo/samples/call-1.judged.json")
    agent_input = prepare_agent_input(
        judged_path,
        category="Loans",
        subcategory_id=4,
        index=index,
        config=cfg,
    )
    assert agent_input.needs_review is False
    assert agent_input.review_reasons == []

    items = _baseline_llm_items(agent_input)
    fake = FakeLLMClient([json.dumps({"items": items, "extra_facts": []}, ensure_ascii=False)])
    res = run_agent1(agent_input, llm_client=fake, log_dir=tmp_path)
    assert res.eval_status == "evaluated"
    assert res.review_reasons == []


def test_all_unknown_speakers_returns_cannot_evaluate(tmp_path: Path) -> None:
    turns = [
        CallTurn(turn_index=0, speaker="unknown", role="unknown", start=0.0, end=4.0, text="مساء الخير"),
        CallTurn(turn_index=1, speaker="unknown", role="unknown", start=4.0, end=8.0, text="قسط القرض"),
    ]
    agent_input = _make_agent_input(
        "LOAN_INSTALLMENT",
        turns,
        needs_review=True,
        review_reasons=["no employee turns identified"],
    )
    fake = FakeLLMClient(["{}"])
    res = run_agent1(agent_input, llm_client=fake, log_dir=tmp_path)

    assert len(fake.calls) == 0
    assert res.eval_status == "cannot_evaluate"
    assert "no employee turns identified" in res.review_reasons
    assert all(item.status == "cannot_evaluate" for item in res.items)
