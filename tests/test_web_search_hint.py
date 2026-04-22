from app.agent_runner import _mandatory_web_search_hint


def test_hint_true_beneficios():
    assert _mandatory_web_search_hint("solo quiero saber los beneficios de esta rutina")


def test_hint_true_buscar():
    assert _mandatory_web_search_hint("crees poder buscar algo de esto?")


def test_hint_true_busca_informacion_sin_espacio_raro():
    assert _mandatory_web_search_hint("busca informacion sobre el cardo mariano")


def test_hint_true_informacion_sobre():
    assert _mandatory_web_search_hint("dame información sobre el tema")


def test_hint_true_informacion_de():
    assert _mandatory_web_search_hint("quiero que me des informacion de cardo mariano")


def test_hint_true_cardo_sabes():
    assert _mandatory_web_search_hint("sabes lo que es el cardo mariano")


def test_hint_true_internet():
    assert _mandatory_web_search_hint("mira en internet si eso es cierto")


def test_hint_false_hola():
    assert not _mandatory_web_search_hint("hola")
