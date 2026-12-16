from highlighter.config import enclosing_repo


def test_enclosing_repo(tmp_path):
    (tmp_path / "repo/.git").mkdir(parents=True)
    (tmp_path / "repo/clips").mkdir()
    (tmp_path / "elsewhere").mkdir()
    assert enclosing_repo(tmp_path / "repo/clips") == (tmp_path / "repo").resolve()
    assert enclosing_repo(tmp_path / "elsewhere") is None
