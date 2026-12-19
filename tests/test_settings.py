"""Contract tests for magik_nl_settings.decode_settings (README section 5).

Run from the workspace root, inside an isolated dev environment:

    .dev-comfyui/dev-venv/bin/python -m unittest discover -s comfyui-magik-meta-prompter/tests -v
"""

import json
import sys
import unittest

import _stubs


class DecodeSettingsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pkg, cls.instance = _stubs.setup()
        cls.mod = _stubs.submodule("magik_nl_settings")

    @classmethod
    def tearDownClass(cls):
        _stubs.teardown()

    # -- manifest-driven behaviour --------------------------------------

    def test_defaults_sweep_both_variants(self):
        """decode('{}') fills every manifest key with its declared default."""
        for variant in (_stubs.STANDARD_VARIANT, _stubs.JSON_VARIANT):
            decoded = self.mod.decode_settings("{}", variant)
            definitions = self.mod.MANIFEST[variant]
            self.assertEqual(set(decoded), set(definitions), variant)
            for key, definition in definitions.items():
                self.assertEqual(decoded[key], definition.get("default", ""),
                                 f"{variant}:{key}")

    def test_variant_specific_settings(self):
        std = self.mod.decode_settings("{}", _stubs.STANDARD_VARIANT)
        js = self.mod.decode_settings("{}", _stubs.JSON_VARIANT)
        self.assertIn("prompt_order", std)          # standard-only section order
        self.assertNotIn("prompt_order", js)
        self.assertNotIn("MALE_NAME_5", std)        # 4 standard male slots...
        self.assertIn("MALE_NAME_12", js)           # ...12 JSON slots
        self.assertIn("MALE_DESCRIPTION_12", js)

    # -- malformed payloads ----------------------------------------------

    def test_invalid_json_rejected(self):
        for bad in ("not json", "", "[1, 2]", '"a string"', "123", "null"):
            with self.assertRaises(ValueError, msg=bad):
                self.mod.decode_settings(bad, _stubs.STANDARD_VARIANT)

    def test_non_string_input_rejected(self):
        with self.assertRaises(ValueError):
            self.mod.decode_settings(None, _stubs.STANDARD_VARIANT)

    def test_unknown_key_rejected(self):
        with self.assertRaises(ValueError) as ctx:
            self.mod.decode_settings('{"NOPE_1": 1}', _stubs.STANDARD_VARIANT)
        self.assertIn("NOPE_1", str(ctx.exception))

    # -- type validation ---------------------------------------------------

    def test_type_mismatches_rejected(self):
        cases = [
            '{"GIRL_FACE_1": 5}',          # int for STRING
            '{"GIRL_FACE_1": true}',       # bool for STRING
            '{"Posing_enabled": "yes"}',   # string for BOOL
            '{"Posing_enabled": 1}',       # int for BOOL
            '{"Posing": "10"}',            # string for INT
            '{"Posing": true}',            # bool must not pass as number
            '{"Posing": 10.5}',            # float for INT-default field
            '{"t_strength_1": "1.0"}',     # string for FLOAT
            '{"qt_style": 3}',             # int for STRING
        ]
        for payload in cases:
            with self.assertRaises(ValueError, msg=payload):
                self.mod.decode_settings(payload, _stubs.STANDARD_VARIANT)

    def test_non_finite_numbers_rejected(self):
        # Python's json accepts NaN/Infinity literals; the decoder must not.
        for payload in ('{"Posing": NaN}', '{"Posing": Infinity}',
                        '{"t_strength_1": -Infinity}'):
            with self.assertRaises(ValueError, msg=payload):
                self.mod.decode_settings(payload, _stubs.STANDARD_VARIANT)

    def test_int_accepted_for_float_default(self):
        decoded = self.mod.decode_settings('{"t_strength_1": 2}',
                                           _stubs.STANDARD_VARIANT)
        self.assertEqual(decoded["t_strength_1"], 2)

    # -- numeric bounds ----------------------------------------------------

    def test_integer_bounds(self):
        for good in ("2", "8"):  # active_combos manifest range 2..8
            self.mod.decode_settings('{"active_combos": %s}' % good,
                                     _stubs.STANDARD_VARIANT)
        for bad in ("1", "9"):
            with self.assertRaises(ValueError, msg=bad):
                self.mod.decode_settings('{"active_combos": %s}' % bad,
                                         _stubs.STANDARD_VARIANT)
        for good in ("1", "50"):  # bg_how_many_1 manifest range 1..50
            self.mod.decode_settings('{"bg_how_many_1": %s}' % good,
                                     _stubs.STANDARD_VARIANT)
        for bad in ("0", "51"):
            with self.assertRaises(ValueError, msg=bad):
                self.mod.decode_settings('{"bg_how_many_1": %s}' % bad,
                                         _stubs.STANDARD_VARIANT)

    def test_float_bounds(self):
        for good in ("20.0", "-20.0", "0"):  # t_strength_1 range -20..20
            self.mod.decode_settings('{"t_strength_1": %s}' % good,
                                     _stubs.STANDARD_VARIANT)
        for bad in ("20.1", "-20.1"):
            with self.assertRaises(ValueError, msg=bad):
                self.mod.decode_settings('{"t_strength_1": %s}' % bad,
                                         _stubs.STANDARD_VARIANT)

    # -- choice validation ---------------------------------------------------

    def test_choices_enforced_where_declared(self):
        self.mod.decode_settings('{"bg_location_type_1": "indoors"}',
                                 _stubs.STANDARD_VARIANT)
        self.mod.decode_settings('{"bg_location_type_1": "outdoors"}',
                                 _stubs.STANDARD_VARIANT)
        with self.assertRaises(ValueError):
            self.mod.decode_settings('{"bg_location_type_1": "space"}',
                                     _stubs.STANDARD_VARIANT)

    def test_undeclared_choice_settings_not_enforced(self):
        """qt_style has no manifest options, so the decoder does not enforce
        its documented anime/realism/none values (README §5/§20)."""
        for value in ("anime", "realism", "none", "photography"):
            decoded = self.mod.decode_settings('{"qt_style": "%s"}' % value,
                                               _stubs.STANDARD_VARIANT)
            self.assertEqual(decoded["qt_style"], value)

    def test_lora_keys_exempt_from_choice_check(self):
        """lora_* filenames resolve at execution, so options are not enforced."""
        self.mod.decode_settings('{"lora_1_1": "my_lora.safetensors"}',
                                 _stubs.STANDARD_VARIANT)
        self.mod.decode_settings('{"lora_trigger_point_1_1": "nonsense"}',
                                 _stubs.STANDARD_VARIANT)

    # -- connected-input precedence ------------------------------------------

    def test_connected_values_win_including_empty(self):
        decoded = self.mod.decode_settings(
            '{"GIRL_FACE_1": "stored", "qt_style": "anime"}',
            _stubs.STANDARD_VARIANT,
            connected={"GIRL_FACE_1": "", "qt_style": "realism"})
        self.assertEqual(decoded["GIRL_FACE_1"], "")   # empty override survives
        self.assertEqual(decoded["qt_style"], "realism")

    def test_nested_filter_strings_pass_through(self):
        payload = json.dumps({
            "random_character_filters_1": json.dumps({"pool": "all"}),
            "random_character_data_1": "{}",
        })
        decoded = self.mod.decode_settings(payload, _stubs.STANDARD_VARIANT)
        self.assertEqual(json.loads(decoded["random_character_filters_1"]),
                         {"pool": "all"})


if __name__ == "__main__":
    unittest.main()