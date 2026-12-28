"""Tests for user models"""

import datetime
import hashlib

import pytest
from argon2 import PasswordHasher
from pydantic import ValidationError

from ilc_models import (
    Bookmark,
    User,
    UserPublic,
)


class TestUser:
    def test_verifies_password(self):
        user = User.create(email="user@user.com", password="abcde")
        assert user.verify_password("abcde")

    def test_fails_password_check(self):
        user = User.create(email="user@user.com", password="abcde")
        assert not user.verify_password("12345")

    def test_verify_returns_false_for_malformed_hash(self):
        user = User(email="user@user.com", password_hash="not-a-hash", username="user")
        assert not user.verify_password("abcde")

    def test_verify_returns_false_for_empty_hash(self):
        user = User(email="user@user.com", password_hash="", username="user")
        assert not user.verify_password("abcde")

    @pytest.mark.parametrize("password", [None, 123, b"abcde", ""])
    def test_invalid_password_raises_validation_error(self, password):
        with pytest.raises(ValidationError, match="non-empty string"):
            User.model_validate({"email": "user@user.com", "password": password})

    def test_create_rejects_empty_password(self):
        with pytest.raises(ValidationError):
            User.create(email="user@user.com", password="")

    def test_create_defaults_username_to_email_local_part(self):
        user = User.create(email="someone@user.com", password="abcde")
        assert user.username == "someone"

    def test_create_uses_given_username(self):
        user = User.create(email="someone@user.com", password="abcde", username="bob")
        assert user.username == "bob"

    @pytest.mark.parametrize("username", [None, ""])
    def test_create_falls_back_to_email_when_username_blank(self, username):
        user = User.create(
            email="someone@user.com", password="abcde", username=username
        )
        assert user.username == "someone"

    def test_create_defaults_status_to_pending(self):
        user = User.create(email="user@user.com", password="abcde")
        assert user.status == "pending"

    def test_create_uses_given_status(self):
        user = User.create(email="user@user.com", password="abcde", status="active")
        assert user.status == "active"

    def test_create_rejects_invalid_status(self):
        with pytest.raises(ValidationError):
            User.create(email="user@user.com", password="abcde", status="banned")  # ty: ignore[invalid-argument-type]

    def test_password_and_hash_together_raises(self):
        stored = User.create(email="user@user.com", password="abcde")
        with pytest.raises(ValidationError, match="not both"):
            User.model_validate(
                {
                    "email": "user@user.com",
                    "password_hash": stored.password_hash,
                    "password": "",
                }
            )

    def test_validator_hashes_password_without_mutating_input(self):
        data = {"email": "user@user.com", "password": "abcde", "username": "user"}
        user = User.model_validate(data)
        assert user.verify_password("abcde")
        assert data == {
            "email": "user@user.com",
            "password": "abcde",
            "username": "user",
        }

    def test_verify_does_not_modify_outdated_hash(self):
        old_hash = PasswordHasher(time_cost=1).hash("abcde")
        user = User(email="user@user.com", password_hash=old_hash, username="user")
        assert user.verify_password("abcde")
        assert user.password_hash == old_hash

    def test_needs_rehash_for_outdated_hash_until_password_is_set(self):
        old_hash = PasswordHasher(time_cost=1).hash("abcde")
        user = User(email="user@user.com", password_hash=old_hash, username="user")
        assert user.needs_rehash()

        user.set_password("fghij")
        assert not user.needs_rehash()
        assert user.verify_password("fghij")
        assert not user.verify_password("abcde")

    def test_new_user_does_not_need_rehash(self):
        user = User.create(email="user@user.com", password="abcde")
        assert not user.needs_rehash()

    @pytest.mark.parametrize("password_hash", ["", "not-a-hash"])
    def test_malformed_hash_needs_rehash(self, password_hash):
        user = User(email="user@user.com", password_hash=password_hash, username="user")
        assert user.needs_rehash()

    @pytest.mark.parametrize("password", [None, 123, ""])
    def test_set_password_rejects_invalid_password(self, password):
        user = User.create(email="user@user.com", password="abcde")
        old_hash = user.password_hash
        with pytest.raises(ValueError, match="non-empty string"):
            user.set_password(password)
        assert user.password_hash == old_hash

    @pytest.mark.parametrize("email", ["not-an-email", "", "user@"])
    def test_invalid_email_raises_validation_error(self, email):
        with pytest.raises(ValidationError):
            User.create(email=email, password="abcde")
        with pytest.raises(ValidationError):
            UserPublic(email=email, username="user")

    def test_repr_hides_password_hash(self):
        user = User.create(email="user@user.com", password="abcde")
        assert "password_hash" not in repr(user)
        assert user.password_hash not in repr(user)

    def test_dump_includes_password_hash(self):
        user = User.create(email="user@user.com", password="abcde")
        assert user.model_dump()["password_hash"] == user.password_hash

    def test_public_user_omits_password_hash(self):
        user = User.create(email="user@user.com", password="abcde")
        public = UserPublic.model_validate(user.model_dump())
        assert public.email == user.email
        assert "password_hash" not in public.model_dump()
        assert not hasattr(public, "password_hash")


class TestUserCreatedAt:
    def test_create_sets_created_at_to_now_utc(self):
        before = datetime.datetime.now(datetime.timezone.utc)
        user = User.create(email="user@user.com", password="abcde")
        after = datetime.datetime.now(datetime.timezone.utc)
        assert user.created_at is not None
        assert user.created_at.utcoffset() == datetime.timedelta(0)
        assert before <= user.created_at <= after

    def test_missing_created_at_stays_none_on_load(self):
        # A user stored before created_at existed must not get a made-up value.
        doc = {"email": "user@user.com", "username": "user", "password_hash": "x"}
        assert User.model_validate(doc).created_at is None
        assert UserPublic(email="user@user.com", username="user").created_at is None

    def test_missing_created_at_round_trips_as_none(self):
        doc = {"email": "user@user.com", "username": "user", "password_hash": "x"}
        user = User.model_validate(doc)
        assert User.model_validate(user.model_dump()).created_at is None

    def test_naive_created_at_is_treated_as_utc(self):
        # pymongo returns naive UTC datetimes unless tz_aware=True.
        naive = datetime.datetime(2025, 8, 1, 12, 30)
        user = UserPublic(email="user@user.com", username="user", created_at=naive)
        assert user.created_at == datetime.datetime(
            2025, 8, 1, 12, 30, tzinfo=datetime.timezone.utc
        )

    def test_aware_created_at_is_normalised_to_utc(self):
        bst = datetime.timezone(datetime.timedelta(hours=1))
        aware = datetime.datetime(2025, 8, 1, 13, 30, tzinfo=bst)
        user = UserPublic(email="user@user.com", username="user", created_at=aware)
        assert user.created_at is not None
        assert user.created_at.tzinfo == datetime.timezone.utc
        assert user.created_at == datetime.datetime(
            2025, 8, 1, 12, 30, tzinfo=datetime.timezone.utc
        )

    def test_iso_string_created_at_is_parsed(self):
        user = UserPublic(
            email="user@user.com", username="user", created_at="2025-08-01T12:30:00Z"
        )
        assert user.created_at == datetime.datetime(
            2025, 8, 1, 12, 30, tzinfo=datetime.timezone.utc
        )

    def test_loaded_and_new_users_are_comparable(self):
        new = User.create(email="new@user.com", password="abcde")
        stored = new.model_dump()
        stored["created_at"] = stored["created_at"].replace(tzinfo=None)
        loaded = User.model_validate(stored)
        assert loaded.created_at == new.created_at
        assert loaded.created_at is not None and new.created_at is not None
        assert loaded.created_at <= datetime.datetime.now(datetime.timezone.utc)

    def test_created_at_round_trips_through_dump(self):
        user = User.create(email="user@user.com", password="abcde")
        assert User.model_validate(user.model_dump()).created_at == user.created_at
        assert (
            User.model_validate_json(user.model_dump_json()).created_at
            == user.created_at
        )

    def test_invalid_created_at_raises(self):
        with pytest.raises(ValidationError):
            UserPublic(email="user@user.com", username="user", created_at="not-a-date")


class TestUserTeams:
    def test_teams_default_to_empty_list(self):
        user = User.create(email="user@user.com", password="abcde")
        assert user.teams == []

    def test_teams_default_is_not_shared(self):
        first = UserPublic(email="a@user.com", username="a")
        second = UserPublic(email="b@user.com", username="b")
        first.teams.append("Celtic")
        assert second.teams == []

    def test_teams_round_trip_through_dump(self):
        user = User.create(email="user@user.com", password="abcde")
        user.teams = ["Celtic", "Hibernian"]
        assert User.model_validate(user.model_dump()).teams == ["Celtic", "Hibernian"]

    def test_teams_are_cleaned(self):
        user = UserPublic(
            email="user@user.com",
            username="user",
            teams=[" Celtic ", "", "  ", "Hibernian", "Celtic", "celtic"],
        )
        assert user.teams == ["Celtic", "Hibernian", "celtic"]

    def test_create_uses_given_teams(self):
        user = User.create(
            email="user@user.com", password="abcde", teams=["Celtic", "Celtic"]
        )
        assert user.teams == ["Celtic"]


CHART_KEY = hashlib.sha256(b"chart").hexdigest()


class TestBookmark:
    def test_default_id_is_random_alphanumeric(self):
        first = Bookmark(title="a", chart_key=CHART_KEY)
        second = Bookmark(title="a", chart_key=CHART_KEY)
        assert len(first.id) == 12
        assert first.id.isascii() and first.id.isalnum()
        assert first.id != second.id

    def test_created_at_defaults_to_now_utc(self):
        before = datetime.datetime.now(datetime.timezone.utc)
        bookmark = Bookmark(title="a", chart_key=CHART_KEY)
        after = datetime.datetime.now(datetime.timezone.utc)
        assert before <= bookmark.created_at <= after
        assert bookmark.created_at.utcoffset() == datetime.timedelta(0)

    def test_naive_created_at_is_treated_as_utc(self):
        naive = datetime.datetime(2026, 1, 2, 3, 4)
        bookmark = Bookmark(title="a", chart_key=CHART_KEY, created_at=naive)
        assert bookmark.created_at == naive.replace(tzinfo=datetime.timezone.utc)

    def test_aware_created_at_is_normalised_to_utc(self):
        plus_one = datetime.timezone(datetime.timedelta(hours=1))
        aware = datetime.datetime(2026, 1, 2, 3, 4, tzinfo=plus_one)
        bookmark = Bookmark(title="a", chart_key=CHART_KEY, created_at=aware)
        assert bookmark.created_at == aware
        assert bookmark.created_at.utcoffset() == datetime.timedelta(0)

    @pytest.mark.parametrize(
        ("title", "slug"), [("My Chart!", "my-chart"), ("!!!", "bookmark")]
    )
    def test_url(self, title, slug):
        bookmark = Bookmark(title=title, chart_key=CHART_KEY, id="abc123")
        assert bookmark.url == f"abc123/{slug}"

    @pytest.mark.parametrize(
        "bookmark_id", ["", "a/b", "a b", "a-b", "a_b", "é", "abc\n"]
    )
    def test_invalid_id_raises(self, bookmark_id):
        with pytest.raises(ValidationError):
            Bookmark(title="a", chart_key=CHART_KEY, id=bookmark_id)

    @pytest.mark.parametrize(
        "chart_key",
        [
            "",
            CHART_KEY.upper(),
            CHART_KEY[:-1],
            CHART_KEY + "0",
            "g" * 64,
            CHART_KEY + "\n",
        ],
    )
    def test_invalid_chart_key_raises(self, chart_key):
        with pytest.raises(ValidationError):
            Bookmark(title="a", chart_key=chart_key)

    @pytest.mark.parametrize("field", ["title", "chart_key"])
    def test_required_fields(self, field):
        data = {"title": "a", "chart_key": CHART_KEY}
        del data[field]
        with pytest.raises(ValidationError, match=field):
            Bookmark.model_validate(data)

    @pytest.mark.parametrize(
        ("title", "slug"), [("", "bookmark"), ("Ünïcode Çhart", "unicode-chart")]
    )
    def test_url_for_empty_and_non_ascii_titles(self, title, slug):
        bookmark = Bookmark(title=title, chart_key=CHART_KEY, id="abc123")
        assert bookmark.url == f"abc123/{slug}"

    def test_url_follows_title_but_keeps_id(self):
        bookmark = Bookmark(title="Old", chart_key=CHART_KEY, id="abc123")
        bookmark.title = "New"
        assert bookmark.url == "abc123/new"

    def test_url_is_not_stored(self):
        assert "url" not in Bookmark(title="a", chart_key=CHART_KEY).model_dump()

    def test_default_view_defaults_to_line(self):
        assert Bookmark(title="a", chart_key=CHART_KEY).default_view == "Line"

    @pytest.mark.parametrize("view", ["Line", "Bar", "Pie", "Table", "List"])
    def test_valid_default_views(self, view):
        bookmark = Bookmark(title="a", chart_key=CHART_KEY, default_view=view)
        restored = Bookmark.model_validate(bookmark.model_dump())
        assert restored.default_view == view

    @pytest.mark.parametrize("view", ["line", "Scatter", ""])
    def test_invalid_default_view_raises(self, view):
        data = {"title": "a", "chart_key": CHART_KEY, "default_view": view}
        with pytest.raises(ValidationError, match="default_view"):
            Bookmark.model_validate(data)

    @pytest.mark.parametrize("field", ["shared", "show_username"])
    def test_privacy_fields_default_to_private(self, field):
        # Stored bookmarks without the fields must load as private.
        stored = {"title": "a", "chart_key": CHART_KEY, "id": "abc123"}
        assert getattr(Bookmark.model_validate(stored), field) is False

    @pytest.mark.parametrize(
        ("shared", "show_username"), [(True, False), (False, True)]
    )
    def test_privacy_fields_round_trip(self, shared, show_username):
        bookmark = Bookmark(
            title="a",
            chart_key=CHART_KEY,
            shared=shared,
            show_username=show_username,
        )
        for restored in (
            Bookmark.model_validate(bookmark.model_dump()),
            Bookmark.model_validate_json(bookmark.model_dump_json()),
        ):
            assert restored.shared is shared
            assert restored.show_username is show_username


class TestUserPrivacy:
    def test_new_and_stored_users_default_to_private(self):
        doc = {"email": "user@user.com", "username": "user", "password_hash": "x"}
        for user in (
            User.create(email="user@user.com", password="abcde"),
            User.model_validate(doc),
            UserPublic(email="user@user.com", username="user"),
        ):
            assert user.share_bookmarks is False
            assert user.show_username is False

    @pytest.mark.parametrize(
        ("share_bookmarks", "show_username"), [(True, False), (False, True)]
    )
    def test_settings_round_trip(self, share_bookmarks, show_username):
        user = User.create(email="user@user.com", password="abcde")
        user.share_bookmarks = share_bookmarks
        user.show_username = show_username
        for restored in (
            User.model_validate(user.model_dump()),
            UserPublic.model_validate(user.model_dump()),
            UserPublic.model_validate_json(user.model_dump_json()),
        ):
            assert restored.share_bookmarks is share_bookmarks
            assert restored.show_username is show_username

    def test_settings_do_not_change_saved_bookmarks(self):
        user = UserPublic(
            email="user@user.com",
            username="user",
            share_bookmarks=True,
            show_username=True,
            bookmarks=[{"title": "a", "chart_key": CHART_KEY}],
        )
        assert user.bookmarks[0].shared is False
        assert user.bookmarks[0].show_username is False


class TestUserBookmarks:
    def test_bookmarks_default_is_not_shared(self):
        first = UserPublic(email="a@user.com", username="a")
        second = UserPublic(email="b@user.com", username="b")
        first.bookmarks.append(Bookmark(title="a", chart_key=CHART_KEY))
        assert second.bookmarks == []

    def test_bookmarks_round_trip_through_dump(self):
        user = User.create(email="user@user.com", password="abcde")
        user.bookmarks = [Bookmark(title="a", chart_key=CHART_KEY)]
        assert User.model_validate(user.model_dump()).bookmarks == user.bookmarks

    def test_duplicate_ids_raise(self):
        bookmark = Bookmark(title="a", chart_key=CHART_KEY)
        with pytest.raises(ValidationError, match="unique"):
            UserPublic(
                email="user@user.com",
                username="user",
                bookmarks=[bookmark, bookmark],
            )

    def test_duplicate_ids_raise_for_different_bookmarks(self):
        bookmarks = [
            Bookmark(title="a", chart_key=CHART_KEY, id="same"),
            Bookmark(title="b", chart_key="0" * 64, id="same"),
        ]
        with pytest.raises(ValidationError, match="unique"):
            UserPublic(email="user@user.com", username="user", bookmarks=bookmarks)

    def test_distinct_bookmarks_keep_their_order(self):
        # The same chart may be bookmarked twice, and IDs are case-sensitive.
        bookmarks = [
            Bookmark(title="a", chart_key=CHART_KEY, id="b"),
            Bookmark(title="a", chart_key=CHART_KEY, id="B"),
            Bookmark(title="a", chart_key=CHART_KEY, id="a"),
        ]
        user = UserPublic(email="user@user.com", username="user", bookmarks=bookmarks)
        assert [bookmark.id for bookmark in user.bookmarks] == ["b", "B", "a"]

    def test_new_and_stored_users_without_bookmarks_have_none(self):
        assert User.create(email="user@user.com", password="abcde").bookmarks == []
        doc = {"email": "user@user.com", "username": "user", "password_hash": "x"}
        assert User.model_validate(doc).bookmarks == []

    def test_loads_stored_bookmarks_with_naive_timestamps(self):
        # pymongo returns plain dicts holding naive UTC datetimes.
        stored = {"title": "a", "chart_key": CHART_KEY, "id": "abc123"}
        stored["created_at"] = datetime.datetime(2026, 1, 2, 3, 4)
        user = User.model_validate(
            {
                "email": "user@user.com",
                "username": "user",
                "password_hash": "x",
                "bookmarks": [stored],
            }
        )
        assert user.bookmarks[0].id == "abc123"
        assert user.bookmarks[0].created_at == datetime.datetime(
            2026, 1, 2, 3, 4, tzinfo=datetime.timezone.utc
        )

    def test_bookmarks_survive_json_round_trip_to_public_user(self):
        user = User.create(email="user@user.com", password="abcde")
        user.bookmarks = [Bookmark(title="a", chart_key=CHART_KEY)]
        public = UserPublic.model_validate_json(user.model_dump_json())
        assert public.bookmarks == user.bookmarks
