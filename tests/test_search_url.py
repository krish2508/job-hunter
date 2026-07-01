from urllib.parse import parse_qs, urlparse

from jobhunt.sources.base import SearchParams
from jobhunt.sources.linkedin.search import build_search_url


def _qs(url: str) -> dict:
    return {k: v[0] for k, v in parse_qs(urlparse(url).query).items()}


def test_build_search_url_basic():
    url = build_search_url(SearchParams(keywords="Python Engineer", location="United States"))
    q = _qs(url)
    assert q["keywords"] == "Python Engineer"
    assert q["location"] == "United States"


def test_build_search_url_filters_and_pagination():
    params = SearchParams(
        keywords="Backend",
        remote=["remote", "hybrid"],
        date_posted="past_week",
        experience_levels=["mid", "senior"],
    )
    q = _qs(build_search_url(params, start=25))
    assert q["f_WT"] == "2,3"
    assert q["f_E"] == "4,5"
    assert q["f_TPR"] == "r604800"
    assert q["start"] == "25"


def test_build_search_url_omits_unknown_values():
    q = _qs(build_search_url(SearchParams(keywords="x", date_posted="any")))
    assert "f_TPR" not in q
    assert "f_WT" not in q
    assert "start" not in q
