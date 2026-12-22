from kunta.adapters.tweb import MINUTES_LIST, MINUTES_LIST_PLAIN, TwebAdapter


def test_plain_minutes_list_from_the_start():
    # Janakkala answers 403 under /ktwebbin/dbisa.dll/, which would stop the host for the run.
    plain = TwebAdapter(None, "https://janakkala.tweb.fi")
    plain.configure({"tweb_plain_minutes": True})
    assert plain._minutes_list == MINUTES_LIST_PLAIN
    default = TwebAdapter(None, "https://rauma-julkaisu.tweb.fi")
    default.configure({})
    assert default._minutes_list == MINUTES_LIST
