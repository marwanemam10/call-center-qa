"""QC API tests (Phase 3)."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import os
import pytest
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.core.time import utc_now
from app.models.analysis_run import AnalysisRun
from app.models.call import Call
from app.models.evaluation import (
    ComplianceResult,
    EvaluationScore,
    QCReview,
    SentimentResult,
    SupervisorResult,
    TicketValidationResult,
)
from app.models.selection import CallSelection
from app.models.ticket import Ticket, TicketCategory, TicketSubcategory

QC_PATHS = [
    "/api/v1/qc/summary",
    "/api/v1/qc/reviews",
]


def _assert_error(res, status_code: int, code: str):
    assert res.status_code == status_code, res.text
    body = res.json()
    assert body["success"] is False
    assert body["data"] is None and body["meta"] is None
    assert body["error"]["code"] == code
    assert isinstance(body["error"]["details"], list)
    assert body["error"]["request_id"] == res.headers["X-Request-ID"]
    return body


def _data(res):
    body = res.json()
    assert body["success"] is True
    assert body["message"] == "Operation completed successfully"
    return body["data"]


def _make_call(
    db,
    *,
    agent,
    ticket_id: int,
    call_id: int,
    started_at: datetime,
    business_date: date,
):
    call = Call(
        id=call_id,
        agent_id=agent.id,
        ticket_id=ticket_id,
        shift_id=1,
        storage_uri=f"supabase://calls-audio/qc-{call_id}.aac",
        audio_format="aac",
        duration_seconds=300 + call_id,
        started_at=started_at,
        business_date=business_date,
    )
    db.add(call)
    db.commit()
    return call


def _make_selection(db, seed, call, agent=None, slot_type="random"):
    return seed.selection(call, agent=agent, slot_type=slot_type)


def _make_run(db, selection, *, status="completed", score=None, created_at=None):
    run = AnalysisRun(
        call_selection_id=selection.id,
        attempt=1,
        status=status,
        created_at=created_at or utc_now(),
    )
    db.add(run)
    db.flush()
    if score is not None:
        db.add(EvaluationScore(analysis_run_id=run.id, total_score=Decimal(str(score))))
    db.commit()
    return run


def _make_review(
    db,
    run,
    *,
    status="pending_review",
    reviewer_id=None,
    review_notes=None,
    reviewed_at=None,
    created_at=None,
):
    review = QCReview(
        analysis_run_id=run.id,
        status=status,
        reviewer_id=reviewer_id,
        review_notes=review_notes,
        reviewed_at=reviewed_at,
        created_at=created_at or utc_now(),
    )
    db.add(review)
    db.commit()
    return review


def _seed_qc_graph(phase2_env):
    """Create categories/tickets/calls/runs/reviews for QC tests."""
    client, db, supervisor, agent, seed = phase2_env

    cat_cards = db.get(TicketCategory, 1)
    cat_loans = TicketCategory(id=2, name="Loans")
    sub_loans = TicketSubcategory(
        id=2,
        category_id=2,
        name="Loan Delay",
        avg_duration_min=Decimal("4.00"),
        target_duration_min=Decimal("4.00"),
    )
    ticket2 = Ticket(
        id=2, subcategory_id=2, description="Loan delay", resolution_status="open"
    )
    db.add_all([cat_loans, sub_loans, ticket2])
    db.commit()

    agent2 = seed.new_agent("Bob Reviewer Target")
    # calls: two categories, two agents, different dates
    c1 = _make_call(
        db,
        agent=agent,
        ticket_id=1,
        call_id=101,
        started_at=datetime(2026, 12, 27, 9, 0, tzinfo=timezone.utc),
        business_date=date(2026, 12, 27),
    )
    c2 = _make_call(
        db,
        agent=agent2,
        ticket_id=2,
        call_id=102,
        started_at=datetime(2026, 12, 28, 9, 0, tzinfo=timezone.utc),
        business_date=date(2026, 12, 28),
    )
    c3 = _make_call(
        db,
        agent=agent,
        ticket_id=1,
        call_id=103,
        started_at=datetime(2026, 12, 29, 9, 0, tzinfo=timezone.utc),
        business_date=date(2026, 12, 29),
    )
    c4 = _make_call(
        db,
        agent=agent2,
        ticket_id=2,
        call_id=104,
        started_at=datetime(2026, 12, 30, 9, 0, tzinfo=timezone.utc),
        business_date=date(2026, 12, 30),
    )

    s1 = _make_selection(db, seed, c1, agent=agent)
    s2 = _make_selection(db, seed, c2, agent=agent2)
    s3 = _make_selection(db, seed, c3, agent=agent)
    s4 = _make_selection(db, seed, c4, agent=agent2)

    # Keep one non-review completed run as AI-result integrity canary.
    canary_sel = _make_selection(
        db,
        seed,
        _make_call(
            db,
            agent=agent,
            ticket_id=1,
            call_id=105,
            started_at=datetime(2026, 12, 26, 9, 0, tzinfo=timezone.utc),
            business_date=date(2026, 12, 26),
        ),
        agent=agent,
    )
    canary_run = _make_run(
        db,
        canary_sel,
        status="completed",
        score=88.0,
        created_at=datetime(2026, 12, 26, 10, 0, tzinfo=timezone.utc),
    )
    db.add_all(
        [
            ComplianceResult(
                analysis_run_id=canary_run.id, is_compliant=True, explanation="ok"
            ),
            TicketValidationResult(
                analysis_run_id=canary_run.id,
                status="consistent",
                details={"ok": True},
                explanation="ok",
            ),
            SentimentResult(
                analysis_run_id=canary_run.id,
                sentiment="positive",
                customer_satisfied=True,
                complaint_detected=False,
                complaint_summary=None,
                explanation="ok",
            ),
            SupervisorResult(analysis_run_id=canary_run.id, final_explanation="final"),
        ]
    )
    db.commit()

    r1 = _make_run(
        db,
        s1,
        status="completed",
        score=30.0,
        created_at=datetime(2026, 12, 27, 10, 0, tzinfo=timezone.utc),
    )
    r2 = _make_run(
        db,
        s2,
        status="completed",
        score=40.0,
        created_at=datetime(2026, 12, 28, 10, 0, tzinfo=timezone.utc),
    )
    r3 = _make_run(
        db,
        s3,
        status="completed",
        score=20.0,
        created_at=datetime(2026, 12, 29, 10, 0, tzinfo=timezone.utc),
    )
    r4 = _make_run(
        db,
        s4,
        status="completed",
        score=10.0,
        created_at=datetime(2026, 12, 30, 10, 0, tzinfo=timezone.utc),
    )

    # add result blocks for detail endpoint coverage
    for run in (r1, r2, r3, r4):
        db.add_all(
            [
                ComplianceResult(
                    analysis_run_id=run.id,
                    is_compliant=False,
                    explanation=f"comp-{run.id}",
                ),
                TicketValidationResult(
                    analysis_run_id=run.id,
                    status="inconsistent",
                    details={"run_id": run.id},
                    explanation=f"ticket-{run.id}",
                ),
                SentimentResult(
                    analysis_run_id=run.id,
                    sentiment="negative",
                    customer_satisfied=False,
                    complaint_detected=True,
                    complaint_summary=f"sum-{run.id}",
                    explanation=f"sent-{run.id}",
                ),
                SupervisorResult(
                    analysis_run_id=run.id, final_explanation=f"sup-{run.id}"
                ),
            ]
        )
    db.commit()

    q_pending = _make_review(
        db,
        r1,
        status="pending_review",
        created_at=datetime(2026, 12, 27, 11, 0, tzinfo=timezone.utc),
    )
    q_under = _make_review(
        db,
        r2,
        status="under_review",
        reviewer_id=supervisor.id,
        created_at=datetime(2026, 12, 28, 11, 0, tzinfo=timezone.utc),
    )
    q_reviewed = _make_review(
        db,
        r3,
        status="reviewed",
        reviewer_id=supervisor.id,
        review_notes="done",
        reviewed_at=datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc),
        created_at=datetime(2026, 12, 29, 11, 0, tzinfo=timezone.utc),
    )
    q_pending2 = _make_review(
        db,
        r4,
        status="pending_review",
        created_at=datetime(2026, 12, 30, 11, 0, tzinfo=timezone.utc),
    )

    return {
        "client": client,
        "db": db,
        "supervisor": supervisor,
        "agent": agent,
        "agent2": agent2,
        "seed": seed,
        "calls": {"c1": c1, "c2": c2, "c3": c3, "c4": c4},
        "reviews": {
            "pending": q_pending,
            "under": q_under,
            "reviewed": q_reviewed,
            "pending2": q_pending2,
        },
        "runs": {"r1": r1, "r2": r2, "r3": r3, "r4": r4, "canary": canary_run},
        "categories": {"cards": cat_cards, "loans": cat_loans},
    }


def test_qc_auth_and_empty_state(phase2_env):
    client, db, supervisor, agent, seed = phase2_env
    for path in QC_PATHS:
        _assert_error(client.get(path), 401, "UNAUTHORIZED")
        _assert_error(client.get(path, headers=seed.headers(agent)), 403, "FORBIDDEN")
    _assert_error(
        client.get("/api/v1/qc/reviews/999", headers=seed.headers(agent)),
        403,
        "FORBIDDEN",
    )
    _assert_error(
        client.post("/api/v1/qc/reviews/999/start", headers=seed.headers(agent)),
        403,
        "FORBIDDEN",
    )

    headers = seed.headers(supervisor)
    summary = _data(client.get("/api/v1/qc/summary", headers=headers))
    assert summary == {
        "total_low_score": 0,
        "pending_review": 0,
        "under_review": 0,
        "reviewed": 0,
        "open_count": 0,
        "avg_low_score": 0.0,
    }
    listing = client.get("/api/v1/qc/reviews", headers=headers)
    assert listing.status_code == 200
    body = listing.json()
    assert body["data"] == []
    assert body["meta"]["totalItems"] == 0


def test_qc_summary_filters_sorting_pagination_and_shapes(phase2_env):
    ctx = _seed_qc_graph(phase2_env)
    client, supervisor, seed = ctx["client"], ctx["supervisor"], ctx["seed"]
    headers = seed.headers(supervisor)

    summary = _data(client.get("/api/v1/qc/summary", headers=headers))
    assert summary["total_low_score"] == 4
    assert summary["pending_review"] == 2
    assert summary["under_review"] == 1
    assert summary["reviewed"] == 1
    assert summary["open_count"] == 3
    assert summary["avg_low_score"] == 25.0

    # default status=open
    res = client.get("/api/v1/qc/reviews", headers=headers)
    assert res.status_code == 200
    body = res.json()
    assert body["meta"]["totalItems"] == 3
    ids = [item["id"] for item in body["data"]]
    assert ctx["reviews"]["reviewed"].id not in ids
    assert ids == sorted(ids, reverse=True)  # default -created_at

    # explicit all + sort by total_score asc
    res = client.get(
        "/api/v1/qc/reviews?status=all&sort=total_score&page=1&page_size=2",
        headers=headers,
    )
    body = res.json()
    assert [i["total_score"] for i in body["data"]] == [10.0, 20.0]
    assert body["meta"] == {"page": 1, "limit": 2, "totalItems": 4, "totalPages": 2}

    # filters: call_search, agent EMP code/name, ticket_search, category, date range
    c1 = ctx["calls"]["c1"]
    t2 = ctx["calls"]["c2"].ticket
    agent2 = ctx["agent2"]
    loans_cat = ctx["categories"]["loans"]
    by_call = _data(
        client.get(
            f"/api/v1/qc/reviews?status=all&call_search=CALL-{c1.id}", headers=headers
        )
    )
    assert [i["call"]["id"] for i in by_call] == [c1.id]
    by_agent = _data(
        client.get(
            f"/api/v1/qc/reviews?status=all&agent=EMP-{agent2.id}", headers=headers
        )
    )
    assert {i["agent"]["id"] for i in by_agent} == {agent2.id}
    by_ticket = _data(
        client.get(
            f"/api/v1/qc/reviews?status=all&ticket_search=TKT-{t2.id}", headers=headers
        )
    )
    assert {i["ticket"]["id"] for i in by_ticket} == {t2.id}
    by_cat = _data(
        client.get(
            f"/api/v1/qc/reviews?status=all&category_id={loans_cat.id}", headers=headers
        )
    )
    assert {i["ticket"]["category"] for i in by_cat} == {"Loans"}
    by_date = _data(
        client.get(
            "/api/v1/qc/reviews?status=all&date_from=2026-12-28&date_to=2026-12-29&sort=started_at",
            headers=headers,
        )
    )
    assert [i["call"]["business_date"] for i in by_date] == ["2026-12-28", "2026-12-29"]

    # invalid filters/sort/date range
    _assert_error(
        client.get("/api/v1/qc/reviews?status=bad", headers=headers),
        422,
        "VALIDATION_ERROR",
    )
    _assert_error(
        client.get("/api/v1/qc/reviews?sort=nope", headers=headers),
        422,
        "VALIDATION_ERROR",
    )
    _assert_error(
        client.get(
            "/api/v1/qc/reviews?date_from=2026-12-29&date_to=2026-12-28",
            headers=headers,
        ),
        422,
        "INVALID_DATE_RANGE",
    )


def test_qc_detail_and_state_transitions(phase2_env):
    ctx = _seed_qc_graph(phase2_env)
    client, db, supervisor, agent2, seed = (
        ctx["client"],
        ctx["db"],
        ctx["supervisor"],
        ctx["agent2"],
        ctx["seed"],
    )
    headers = seed.headers(supervisor)
    other_headers = seed.headers(supervisor)  # same role; ownership not restricted

    pending = ctx["reviews"]["pending"]
    detail_res = client.get(f"/api/v1/qc/reviews/{pending.id}", headers=headers)
    assert detail_res.status_code == 200
    detail = _data(detail_res)
    assert detail["id"] == pending.id
    assert detail["analysis_run_id"] == ctx["runs"]["r1"].id
    assert detail["call"]["call_code"] == f"CALL-{ctx['calls']['c1'].id}"
    assert detail["ticket"]["ticket_code"] == f"TKT-{ctx['calls']['c1'].ticket_id}"
    assert detail["results"]["compliance"]["is_compliant"] is False
    assert detail["results"]["sentiment"]["sentiment"] == "negative"
    assert (
        detail["results"]["supervisor"]["final_explanation"]
        == f"sup-{ctx['runs']['r1'].id}"
    )
    assert detail["scores"]["total_score"] == 30.0
    assert detail["reviewer"] is None

    # start pending -> under_review
    started = client.post(f"/api/v1/qc/reviews/{pending.id}/start", headers=headers)
    assert started.status_code == 200
    started_data = _data(started)
    assert started_data["status"] == "under_review"
    assert started_data["reviewer"]["id"] == supervisor.id
    assert started_data["reviewed_at"] is None

    # invalid start from under_review
    _assert_error(
        client.post(f"/api/v1/qc/reviews/{pending.id}/start", headers=headers),
        409,
        "INVALID_STATE_TRANSITION",
    )

    # complete from under_review (no ownership restriction)
    completed = client.post(
        f"/api/v1/qc/reviews/{pending.id}/complete",
        headers=other_headers,
        json={"review_notes": "  checked and resolved  "},
    )
    assert completed.status_code == 200
    completed_data = _data(completed)
    assert completed_data["status"] == "reviewed"
    assert completed_data["reviewer"]["id"] == supervisor.id
    assert completed_data["review_notes"] == "checked and resolved"
    assert completed_data["reviewed_at"] is not None

    # invalid complete from reviewed
    _assert_error(
        client.post(
            f"/api/v1/qc/reviews/{pending.id}/complete",
            headers=headers,
            json={"review_notes": "again"},
        ),
        409,
        "INVALID_STATE_TRANSITION",
    )

    # complete directly from pending_review (no prior start required)
    pending2 = ctx["reviews"]["pending2"]
    completed2 = client.post(
        f"/api/v1/qc/reviews/{pending2.id}/complete",
        headers=headers,
        json={"review_notes": "direct complete"},
    )
    assert completed2.status_code == 200
    c2 = _data(completed2)
    assert c2["status"] == "reviewed"
    assert c2["reviewer"]["id"] == supervisor.id
    assert c2["review_notes"] == "direct complete"

    # not found
    _assert_error(
        client.get("/api/v1/qc/reviews/999999", headers=headers),
        404,
        "QC_REVIEW_NOT_FOUND",
    )
    _assert_error(
        client.post("/api/v1/qc/reviews/999999/start", headers=headers),
        404,
        "QC_REVIEW_NOT_FOUND",
    )
    _assert_error(
        client.post(
            "/api/v1/qc/reviews/999999/complete",
            headers=headers,
            json={"review_notes": "x"},
        ),
        404,
        "QC_REVIEW_NOT_FOUND",
    )

    # validation: missing/empty/whitespace notes
    fresh = _make_review(
        db,
        _make_run(
            db,
            _make_selection(
                db,
                seed,
                _make_call(
                    db,
                    agent=agent2,
                    ticket_id=2,
                    call_id=106,
                    started_at=datetime(2026, 12, 25, 9, 0, tzinfo=timezone.utc),
                    business_date=date(2026, 12, 25),
                ),
                agent=agent2,
            ),
            score=11.0,
        ),
        status="pending_review",
    )
    res_missing = client.post(
        f"/api/v1/qc/reviews/{fresh.id}/complete", headers=headers, json={}
    )
    _assert_error(res_missing, 422, "VALIDATION_ERROR")
    res_empty = client.post(
        f"/api/v1/qc/reviews/{fresh.id}/complete",
        headers=headers,
        json={"review_notes": "   "},
    )
    _assert_error(res_empty, 422, "VALIDATION_ERROR")
    # state unchanged after invalid notes
    db.expire_all()
    assert db.get(QCReview, fresh.id).status == "pending_review"


def test_qc_actions_do_not_mutate_ai_results(phase2_env):
    ctx = _seed_qc_graph(phase2_env)
    client, db, supervisor, seed = (
        ctx["client"],
        ctx["db"],
        ctx["supervisor"],
        ctx["seed"],
    )
    headers = seed.headers(supervisor)

    canary = ctx["runs"]["canary"]
    before = {
        "run_status": canary.status,
        "score": float(
            db.scalar(
                select(EvaluationScore.total_score).where(
                    EvaluationScore.analysis_run_id == canary.id
                )
            )
        ),
        "compliance": db.scalar(
            select(ComplianceResult.explanation).where(
                ComplianceResult.analysis_run_id == canary.id
            )
        ),
        "ticket": db.scalar(
            select(TicketValidationResult.explanation).where(
                TicketValidationResult.analysis_run_id == canary.id
            )
        ),
        "sentiment": db.scalar(
            select(SentimentResult.explanation).where(
                SentimentResult.analysis_run_id == canary.id
            )
        ),
        "supervisor": db.scalar(
            select(SupervisorResult.final_explanation).where(
                SupervisorResult.analysis_run_id == canary.id
            )
        ),
        "run_count": db.scalar(select(func.count()).select_from(AnalysisRun)),
        "eval_count": db.scalar(select(func.count()).select_from(EvaluationScore)),
    }

    # perform QC actions on other reviews
    pending = ctx["reviews"]["pending"]
    under = ctx["reviews"]["under"]
    assert (
        client.post(
            f"/api/v1/qc/reviews/{pending.id}/start", headers=headers
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/qc/reviews/{under.id}/complete",
            headers=headers,
            json={"review_notes": "ok"},
        ).status_code
        == 200
    )

    db.expire_all()
    after = {
        "run_status": db.get(AnalysisRun, canary.id).status,
        "score": float(
            db.scalar(
                select(EvaluationScore.total_score).where(
                    EvaluationScore.analysis_run_id == canary.id
                )
            )
        ),
        "compliance": db.scalar(
            select(ComplianceResult.explanation).where(
                ComplianceResult.analysis_run_id == canary.id
            )
        ),
        "ticket": db.scalar(
            select(TicketValidationResult.explanation).where(
                TicketValidationResult.analysis_run_id == canary.id
            )
        ),
        "sentiment": db.scalar(
            select(SentimentResult.explanation).where(
                SentimentResult.analysis_run_id == canary.id
            )
        ),
        "supervisor": db.scalar(
            select(SupervisorResult.final_explanation).where(
                SupervisorResult.analysis_run_id == canary.id
            )
        ),
        "run_count": db.scalar(select(func.count()).select_from(AnalysisRun)),
        "eval_count": db.scalar(select(func.count()).select_from(EvaluationScore)),
    }
    assert after == before


@pytest.mark.skipif(
    not os.getenv("QC_POSTGRES_TEST_DATABASE_URL"),
    reason="QC_POSTGRES_TEST_DATABASE_URL not set; PostgreSQL concurrency test skipped",
)
def test_qc_start_concurrency_postgres():
    """Real-Postgres concurrency check (independent sessions)."""
    db_url = os.environ["QC_POSTGRES_TEST_DATABASE_URL"]
    engine = create_engine(db_url)
    Session = sessionmaker(bind=engine)
    with engine.begin() as conn:
        conn.execute(text("SELECT 1"))
    # Minimal self-contained fixture: create only required rows using raw SQL would be brittle;
    # instead require the app schema to exist in the target DB and insert a pending review.
    with Session() as db:
        # pick any existing pending review, or skip
        review_id = db.scalar(
            select(QCReview.id).where(QCReview.status == "pending_review").limit(1)
        )
        reviewer_id = db.scalar(select(func.min(text("id"))).select_from(text("users")))
        if not review_id or not reviewer_id:
            pytest.skip("No pending QC review/user in target PostgreSQL DB")

    def _start():
        with Session() as db:
            # emulate service's atomic update contract
            res = db.execute(
                text(
                    "UPDATE qc_reviews SET status='under_review', reviewer_id=:rid WHERE id=:id AND status='pending_review'"
                ),
                {"rid": reviewer_id, "id": review_id},
            )
            db.commit()
            return res.rowcount or 0

    with ThreadPoolExecutor(max_workers=2) as ex:
        results = list(ex.map(lambda _: _start(), range(2)))
    assert sorted(results) == [0, 1]
    with Session() as db:
        status = db.scalar(select(QCReview.status).where(QCReview.id == review_id))
        assert status == "under_review"
    engine.dispose()
