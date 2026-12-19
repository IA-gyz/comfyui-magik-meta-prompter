"""Contract tests for magik_nl_clothing.build_nl_clothing (README §20, v25).

Covers stage behaviour, garment matching (case, word boundaries, plural
forms), subject-verb agreement, template placeholders, and fallbacks.

Run from the workspace root, inside an isolated dev environment:

    .dev-comfyui/dev-venv/bin/python -m unittest discover -s comfyui-magik-meta-prompter/tests -v
"""

import unittest

import _stubs


class NLClothingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pkg, cls.instance = _stubs.setup()
        cls.mod = _stubs.submodule("magik_nl_clothing")

    @classmethod
    def tearDownClass(cls):
        _stubs.teardown()

    # -- stage basics ------------------------------------------------------

    def test_stage_one_returns_original_text(self):
        self.assertEqual(
            self.mod.build_nl_clothing("  She wears a red dress.  ", 1, {}),
            "She wears a red dress.")
        self.assertEqual(self.mod.build_nl_clothing("", 1, {}), "")

    def test_stage_two_default_template(self):
        result = self.mod.build_nl_clothing("She wears a red dress", 2, {})
        self.assertEqual(
            result,
            "She wears a red dress. Her dress is lifted, showing her breasts, "
            "and her panties are aside.")

    def test_stage_three_default_template(self):
        result = self.mod.build_nl_clothing("She wears a red dress", 3, {})
        self.assertIn("panties are removed", result)
        self.assertIn("dress is lifted", result)

    def test_stage_four_default_template(self):
        self.assertEqual(
            self.mod.build_nl_clothing("a skirt", 4, {}),
            "She is completely nude.")

    # -- garment matching ---------------------------------------------------

    def test_plural_garment_agreement(self):
        result = self.mod.build_nl_clothing("She wears blue pants", 2, {})
        self.assertIn("pants are lowered", result)

    def test_case_insensitive_match_and_lowercased_garment(self):
        result = self.mod.build_nl_clothing("She wears a DRESS", 2, {})
        self.assertIn("dress is lifted", result)

    def test_plural_form_suffix_matched(self):
        # The "dress" mapping also matches "dresses"; agreement follows the
        # matched garment ("dresses" ends in s -> are).
        result = self.mod.build_nl_clothing("Her dresses are fancy", 2, {})
        self.assertIn("dresses are lifted", result)

    def test_word_boundary_no_partial_match(self):
        result = self.mod.build_nl_clothing("She owns a dresser", 2, {})
        self.assertIn("clothing is adjusted", result)

    def test_no_match_uses_generic_clothing(self):
        result = self.mod.build_nl_clothing("She wears plain gear", 2, {})
        self.assertIn("clothing is adjusted", result)

    def test_custom_garment_actions_with_deterministic_chooser(self):
        settings = {"nl_garment_actions": "boots=pulled\ndress=lifted"}
        # Candidates follow mapping-line order; pick the first deterministically.
        result = self.mod.build_nl_clothing(
            "Her boots and dress", 2, settings, chooser=lambda c: c[0])
        self.assertIn("boots are pulled", result)

    def test_first_candidate_when_multiple_match(self):
        settings = {"nl_garment_actions": "dress=lifted\nshirt=lifted"}
        result = self.mod.build_nl_clothing(
            "Her dress and shirt", 2, settings, chooser=lambda c: c[0])
        self.assertIn("dress is lifted", result)

    # -- templates ------------------------------------------------------------

    def test_all_placeholders_substituted(self):
        settings = {"nl_clothing_stage_2":
                    "{clothing}|{garment}|{verb}|{action}|{agreement}|"
                    "{exposure}|{underwear}"}
        result = self.mod.build_nl_clothing("a skirt", 2, settings)
        self.assertEqual(
            result,
            "a skirt.|skirt|is lifted|lifted|is|showing her breasts|"
            "her panties are aside")

    def test_stage_three_underwear_placeholder(self):
        settings = {"nl_clothing_stage_3": "U: {underwear}"}
        self.assertEqual(
            self.mod.build_nl_clothing("a skirt", 3, settings),
            "U: her panties are removed")

    def test_unknown_placeholder_stays_literal(self):
        settings = {"nl_clothing_stage_2": "{garment} {witness}"}
        self.assertEqual(
            self.mod.build_nl_clothing("a skirt", 2, settings),
            "skirt {witness}")

    def test_stage_four_uses_its_own_template(self):
        settings = {"nl_clothing_stage_4": "Custom {garment} text"}
        # Stage 4 skips garment matching, so the generic fallback fills {garment}.
        self.assertEqual(
            self.mod.build_nl_clothing("a skirt", 4, settings),
            "Custom clothing text")

    def test_empty_template_omits_stage_text(self):
        settings = {"nl_clothing_stage_2": ""}
        self.assertEqual(self.mod.build_nl_clothing("a skirt", 2, settings), "")

    def test_empty_clothing_falls_back_to_generic(self):
        result = self.mod.build_nl_clothing("", 2, {})
        self.assertEqual(
            result,
            "Her clothing is adjusted, showing her breasts, "
            "and her panties are aside.")

    def test_malformed_mapping_lines_ignored(self):
        settings = {"nl_garment_actions": "noequals\n=missing\nskirt=\n  # comment"}
        # No usable mapping -> generic fallback.
        result = self.mod.build_nl_clothing("a skirt", 2, settings)
        self.assertIn("clothing is adjusted", result)


if __name__ == "__main__":
    unittest.main()