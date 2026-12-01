import json
from pathlib import Path


def test_linkcheck_resolves_wrapped_label_from_guide_directory(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    from check_links import check

    guide_path = "docs/setup/containers/knowledge-retrieval.md"
    guide = tmp_path / guide_path
    guide.parent.mkdir(parents=True)
    script = tmp_path / "scripts/synthetic_smoke.py"
    script.parent.mkdir()
    script.touch()
    (tmp_path / "public-docs.json").write_text(json.dumps({"documents": [guide_path]}))

    wrong = "../../scripts/synthetic_smoke.py"
    guide.write_text(f"# Retrieval\nThe [synthetic smoke\ntest]({wrong}) verifies reads.\n")
    errors, _, _, _ = check(tmp_path)
    assert errors == [f"{guide_path}:2: missing target: {wrong}"]

    guide.write_text(guide.read_text().replace(wrong, "../" + wrong))
    assert check(tmp_path) == ([], 1, 1, 0)
