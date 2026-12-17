from shows2me.cli import source_is_approved

def test_approval_requires_all_flags():
    assert source_is_approved({"enabled":True,"approved":True,"terms_reviewed":True})
    assert not source_is_approved({"enabled":True,"approved":False,"terms_reviewed":True})
    assert not source_is_approved({"enabled":True,"approved":True,"terms_reviewed":False})
    assert not source_is_approved({"enabled":True,"terms_reviewed":True})
