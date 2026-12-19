"""Contract tests for magik_nl_character_randomizer (README section 9).

Covers the WaifuDB record mapping, execution-time random selection, locked
snapshot validation, modifier suppression, and best-effort picture lookup.
The provider is faked by setting attributes on the stub PromptServer
instance, mirroring the external backend's provider registration.

Run from the workspace root, inside an isolated dev environment:

    .dev-comfyui/dev-venv/bin/python -m unittest discover -s comfyui-magik-meta-prompter/tests -v
"""

import json
import unittest

import _stubs

PROVIDER_ATTR = "magik_waifudb_random_character"
PICTURE_ATTR = "magik_waifudb_character_picture"


class CharacterFieldsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pkg, cls.instance = _stubs.setup()
        cls.mod = _stubs.submodule("magik_nl_character_randomizer")

    @classmethod
    def tearDownClass(cls):
        _stubs.teardown()

    def test_maps_buckets_and_normalizes_tags(self):
        character = {
            "char_id": 42,
            "danbooru_tag": "alice_smith",
            "original_input": "Alice Smith",
            "eye_color": "blue_eyes",
            "breast_size": "large_breasts",
            "hair_color_1": "blonde_hair",
            "hair_color_2": "blue_hair",
            "hairstyle_1": "long_hair",
            "hairstyle_2": "",
            "hairstyle_3": None,
            "hairstyle_4": "  ",
            "others": "multicolored hair",
            "common_outfits": "school_uniform, swimsuit",
            "clothing_pieces": "swimsuit",
            "clothing_accessories": "",
        }
        fields = self.mod.character_fields(character)
        self.assertEqual(fields["GIRL_FACE"], "alice smith, blue eyes")
        self.assertEqual(fields["GIRL_NOFACE"],
                         "large breasts, blonde hair, blue hair, long hair, "
                         "multicolored hair")
        self.assertEqual(fields["CHARACTER_CLOTHES"], "school uniform, swimsuit")

    def test_parentheses_escaped_and_duplicates_removed(self):
        character = {"char_id": 1, "danbooru_tag": "alice (slight)",
                     "eye_color": "alice (slight)"}
        fields = self.mod.character_fields(character)
        self.assertEqual(fields["GIRL_FACE"], r"alice \(slight\)")

    def test_second_hair_color_only_when_multicolored(self):
        base = {"char_id": 1, "danbooru_tag": "x",
                "hair_color_1": "black hair", "hair_color_2": "white hair",
                "others": ""}
        without = self.mod.character_fields(dict(base))
        self.assertNotIn("white hair", without["GIRL_NOFACE"])
        with_ = self.mod.character_fields(dict(base, others="multicolored_hair"))
        self.assertIn("white hair", with_["GIRL_NOFACE"])

    def test_identity_fallback_chain(self):
        # tag -> original input -> "Character <id>"
        self.assertEqual(self.mod.character_fields({"char_id": 7})["GIRL_FACE"],
                         "Character 7")
        blank = self.mod.character_fields(
            {"char_id": 7, "danbooru_tag": "", "original_input": "   "})
        self.assertEqual(blank["GIRL_FACE"], "Character 7")
        fallback = self.mod.character_fields(
            {"char_id": 7, "original_input": "Fallback Name"})
        self.assertTrue(fallback["GIRL_FACE"].startswith("Fallback Name"))


class ResolveRandomCharacterTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pkg, cls.instance = _stubs.setup()
        cls.mod = _stubs.submodule("magik_nl_character_randomizer")

    @classmethod
    def tearDownClass(cls):
        _stubs.teardown()

    def _kwargs(self, **over):
        kwargs = {"randomize_character_1": True}
        kwargs.update(over)
        return kwargs

    def test_disabled_passes_through_same_object(self):
        kwargs = {"randomize_character_1": False, "GIRL_FACE_1": "manual"}
        resolved, selection = self.mod.resolve_random_character(1, kwargs)
        self.assertIs(resolved, kwargs)
        self.assertIsNone(selection)

    def test_missing_provider_errors_explicitly(self):
        if hasattr(self.instance, PROVIDER_ATTR):
            delattr(self.instance, PROVIDER_ATTR)
        with self.assertRaises(RuntimeError) as ctx:
            self.mod.resolve_random_character(1, self._kwargs())
        self.assertIn("updated Magik WaifuDB backend", str(ctx.exception))

    def test_provider_called_without_filters_when_empty(self):
        calls = []

        def provider(filters=None):
            calls.append(filters)
            return {"char_id": 5, "danbooru_tag": "eve"}

        setattr(self.instance, PROVIDER_ATTR, provider)
        try:
            for payload in (None, "", "{}"):
                calls.clear()
                over = {} if payload is None else {"random_character_filters_1": payload}
                _, selection = self.mod.resolve_random_character(1, self._kwargs(**over))
                self.assertEqual(calls, [None])
                self.assertEqual(selection["id"], "5")
        finally:
            delattr(self.instance, PROVIDER_ATTR)

    def test_filters_forwarded_to_provider(self):
        calls = []

        def provider(filters=None):
            calls.append(filters)
            return {"char_id": 5, "danbooru_tag": "eve"}

        setattr(self.instance, PROVIDER_ATTR, provider)
        try:
            self.mod.resolve_random_character(
                1, self._kwargs(
                    random_character_filters_1='{"pool": "all", "eye_color": "blue_eyes"}'))
            self.assertEqual(calls, [{"pool": "all", "eye_color": "blue_eyes"}])
        finally:
            delattr(self.instance, PROVIDER_ATTR)

    def test_invalid_provider_result_errors(self):
        setattr(self.instance, PROVIDER_ATTR, lambda filters=None: {})
        try:
            with self.assertRaises(RuntimeError):
                self.mod.resolve_random_character(1, self._kwargs())
        finally:
            delattr(self.instance, PROVIDER_ATTR)

    def test_bad_filters_json_errors(self):
        setattr(self.instance, PROVIDER_ATTR, lambda filters=None: {"char_id": 1})
        try:
            with self.assertRaises(RuntimeError) as ctx:
                self.mod.resolve_random_character(
                    1, self._kwargs(random_character_filters_1='{"pool":'))
            self.assertIn("Randomize failed", str(ctx.exception))
        finally:
            delattr(self.instance, PROVIDER_ATTR)

    def test_identity_override_and_modifier_suppression(self):
        character = {"char_id": 9, "danbooru_tag": "mira",
                     "eye_color": "red_eyes", "breast_size": "small_breasts",
                     "hair_color_1": "pink_hair"}
        setattr(self.instance, PROVIDER_ATTR, lambda filters=None: character)
        try:
            kwargs = self._kwargs(
                GIRL_FACE_1="old face", GIRL_NOFACE_1="old body",
                teenager_1=True, aged_up_1=True, slim_1=True,
                suffix_1="Portrait", CHARACTER_CLOTHES_1="dress",
                random_outfit_1=True)
            resolved, selection = self.mod.resolve_random_character(1, kwargs)
            self.assertNotEqual(resolved["GIRL_FACE_1"], "old face")
            self.assertNotEqual(resolved["GIRL_NOFACE_1"], "old body")
            # Identity-only override: modifiers forced off for this draw...
            self.assertEqual(resolved["teenager_1"], False)
            self.assertEqual(resolved["aged_up_1"], False)
            self.assertEqual(resolved["slim_1"], False)
            # ...while everything else stays untouched.
            self.assertEqual(resolved["suffix_1"], "Portrait")
            self.assertEqual(resolved["CHARACTER_CLOTHES_1"], "dress")
            self.assertEqual(resolved["random_outfit_1"], True)
            self.assertEqual(selection["name"], "mira")
            self.assertEqual(selection["fields"]["GIRL_FACE"], "mira, red eyes")
            self.assertEqual(selection["nl_girl_description"], "")
            self.assertEqual(selection["nl_clothing"], "")
        finally:
            delattr(self.instance, PROVIDER_ATTR)

    def test_locked_snapshot_reused_without_provider(self):
        if hasattr(self.instance, PROVIDER_ATTR):
            delattr(self.instance, PROVIDER_ATTR)
        snapshot = {"id": "7", "name": "Alice",
                    "fields": {"GIRL_FACE": "locked face", "GIRL_NOFACE": "locked body"},
                    "nl_girl_description": "nl girl", "nl_clothing": "nl clothes"}
        kwargs = self._kwargs(
            random_character_locked_1=True,
            random_character_data_1=json.dumps(snapshot),
            teenager_1=True)
        resolved, selection = self.mod.resolve_random_character(1, kwargs)
        self.assertEqual(resolved["GIRL_FACE_1"], "locked face")
        self.assertEqual(resolved["GIRL_NOFACE_1"], "locked body")
        self.assertEqual(resolved["nl_girl_description_1"], "nl girl")
        self.assertEqual(resolved["teenager_1"], False)
        self.assertEqual(selection["id"], "7")

    def test_invalid_snapshots_error(self):
        bad = [
            "not json",
            json.dumps({"name": "Alice",  # missing id
                        "fields": {"GIRL_FACE": "f", "GIRL_NOFACE": "n"}}),
            json.dumps({"id": "7",  # missing name
                        "fields": {"GIRL_FACE": "f", "GIRL_NOFACE": "n"}}),
            json.dumps({"id": "7", "name": "Alice",
                        "fields": {"GIRL_FACE": "f"}}),  # missing GIRL_NOFACE
            json.dumps({"id": "7", "name": "Alice", "fields": "nope"}),
            json.dumps(["not", "an", "object"]),
        ]
        for payload in bad:
            kwargs = self._kwargs(random_character_locked_1=True,
                                  random_character_data_1=payload)
            with self.assertRaises(RuntimeError) as ctx:
                self.mod.resolve_random_character(1, kwargs)
            self.assertIn("Locked character", str(ctx.exception))


class ExecutionPictureTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pkg, cls.instance = _stubs.setup()
        cls.mod = _stubs.submodule("magik_nl_character_randomizer")

    @classmethod
    def tearDownClass(cls):
        _stubs.teardown()

    def test_selection_id_wins(self):
        self.assertEqual(self.mod.execution_picture("name", {"id": "9"}), "9")

    def test_empty_selection_id_falls_through_to_provider(self):
        setattr(self.instance, PICTURE_ATTR, lambda name: 3)
        try:
            self.assertEqual(self.mod.execution_picture("eve", {"id": ""}), 3)
        finally:
            delattr(self.instance, PICTURE_ATTR)

    def test_provider_lookup(self):
        setattr(self.instance, PICTURE_ATTR, lambda name: 12)
        try:
            self.assertEqual(self.mod.execution_picture("eve"), 12)
        finally:
            delattr(self.instance, PICTURE_ATTR)

    def test_provider_failure_returns_none(self):
        def boom(name):
            raise OSError("db busy")

        setattr(self.instance, PICTURE_ATTR, boom)
        try:
            self.assertIsNone(self.mod.execution_picture("eve"))
        finally:
            delattr(self.instance, PICTURE_ATTR)

    def test_no_provider_returns_none(self):
        if hasattr(self.instance, PICTURE_ATTR):
            delattr(self.instance, PICTURE_ATTR)
        self.assertIsNone(self.mod.execution_picture("eve"))


if __name__ == "__main__":
    unittest.main()