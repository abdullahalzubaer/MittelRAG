"""The connector with a small folder, an invented embedding model and Qdrant in memory: no server is needed."""

import pytest
from qdrant_client import QdrantClient

from mittelrag import connector, index


def fake_embed(model, texts):
    return [[1.0, 0.0] if "hotel" in t.lower() else [0.0, 1.0] for t in texts]


@pytest.fixture
def share(tmp_path, monkeypatch):
    monkeypatch.setattr(connector.llm, "embed", fake_embed)
    folder = tmp_path / "share"
    (folder / "hr").mkdir(parents=True)
    (folder / "hr" / "travel.md").write_text("# Travel\n\nA hotel night costs at most 110 euro.")
    (folder / "leave.txt").write_text("Leave\n\nEveryone has 30 days of leave.")
    (folder / "safety.md").write_text("Safety\n\nWear a helmet in the hall.")
    return folder, index.open_index("test", index.Settings("english", "fake", 200, 10), QdrantClient(":memory:"))


def counts(report):
    return [len(report[k]) for k in ("new", "changed", "deleted", "unchanged", "failed")]


def found(db, question):
    """Paths found by both searches; the embedding search always returns the nearest passage."""
    return {h["path"] for h in index.keyword_search(db, question)}, index.embedding_search(db, question, 1)[0]["path"]


def test_new_changed_deleted(share):
    folder, db = share
    assert counts(connector.sync(folder, db)) == [3, 0, 0, 0, 0]
    assert counts(connector.sync(folder, db)) == [0, 0, 0, 3, 0]
    assert found(db, "hotel") == ({"hr/travel.md"}, "hr/travel.md")

    (folder / "hr" / "travel.md").write_text("# Travel\n\nA hotel night costs at most 140 euro.")
    report = connector.sync(folder, db)
    assert counts(report) == [0, 1, 0, 2, 0] and report["embedded_passages"] == 1
    assert not index.keyword_search(db, "110") and index.keyword_search(db, "140")

    (folder / "hr" / "travel.md").unlink()
    assert counts(connector.sync(folder, db)) == [0, 0, 1, 2, 0]
    assert not index.keyword_search(db, "hotel")
    assert "hr/travel.md" not in {h["path"] for h in index.embedding_search(db, "hotel")}
    assert db.client.count("test").count == 2  # nothing is left behind


def test_lost_folder_deletes_nothing(share):
    folder, db = share
    connector.sync(folder, db)
    for file in (folder / "leave.txt", folder / "safety.md"):
        file.unlink()
    with pytest.raises(connector.TooManyDeleted):
        connector.sync(folder, db)
    assert index.keyword_search(db, "helmet")
    connector.sync(folder, db, force=True)
    assert not index.keyword_search(db, "helmet")
    with pytest.raises(FileNotFoundError):
        connector.sync(folder / "missing", db)


def test_model_down_still_deletes_and_continues_later(share, monkeypatch):
    folder, db = share
    connector.sync(folder, db)
    (folder / "leave.txt").unlink()
    (folder / "new.md").write_text("Bikes\n\nBikes can be rented.")

    def down(model, texts):
        raise RuntimeError("model down")

    monkeypatch.setattr(connector.llm, "embed", down)
    with pytest.raises(RuntimeError):
        connector.sync(folder, db)
    assert not index.keyword_search(db, "leave") and not index.keyword_search(db, "bikes")
    monkeypatch.setattr(connector.llm, "embed", fake_embed)
    assert counts(connector.sync(folder, db)) == [1, 0, 0, 2, 0]
    assert index.keyword_search(db, "bikes")


def test_broken_file_is_reported_and_the_rest_continues(share):
    folder, db = share
    (folder / "broken.txt").write_bytes(b"\xff\xfe\x00broken")
    (folder / "photo.jpg").write_bytes(b"x")
    report = connector.sync(folder, db)
    assert counts(report) == [3, 0, 0, 0, 1]
    assert report["failed"] == ["broken.txt"] and report["skipped"] == ["photo.jpg"]


def test_empty_file_removes_the_old_version(share):
    folder, db = share
    connector.sync(folder, db)
    (folder / "leave.txt").write_text(" \n")
    assert connector.sync(folder, db)["skipped"] == ["leave.txt"]
    assert not index.keyword_search(db, "leave")


def test_half_stored_document_is_repaired(share, monkeypatch):
    folder, db = share
    (folder / "long.md").write_text("Long\n\n" + "\n\n".join(f"Paragraph {i} " + "word " * 30 for i in range(5)))
    monkeypatch.setattr(index, "POINTS_PER_REQUEST", 2)
    real, calls = db.client.upsert, []

    def stops(*args, **kwargs):
        calls.append(1)
        if len(calls) > 1:
            raise RuntimeError("stopped")
        return real(*args, **kwargs)

    monkeypatch.setattr(db.client, "upsert", stops)
    with pytest.raises(RuntimeError):
        connector.sync(folder, db)
    assert index.documents(db) == {"long.md": ""}
    monkeypatch.setattr(db.client, "upsert", real)
    connector.sync(folder, db)
    assert counts(connector.sync(folder, db)) == [0, 0, 0, 4, 0]


def test_other_settings_are_an_error(share):
    _, db = share
    with pytest.raises(ValueError):
        index.open_index("test", index.Settings("english", "other model", 200, 10), db.client)


def test_keyword_score_is_bm25(share):
    """The same score as calculated by hand for a word in 1 of 3 passages."""
    from math import log
    folder, db = share
    connector.sync(folder, db)
    words = len(index.stems("Safety Wear a helmet in the hall.", "english"))
    weight = 2.2 / (1 + 1.2 * (0.25 + 0.75 * words / 10))
    assert index.keyword_search(db, "helmet")[0]["score"] == pytest.approx(log(1 + 2.5 / 1.5) * weight, abs=1e-3)


def test_split_keeps_every_word():
    text = "First part. " * 30 + "\n\n" + "line one\nline two\n" * 20 + "\n\n" + "x" * 250 + "\n\nshort"
    passages = connector.split(text, 100)
    assert max(map(len, passages)) <= 100
    assert "".join("".join(passages).split()) == "".join(text.split())
    assert connector.split("", 100) == []


@pytest.mark.parametrize("question", ['"hotel" AND (', "hotel*", "NOT hotel", "hotel: 110?"])
def test_special_characters_are_only_words(share, question):
    folder, db = share
    connector.sync(folder, db)
    assert "hr/travel.md" in {h["path"] for h in index.keyword_search(db, question)}
    assert index.keyword_search(db, "?!") == index.keyword_search(db, "is the") == []


def test_german_word_forms(tmp_path, monkeypatch):
    monkeypatch.setattr(connector.llm, "embed", fake_embed)
    (tmp_path / "a.md").write_text("Prüfungen\n\nDie Rechnungen werden geprüft.", encoding="utf-8")
    db = index.open_index("test", index.Settings("german", "fake", 200, 10), QdrantClient(":memory:"))
    connector.sync(tmp_path, db)
    assert index.keyword_search(db, "Rechnung") and index.keyword_search(db, "Prüfung")


def test_each_role_finds_only_what_it_may_read(share):
    folder, db = share
    (folder / "hr" / "dismissal.md").write_text("Hotel manager\n\nThe hotel closes and the manager must go.")
    connector.sync(folder, db)
    index.set_needs(db, "hr/travel.md", ["personal"])
    index.set_needs(db, "safety.md", ["internal"])
    index.set_needs(db, "hr/dismissal.md", ["confidential", "personal"])  # needs both rights; leave.txt has no label

    def visible(role):
        by_words = {h["path"] for w in ("hotel", "helmet", "leave") for h in index.keyword_search(db, w, role=role)}
        by_meaning = {h["path"] for h in index.embedding_search(db, "hotel", role=role)}
        assert by_words == by_meaning
        return by_words

    assert visible("employee") == {"safety.md"} == visible("management")
    assert visible("hr") == {"safety.md", "hr/travel.md"}
    assert visible("managing director") == {"safety.md", "hr/travel.md", "hr/dismissal.md"}  # still not leave.txt
    assert len(visible(None)) == 4
    with pytest.raises(KeyError):  # an unknown role is an error, not full access
        visible("visitor")


def test_changed_document_is_hidden_until_labelled_again(share):
    folder, db = share
    connector.sync(folder, db)
    index.set_needs(db, "safety.md", ["public"])
    assert index.keyword_search(db, "helmet", role="employee")
    (folder / "safety.md").write_text("Safety\n\nThe helmet supplier gives us a secret discount.")
    connector.sync(folder, db)
    assert not index.keyword_search(db, "helmet", role="employee")


def test_new_and_changed_files_get_a_label(share, monkeypatch):
    folder, db = share
    asked = []

    def tag(docs, model, pool, think_first):
        asked.append(len(docs))
        broken = [any("helmet" in text for text in passages) for passages in docs]
        return [{"first": [{"by": "error" if b else model}], "needs": ["internal"]} for b in broken]

    monkeypatch.setattr(connector.policy, "tag_documents", tag)
    connector.sync(folder, db)
    assert not index.keyword_search(db, "hotel", role="employee")  # hidden until it has a label
    report = connector.label(folder, db)
    assert set(report["labelled"]) == {"hr/travel.md", "leave.txt"} and report["failed"] == ["safety.md"]
    assert index.keyword_search(db, "hotel", role="employee")
    assert not index.keyword_search(db, "helmet", role="employee")  # the model failed: still hidden, tried again

    (folder / "hr" / "travel.md").write_text("# Travel\n\nA hotel night costs at most 140 euro.")
    connector.sync(folder, db)
    assert not index.keyword_search(db, "hotel", role="employee")
    connector.label(folder, db)
    assert index.keyword_search(db, "140", role="employee") and asked == [3, 2]

    monkeypatch.setattr(connector, "MAX_LABELS", 0)
    assert connector.label(folder, db)["left"] == ["safety.md"]
