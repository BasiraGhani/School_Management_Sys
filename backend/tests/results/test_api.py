"""Annual results API (P6-03). The school is in tests/marks/helpers.py."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.audit import AuditLog
from app.core.permissions import Role
from app.modules.results.models import AnnualResult
from app.modules.users.models import User
from tests.auth.helpers import bearer, error_code, login
from tests.factories import _DEFAULT_HASH, DEFAULT_PASSWORD
from tests.marks.helpers import H, School, mark


class Results(School):
    """The marks school with a final exam too, and helpers to fill and lock sheets."""

    def __init__(self, client: TestClient, headers: H) -> None:
        super().__init__(client, headers)
        self.final = client.post(
            "/api/v1/exams",
            headers=self.admin,
            json={
                "academic_year_id": self.exam["academic_year_id"],
                "name": "Final",
                "kind": "final",
            },
        ).json()
        client.post(f"/api/v1/exams/{self.final['id']}/open", headers=self.admin)

    def sheets_of(self, exam: dict[str, Any]) -> dict[str, dict[str, Any]]:
        listed = self.client.get(
            f"/api/v1/exams/{exam['id']}/mark-sheets",
            headers=self.admin,
            params={"section_id": self.a["id"]},
        ).json()["sheets"]
        return {s["subject_code"]: s for s in listed}

    def fill(
        self, exam: dict[str, Any], code: str, *marks: dict[str, Any], lock: bool = True
    ) -> None:
        sheet = self.sheets_of(exam)[code]
        assert self.enter(self.admin, sheet, *marks).status_code == 200
        assert self.post(self.admin, sheet, "submit").status_code == 200
        if lock:
            assert self.post(self.admin, sheet, "lock").status_code == 200

    def fill_all(self) -> None:
        """MATH: Ali 30 + 50, Zahra 20 + absent; DARI: Ali 35 + 55, Zahra 30 + 40."""
        self.fill(self.exam, "MATH", mark(self.ali, 30), mark(self.zahra, 20))
        self.fill(self.exam, "DARI", mark(self.ali, 35), mark(self.zahra, 30))
        self.fill(self.final, "MATH", mark(self.ali, 50), mark(self.zahra, absent=True))
        self.fill(self.final, "DARI", mark(self.ali, 55), mark(self.zahra, 40))

    def url(self, action: str = "") -> str:
        return f"/api/v1/sections/{self.a['id']}/results" + (f"/{action}" if action else "")


@pytest.fixture
def school(client: TestClient, headers: H) -> Results:
    return Results(client, headers)


@pytest.fixture
def karim(client: TestClient, db_session: Session, school: Results) -> dict[str, str]:
    user = db_session.scalars(select(User).where(User.username == "karim")).one()
    user.password_hash, user.must_change_password = _DEFAULT_HASH, False
    db_session.flush()
    return bearer(login(client, "karim", DEFAULT_PASSWORD).json()["access_token"])


# --- compute ----------------------------------------------------------------------------------


def test_compute_needs_every_sheet_locked(client: TestClient, school: Results) -> None:
    school.fill(school.exam, "MATH", mark(school.ali, 30), mark(school.zahra, 20))
    school.fill(school.exam, "DARI", mark(school.ali, 35), mark(school.zahra, 30), lock=False)

    response = client.post(school.url("compute"), headers=school.admin)

    assert response.status_code == 409
    assert error_code(response) == "sheets_not_locked"
    sheets = {
        (s["exam_kind"], s["subject_code"]): s["status"]
        for s in response.json()["error"]["details"]["sheets"]
    }
    assert sheets == {
        ("midterm", "DARI"): "submitted",
        ("final", "MATH"): "missing",
        ("final", "DARI"): "missing",
    }


def test_compute_and_read_the_results(
    client: TestClient, school: Results, db_session: Session
) -> None:
    school.fill_all()

    response = client.post(school.url("compute"), headers=school.admin)

    assert response.status_code == 200, response.text
    data = response.json()
    assert (data["section_name"], data["finalized_at"]) == ("A", None)
    ali, zahra = data["results"]
    assert (ali["first_name"], ali["total"], ali["max_total"], ali["percentage_x100"]) == (
        "Ali",
        170,
        200,
        8500,
    )
    assert (ali["outcome"], ali["rank"], ali["failed_subjects"]) == ("pass", 1, 0)
    # Zahra's final absence in MATH counts as 0: 20 + 0 < 40.
    assert (zahra["outcome"], zahra["rank"], zahra["failed_subjects"], zahra["total"]) == (
        "conditional",
        None,
        1,
        90,
    )
    math = next(s for s in zahra["subjects"] if s["subject_code"] == "MATH")
    assert (math["midterm_marks"], math["final_marks"], math["final_absent"], math["passed"]) == (
        20,
        None,
        True,
        False,
    )
    assert client.get(school.url(), headers=school.admin).json() == data
    entry = db_session.scalars(
        select(AuditLog).where(AuditLog.entity_type == "section_results")
    ).one()
    assert entry.action == "generate"
    assert entry.summary == "Computed the results of Grade 7 A: 1 pass, 1 conditional"


def test_recompute_replaces_the_snapshot(
    client: TestClient, school: Results, db_session: Session
) -> None:
    school.fill_all()
    first = client.post(school.url("compute"), headers=school.admin).json()
    client.post(
        f"/api/v1/enrollments/{school.zahra['id']}/result/override",
        headers=school.admin,
        json={"outcome": "pass", "reason": "Medical certificate"},
    )

    again = client.post(school.url("compute"), headers=school.admin).json()

    count = db_session.scalar(select(func.count()).select_from(AnnualResult))
    assert count == 2
    assert again["computed_at"] >= first["computed_at"]
    zahra = again["results"][1]
    assert (zahra["outcome"], zahra["override_reason"]) == ("conditional", None)


def test_a_withdrawn_student_gets_no_result(
    client: TestClient, headers: H, school: Results
) -> None:
    from app.core import clock

    school.fill_all()
    withdrawn = client.post(
        f"/api/v1/enrollments/{school.zahra['id']}/withdraw",
        headers=headers[Role.REGISTRAR],
        json={"date": clock.today().isoformat(), "reason": "Moved"},
    )
    assert withdrawn.status_code == 200, withdrawn.text

    response = client.post(school.url("compute"), headers=school.admin)

    assert [r["first_name"] for r in response.json()["results"]] == ["Ali"]


# --- finalise, reopen, override ---------------------------------------------------------------


def test_finalised_results_block_compute_and_unlock_until_reopened(
    client: TestClient, school: Results, db_session: Session
) -> None:
    school.fill_all()
    client.post(school.url("compute"), headers=school.admin)

    final = client.post(school.url("finalize"), headers=school.admin)
    assert final.status_code == 200
    assert final.json()["finalized_at"] is not None
    again = client.post(school.url("compute"), headers=school.admin)
    math = school.sheets_of(school.exam)["MATH"]
    unlock = school.post(school.admin, math, "unlock", {"reason": "Fix"})
    twice = client.post(school.url("finalize"), headers=school.admin)
    for response in (again, unlock, twice):
        assert (response.status_code, error_code(response)) == (409, "results_finalized")

    reopened = client.post(
        school.url("reopen"), headers=school.admin, json={"reason": "Wrong mark"}
    )

    assert reopened.status_code == 200
    assert reopened.json()["finalized_at"] is None
    assert client.post(school.url("compute"), headers=school.admin).status_code == 200
    actions = db_session.scalars(
        select(AuditLog.action)
        .where(AuditLog.entity_type == "section_results")
        .order_by(AuditLog.id)
    ).all()
    assert actions == ["generate", "finalize", "unlock", "generate"]


def test_finalising_needs_results_and_reopening_needs_final_results(
    client: TestClient, school: Results
) -> None:
    nothing = client.post(school.url("finalize"), headers=school.admin)
    not_final = client.post(school.url("reopen"), headers=school.admin)

    assert error_code(nothing) == "no_results"
    assert error_code(not_final) == "invalid_transition"


def test_an_admin_overrides_an_outcome_with_a_reason(
    client: TestClient, school: Results, db_session: Session
) -> None:
    school.fill_all()
    client.post(school.url("compute"), headers=school.admin)
    url = f"/api/v1/enrollments/{school.zahra['id']}/result/override"

    no_reason = client.post(url, headers=school.admin, json={"outcome": "pass"})
    response = client.post(
        url, headers=school.admin, json={"outcome": "pass", "reason": "Medical certificate"}
    )

    assert no_reason.status_code == 422
    assert response.status_code == 200
    result = response.json()
    assert (result["outcome"], result["override_reason"], result["rank"]) == (
        "pass",
        "Medical certificate",
        None,
    )
    assert result["overridden_by"] is not None
    entry = db_session.scalars(
        select(AuditLog).where(AuditLog.entity_type == "annual_result")
    ).one()
    assert entry.action == "override"
    assert entry.summary.endswith("from conditional to pass: Medical certificate")


def test_reopen_and_override_are_for_admins(
    client: TestClient, school: Results, db_session: Session
) -> None:
    from app.modules.results import service

    school.fill_all()
    client.post(school.url("compute"), headers=school.admin)
    registrar = db_session.scalars(select(User).where(User.username == "as-registrar")).one()

    with pytest.raises(Exception) as refused:
        service.override(
            db_session,
            actor=registrar,
            enrollment_id=school.ali["id"],
            outcome=service.engine.Outcome.FAIL,
            reason="x",
        )

    assert getattr(refused.value, "code", None) == "forbidden"


# --- reading ----------------------------------------------------------------------------------


def test_a_teacher_reads_only_their_sections(
    client: TestClient, school: Results, karim: dict[str, str]
) -> None:
    school.fill_all()
    client.post(school.url("compute"), headers=school.admin)

    mine = client.get(school.url(), headers=karim)
    one = client.get(f"/api/v1/enrollments/{school.ali['id']}/result", headers=karim)
    other = client.get(f"/api/v1/sections/{school.b['id']}/results", headers=karim)

    assert (mine.status_code, one.status_code) == (200, 200)
    assert (other.status_code, error_code(other)) == (403, "out_of_scope")


def test_an_enrollment_without_a_result_is_404(client: TestClient, school: Results) -> None:
    response = client.get(f"/api/v1/enrollments/{school.ali['id']}/result", headers=school.admin)

    assert (response.status_code, error_code(response)) == (404, "not_found")


def test_a_section_without_results_reads_empty(client: TestClient, school: Results) -> None:
    data = client.get(school.url(), headers=school.admin).json()

    assert (data["results"], data["computed_at"]) == ([], None)


# --- rule 28 ----------------------------------------------------------------------------------


@pytest.mark.parametrize("role", [Role.REGISTRAR, Role.TEACHER, Role.ACCOUNTANT])
def test_compute_and_finalise_need_results_compute(
    client: TestClient, headers: H, school: Results, role: Role
) -> None:
    user = headers[role]
    for action in ("compute", "finalize", "reopen"):
        assert client.post(school.url(action), headers=user).status_code == 403
    override = client.post(
        f"/api/v1/enrollments/{school.ali['id']}/result/override",
        headers=user,
        json={"outcome": "pass", "reason": "x"},
    )
    assert override.status_code == 403


def test_reading_needs_results_read(client: TestClient, headers: H, school: Results) -> None:
    assert client.get(school.url(), headers=headers[Role.ACCOUNTANT]).status_code == 403
    assert client.get(school.url(), headers=headers[Role.REGISTRAR]).status_code == 200
    assert client.get(school.url()).status_code == 401


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("post", "/api/v1/sections/9999/results/compute", None),
        ("get", "/api/v1/sections/9999/results", None),
        ("post", "/api/v1/sections/9999/results/finalize", None),
        ("post", "/api/v1/sections/9999/results/reopen", None),
        ("get", "/api/v1/enrollments/9999/result", None),
        ("post", "/api/v1/enrollments/9999/result/override", {"outcome": "pass", "reason": "x"}),
    ],
)
def test_unknown_ids_are_404(
    client: TestClient, school: Results, method: str, path: str, body: Any
) -> None:
    response = client.request(method, path, headers=school.admin, json=body)

    assert response.status_code == 404
    assert error_code(response) == "not_found"
