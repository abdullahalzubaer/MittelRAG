import pytest

from mittelrag import monitoring, service


@pytest.fixture(autouse=True)
def monitoring_folder(monkeypatch, tmp_path):
    """Tests never write into the real monitoring files."""
    monkeypatch.setattr(monitoring, "FOLDER", tmp_path)
    monkeypatch.setattr(service, "FEEDBACK", tmp_path / "feedback.jsonl")
