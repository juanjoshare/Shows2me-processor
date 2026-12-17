from shows2me.cli import source_is_approved

def test_source_requires_all_three_approval_flags():
    assert source_is_approved({"enabled": True, "approved": True, "terms_reviewed": True})

def test_source_is_skipped_when_any_approval_flag_is_missing_or_false():
    assert not source_is_approved({"enabled": True, "approved": True, "terms_reviewed": False})
    assert not source_is_approved({"enabled": True, "terms_reviewed": True})
    assert not source_is_approved({"enabled": False, "approved": True, "terms_reviewed": True})
    assert not source_is_approved({"enabled": "true", "approved": True, "terms_reviewed": True})
