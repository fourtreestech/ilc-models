"""Tests for league parsing"""

import gc
import json
import threading

import pytest

from ilc_models import League, gc_paused, parse_leagues


@pytest.fixture(scope="module")
def docs(ilc_fake):
    return [ilc_fake.league().model_dump(mode="json") for _ in range(2)]


@pytest.fixture(autouse=True)
def restore_gc():
    enabled = gc.isenabled()
    yield
    (gc.enable if enabled else gc.disable)()


def from_dicts(data):
    return [League(**doc) for doc in json.loads(data)]


def outcome(parse, data):
    try:
        return parse(data)
    except Exception as exc:
        errors = getattr(exc, "errors", lambda: None)()
        return type(exc), str(exc), repr(errors), repr(exc.__context__)


class TestParseLeagues:
    @pytest.mark.parametrize("convert", [str, str.encode])
    def test_matches_construction_from_dicts(self, docs, convert):
        data = json.dumps(docs)
        leagues = parse_leagues(convert(data))
        expected = from_dicts(data)

        assert leagues == expected
        assert [x.model_dump() for x in leagues] == [x.model_dump() for x in expected]
        assert [x.model_fields_set for x in leagues] == [
            x.model_fields_set for x in expected
        ]

    @pytest.mark.parametrize(
        "change",
        [
            {"start": "2025-02-30"},
            {"start": "nonsense"},
            {"league_id": 0},
            {"teams": "not a list"},
            {"rounds": []},
            {"rounds": {"1": [{}]}},
            {"coverage": None},
        ],
    )
    def test_errors_are_unchanged(self, docs, change):
        data = json.dumps([docs[0], docs[1] | change])
        result = outcome(parse_leagues, data)

        assert isinstance(result, tuple)
        assert result == outcome(from_dicts, data)

    @pytest.mark.parametrize(
        "data", ["", "[", "[1]", "[null]", "{}", "1", '{"a": 1}', "[{}]", "[]"]
    )
    def test_odd_input_behaves_as_before(self, data):
        assert outcome(parse_leagues, data) == outcome(from_dicts, data)

    def test_other_encodings_and_duplicate_keys(self, docs):
        data = json.dumps(docs)
        duplicated = data.replace('{"league_id":', '{"name": "x", "league_id":', 1)

        assert parse_leagues(data.encode("utf-16")) == from_dicts(data)
        assert parse_leagues(duplicated) == from_dicts(duplicated)

    @pytest.mark.parametrize("data", ["[]", "[{}]"])
    def test_restores_gc(self, data):
        gc.enable()
        outcome(parse_leagues, data)
        assert gc.isenabled()


class TestGcPaused:
    def test_pauses_and_restores(self):
        gc.enable()
        with gc_paused():
            assert not gc.isenabled()
        assert gc.isenabled()

    def test_leaves_gc_disabled(self):
        gc.disable()
        with gc_paused():
            pass
        assert not gc.isenabled()

    def test_restores_after_exception(self):
        gc.enable()
        with pytest.raises(RuntimeError), gc_paused():
            raise RuntimeError
        assert gc.isenabled()

    def test_nested(self):
        gc.enable()
        with gc_paused():
            with gc_paused():
                pass
            assert not gc.isenabled()
        assert gc.isenabled()

    def test_overlapping_threads(self):
        gc.enable()
        entered, release = threading.Event(), threading.Event()

        def hold():
            with gc_paused():
                entered.set()
                release.wait(timeout=5)

        thread = threading.Thread(target=hold)
        with gc_paused():
            thread.start()
            assert entered.wait(timeout=5)

        # The first pause has ended but the other thread's has not
        assert not gc.isenabled()
        release.set()
        thread.join(timeout=5)
        assert gc.isenabled()
