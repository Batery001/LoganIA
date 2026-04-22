from app.agent_runner import _build_auto_web_query


def test_build_query_includes_thread_and_user():
    thread = "Usuario: hablo de vinagre de manzana en ayunas."
    q = _build_auto_web_query("quiero los beneficios", thread)
    assert "beneficios" in q.lower()
    assert "vinagre" in q.lower() or "apple" in q.lower()


def test_build_query_pads_short_generic():
    q = _build_auto_web_query("busca en internet", "")
    assert len(q.split()) >= 6
