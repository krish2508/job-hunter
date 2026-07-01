from jobhunt.core.config import HardFilters
from jobhunt.db.models import Job
from jobhunt.pipeline.filters import evaluate_hard_filters


def _job(**kw) -> Job:
    defaults = dict(title="Python Engineer", company="Acme", location="India", source="linkedin",
                    url="u", fingerprint="f")
    defaults.update(kw)
    return Job(**defaults)


def test_passes_when_no_filters():
    assert evaluate_hard_filters(_job(), HardFilters()) == []


def test_excluded_company_and_title():
    hf = HardFilters(excluded_companies=["Acme"], excluded_title_keywords=["intern"])
    fired = evaluate_hard_filters(_job(title="Intern Engineer"), hf)
    assert any("excluded company" in f for f in fired)
    assert any("excluded title" in f for f in fired)


def test_require_remote():
    hf = HardFilters(require_remote=True)
    assert evaluate_hard_filters(_job(remote_type="onsite"), hf)
    assert evaluate_hard_filters(_job(remote_type="remote"), hf) == []


def test_min_salary():
    hf = HardFilters(min_salary=100000)
    assert evaluate_hard_filters(_job(salary_max=80000), hf)
    assert evaluate_hard_filters(_job(salary_max=120000), hf) == []


def test_allowed_locations_allows_remote():
    hf = HardFilters(allowed_locations=["India"])
    assert evaluate_hard_filters(_job(location="USA", remote_type="onsite"), hf)
    assert evaluate_hard_filters(_job(location="USA", remote_type="remote"), hf) == []
