import pytest

from app.common.exceptions import ConflictError, NotFoundError
from app.db.repository import Repository


def test_put_and_get(repo: Repository):
    item = {"PK": "TEST#1", "SK": "DATA", "name": "test"}
    repo.put("SESSION-PREP", item)
    result = repo.get("SESSION-PREP", "TEST#1", "DATA")
    assert result is not None
    assert result["name"] == "test"


def test_get_nonexistent(repo: Repository):
    result = repo.get("SESSION-PREP", "NOPE#1", "DATA")
    assert result is None


def test_get_or_raise_found(repo: Repository):
    item = {"PK": "TEST#2", "SK": "DATA", "value": 42}
    repo.put("SESSION-PREP", item)
    result = repo.get_or_raise("SESSION-PREP", "TEST#2", "DATA")
    assert result["value"] == 42


def test_get_or_raise_not_found(repo: Repository):
    with pytest.raises(NotFoundError):
        repo.get_or_raise("SESSION-PREP", "NOPE#1", "DATA")


def test_put_duplicate_raises_conflict(repo: Repository):
    item = {"PK": "TEST#3", "SK": "DATA"}
    repo.put("SESSION-PREP", item)
    with pytest.raises(ConflictError):
        repo.put("SESSION-PREP", item)


def test_query(repo: Repository):
    for i in range(5):
        repo.put("SESSION-PREP", {"PK": "LIST#1", "SK": f"ITEM#{i}", "idx": i})
    items, cursor = repo.query("SESSION-PREP", "LIST#1", sk_prefix="ITEM#")
    assert len(items) == 5
    assert cursor is None


def test_query_with_limit(repo: Repository):
    for i in range(5):
        repo.put("SESSION-PREP", {"PK": "LIST#2", "SK": f"ITEM#{i}", "idx": i})
    items, cursor = repo.query("SESSION-PREP", "LIST#2", sk_prefix="ITEM#", limit=3)
    assert len(items) == 3
    assert cursor is not None

    # Get remaining
    items2, cursor2 = repo.query("SESSION-PREP", "LIST#2", sk_prefix="ITEM#", limit=3, cursor=cursor)
    assert len(items2) == 2
    assert cursor2 is None


def test_update(repo: Repository):
    repo.put("SESSION-PREP", {"PK": "UPD#1", "SK": "DATA", "name": "old"})
    result = repo.update("SESSION-PREP", "UPD#1", "DATA", {"name": "new"})
    assert result["name"] == "new"


def test_delete(repo: Repository):
    repo.put("SESSION-PREP", {"PK": "DEL#1", "SK": "DATA"})
    repo.delete("SESSION-PREP", "DEL#1", "DATA")
    assert repo.get("SESSION-PREP", "DEL#1", "DATA") is None


def test_query_gsi(repo: Repository):
    repo.put("SESSION-PREP", {"PK": "U#1", "SK": "PROFILE", "GSI1PK": "EMAIL#a@b.com", "name": "A"})
    repo.put("SESSION-PREP", {"PK": "U#2", "SK": "PROFILE", "GSI1PK": "EMAIL#c@d.com", "name": "C"})
    items, _ = repo.query_gsi("SESSION-PREP", "GSI1", "EMAIL#a@b.com")
    assert len(items) == 1
    assert items[0]["name"] == "A"
