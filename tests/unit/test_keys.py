from app.db import keys


def test_pk_org():
    assert keys.pk_org("org123") == "ORG#org123"


def test_pk_user():
    assert keys.pk_user("user123") == "USER#user123"


def test_sk_plan():
    assert keys.sk_plan("plan123") == "PLAN#plan123"


def test_sk_question():
    assert keys.sk_question("q123") == "Q#q123"


def test_sk_framework():
    assert keys.sk_framework("fw123") == "FW#fw123"


def test_sk_task():
    assert keys.sk_task("task123") == "TASK#task123"


def test_gsi1pk_email():
    assert keys.gsi1pk_email("test@example.com") == "EMAIL#test@example.com"


def test_gsi1pk_category():
    assert keys.gsi1pk_category("technical") == "CAT#technical"


def test_gsi1pk_type():
    assert keys.gsi1pk_type("behavioral") == "TYPE#behavioral"


def test_sk_session():
    assert keys.sk_session("sess123") == "SESS#sess123"
