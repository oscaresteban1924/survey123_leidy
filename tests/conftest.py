"""Los ensayos nunca escriben en el registro de publicaciones del usuario."""
import pytest


@pytest.fixture(autouse=True)
def isolated_publication_registry(tmp_path, monkeypatch):
    monkeypatch.setenv("SURVEY_GINF_PUBLICATION_DB", str(tmp_path / "publication-state.sqlite"))
