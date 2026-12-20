from kunta import jsonio
from kunta.imported import prune_imported


def _meeting(root, slug, body_id, date, url, imported):
    m = {"id": f"x/{slug}/{date}", "body_id": body_id, "date": date, "source_url": url}
    if imported:
        m["source_ids"] = {"import": "terveyshamsteri"}
    jsonio.write(root / "x" / "meetings" / date[:4] / f"{slug}--{date}.json", {"meeting": m, "items": []})


def test_prune_imported_drops_only_duplicates(tmp_path):
    jsonio.write(
        tmp_path / "x" / "bodies.json",
        [
            {"id": "x/aluehallitus", "name_fi": "Aluehallitus"},
            {"id": "x/alue-hallitus", "name_fi": "Alue-hallitus"},
            {"id": "x/aluevaltuusto", "name_fi": "Aluevaltuusto"},
        ],
    )
    _meeting(tmp_path, "aluehallitus", "x/aluehallitus", "2025-09-01", "https://a/1", False)
    _meeting(tmp_path, "alue-hallitus", "x/alue-hallitus", "2025-09-01", "https://b/1", True)  # same name
    _meeting(tmp_path, "aluevaltuusto", "x/aluevaltuusto", "2025-09-01", "https://a/2", True)  # kept
    _meeting(tmp_path, "aluehallitus", "x/aluehallitus", "2025-09-08", "https://a/3", True)  # same id
    removed = prune_imported("x", tmp_path)
    assert [p.name for p in removed] == ["alue-hallitus--2025-09-01.json"]
    assert len(list((tmp_path / "x" / "meetings").glob("*/*.json"))) == 3
