from app.whatsapp import normalize_whatsapp_wa_id


def test_normalize_digits_only():
    assert normalize_whatsapp_wa_id("5215512345678") == "5215512345678"


def test_normalize_strips_prefix_junk():
    assert normalize_whatsapp_wa_id("whatsapp:+5215512345678") == "5215512345678"
