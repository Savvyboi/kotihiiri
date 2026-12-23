import importlib.util
import json
from pathlib import Path

from kunta.text import strip_codes

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("restrip_pii", ROOT / "scripts" / "restrip_pii.py")
restrip = importlib.util.module_from_spec(spec)
spec.loader.exec_module(restrip)

IBAN = "FI49 5000 9420 0287 30"  # a valid example account (checksum OK), not a real person's


def test_strip_codes_keeps_title_ids():
    assert (
        strip_codes("Rakennuslupa 564-2026-182, Oomi Solar Oy") == "Rakennuslupa 564-2026-182, Oomi Solar Oy"
    )
    assert strip_codes(f"Tilinkäyttöoikeudet {IBAN}") == "Tilinkäyttöoikeudet [poistettu]"


def test_restrip_rewrites_stored_text(tmp_path, monkeypatch):
    place = tmp_path / "kunta" / "meetings" / "2026"
    place.mkdir(parents=True)
    doc = {
        "meeting": {"id": "kunta/kh/2026-01-01", "attendance": []},
        "items": [
            {
                "id": "kunta/kh/2026-01-01/1",
                "title": "Pankkitilien käyttöoikeudet, asia 2026-123",
                "content_sha256": "abc",
                "sections": [
                    {"type": "decision", "text": f"Nordea: {IBAN}, Danske Bank: {IBAN.replace(' ', '')}"}
                ],
                "statements": [],
                "motions": [],
                "votes": [],
            }
        ],
    }
    path = place / "kunta-kh--2026-01-01.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    monkeypatch.setattr(restrip, "DATA", tmp_path)
    assert restrip.main(["--dry-run"]) == 0
    assert "FI49" in path.read_text(encoding="utf-8")
    assert restrip.main([]) == 0
    out = json.loads(path.read_text(encoding="utf-8"))
    item = out["items"][0]
    assert "FI49" not in item["sections"][0]["text"]
    assert item["title"] == "Pankkitilien käyttöoikeudet, asia 2026-123"
    assert item["content_sha256"] == "abc"
    # a second run changes nothing
    before = path.read_bytes()
    restrip.main([])
    assert path.read_bytes() == before
