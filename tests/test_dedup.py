from jobhunt.pipeline.dedup import fingerprint, normalize


def test_normalize_lowercases_strips_punct_and_noise():
    assert normalize("  Senior  Python, Engineer!! ") == "python engineer"
    assert normalize(None) == ""


def test_fingerprint_uses_external_id_when_present():
    # Same id, different displayed title → same fingerprint (it's the same posting).
    a = fingerprint("linkedin", "12345", "Senior Python Engineer", "Acme", "NYC")
    b = fingerprint("linkedin", "12345", "Python Engineer", "Acme", "Remote")
    assert a == b


def test_fingerprint_distinct_ids_differ():
    a = fingerprint("linkedin", "1", "Python Engineer", "Acme", "NYC")
    b = fingerprint("linkedin", "2", "Python Engineer", "Acme", "NYC")
    assert a != b


def test_fingerprint_content_fallback_without_id():
    # No id → content hash collapses seniority/location noise for the same role.
    a = fingerprint("linkedin", None, "Senior Python Engineer", "Acme", "New York")
    b = fingerprint("linkedin", None, "Python Engineer", "Acme", "New York")
    assert a == b


def test_fingerprint_is_64_hex():
    fp = fingerprint("linkedin", "1", "x", "y", "z")
    assert len(fp) == 64 and all(c in "0123456789abcdef" for c in fp)
