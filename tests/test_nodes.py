"""Node contract tests: schemas, routes, entrypoint, fingerprints, LoRA helpers.

Pins the API contract from README sections 3-4, 14-15 and 18: registered
node IDs and categories, the 27-input declaration (4 primary + 23 forced
sockets), output order including Prompt_bis, import-time route registration,
the V3 extension entrypoint, always-dirty fingerprints, and the LoRA
stack/trigger filtering rules.

Run from the workspace root, inside an isolated dev environment:

    .dev-comfyui/dev-venv/bin/python -m unittest discover -s comfyui-magik-meta-prompter/tests -v
"""

import asyncio
import json
import os
import sys
import unittest

import _stubs

EXPECTED_ROUTES = {
    ("GET", "/magik_nl_meta_prompter/lora_options"),
    ("POST", "/magik_nl_meta_prompter/path_exists"),
    ("POST", "/magik_nl_meta_prompter/bg_save_preset"),
    ("GET", "/magik_nl_meta_prompter/bg_list_presets"),
    ("POST", "/magik_nl_meta_prompter/bg_load_preset"),
    ("POST", "/magik_nl_meta_prompter_json/bg_save_preset"),
    ("GET", "/magik_nl_meta_prompter_json/bg_list_presets"),
    ("POST", "/magik_nl_meta_prompter_json/bg_load_preset"),
}

STANDARD_OUTPUTS = [
    ("Prompt", "String"), ("Current Path", "String"), ("CHAR_NAME", "String"),
    ("FACE", "String"), ("DEBUG", "String"), ("Wrapped Index", "Int"),
    ("model", "Model"), ("clip", "Clip"), ("Phase", "Int"),
    ("Prompt_bis", "String"),
]

JSON_OUTPUTS = [
    ("Prompt", "String"), ("QT+", "String"), ("QT-", "String"),
    ("Current Path", "String"), ("CHAR_NAME", "String"), ("FACE", "String"),
    ("DEBUG", "String"), ("Wrapped Index", "Int"), ("model", "Model"),
    ("clip", "Clip"), ("Phase", "Int"), ("Prompt_bis", "String"),
]


class RegistrationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pkg, cls.instance = _stubs.setup()

    @classmethod
    def tearDownClass(cls):
        _stubs.teardown()

    def test_web_directory(self):
        self.assertEqual(self.pkg.WEB_DIRECTORY, "js")

    def test_entrypoint_returns_extension_with_both_nodes(self):
        extension = asyncio.run(self.pkg.comfy_entrypoint())
        nodes = asyncio.run(extension.get_node_list())
        self.assertEqual(nodes, [self.pkg.MagikNLMetaPrompter,
                                 self.pkg.MagikNLMetaPrompterJSON])

    def test_routes_registered_at_import_without_duplicates(self):
        registered = self.instance.routes.registered
        self.assertEqual(set(registered), EXPECTED_ROUTES)
        self.assertEqual(len(registered), len(EXPECTED_ROUTES))

    def test_route_handlers_are_callable(self):
        """path_exists and lora_options respond per README section 15."""
        settings_mod = _stubs.submodule("magik_nl_settings")
        fp = sys.modules["folder_paths"]

        # lora_options: array beginning with "None"
        fp.lora_registry["b.safetensors"] = "/tmp/b.safetensors"
        fp.lora_registry["a.safetensors"] = "/tmp/a.safetensors"
        response = asyncio.run(settings_mod.lora_options(None))
        self.assertEqual(response.status, 200)
        self.assertEqual(json.loads(response.body),
                         ["None", "a.safetensors", "b.safetensors"])

        # path_exists: non-text path is a 400
        response = asyncio.run(settings_mod.path_exists(_stubs.fake_request({"path": 5})))
        self.assertEqual(response.status, 400)

        # path_exists: empty path never exists
        response = asyncio.run(settings_mod.path_exists(_stubs.fake_request({"path": ""})))
        self.assertEqual(json.loads(response.body), {"exists": False})

        # path_exists: absolute and relative resolution
        existing = os.path.join(fp.output_directory, "probe.txt")
        with open(existing, "w", encoding="utf-8") as handle:
            handle.write("x")
        for probe in (existing, "probe.txt"):
            response = asyncio.run(settings_mod.path_exists(
                _stubs.fake_request({"path": probe})))
            self.assertEqual(json.loads(response.body), {"exists": True}, probe)
        response = asyncio.run(settings_mod.path_exists(
            _stubs.fake_request({"path": os.path.join(fp.output_directory, "ghost.txt")})))
        self.assertEqual(json.loads(response.body), {"exists": False})


class SchemaTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pkg, cls.instance = _stubs.setup()

    @classmethod
    def tearDownClass(cls):
        _stubs.teardown()

    def test_standard_schema(self):
        schema = self.pkg.MagikNLMetaPrompter.define_schema().kwargs
        self.assertEqual(schema["node_id"], "Magik.NLMetaPrompter")
        self.assertEqual(schema["display_name"], "Magik NL Meta Prompter")
        self.assertEqual(schema["category"], "Magik/Tool/Prompt")

        inputs = schema["inputs"]
        self.assertEqual(len(inputs), 27)
        self.assertEqual((inputs[0].name, inputs[0].type, inputs[0].kwargs),
                         ("index", "Int", {"force_input": True, "default": 0}))
        self.assertEqual((inputs[1].name, inputs[1].type, inputs[1].kwargs),
                         ("settings", "String", {"default": "{}"}))
        self.assertEqual((inputs[2].name, inputs[2].type, inputs[2].kwargs),
                         ("model", "Model", {"optional": True}))
        self.assertEqual((inputs[3].name, inputs[3].type, inputs[3].kwargs),
                         ("clip", "Clip", {"optional": True}))
        sockets = inputs[4:]
        self.assertEqual([field.name for field in sockets], _stubs.EXPECTED_SOCKETS)
        for field in sockets:
            self.assertEqual(field.type, "String", field.name)
            self.assertTrue(field.kwargs.get("force_input"), field.name)

        self.assertEqual([(out.name, out.type) for out in schema["outputs"]],
                         STANDARD_OUTPUTS)

    def test_json_schema(self):
        schema = self.pkg.MagikNLMetaPrompterJSON.define_schema().kwargs
        self.assertEqual(schema["node_id"], "Magik.NLMetaPrompterJSON")
        self.assertEqual(schema["display_name"], "Magik NL Meta Prompter JSON")
        self.assertEqual(schema["category"], "Magik/Tool/Prompt")

        inputs = schema["inputs"]
        self.assertEqual(len(inputs), 27)
        self.assertEqual([field.name for field in inputs[4:]], _stubs.EXPECTED_SOCKETS)

        self.assertEqual([(out.name, out.type) for out in schema["outputs"]],
                         JSON_OUTPUTS)

    def test_socket_defaults_match_manifest(self):
        manifest = _stubs.submodule("magik_nl_settings").MANIFEST
        pairs = ((_stubs.STANDARD_VARIANT, self.pkg.MagikNLMetaPrompter),
                 (_stubs.JSON_VARIANT, self.pkg.MagikNLMetaPrompterJSON))
        for variant, node_cls in pairs:
            schema_inputs = node_cls.define_schema().kwargs["inputs"]
            for field in schema_inputs[4:]:
                self.assertEqual(
                    field.kwargs.get("default"),
                    manifest[variant][field.name].get("default", ""),
                    f"{variant}:{field.name}")

    def test_fingerprint_always_dirty(self):
        for node_cls in (self.pkg.MagikNLMetaPrompter,
                         self.pkg.MagikNLMetaPrompterJSON):
            first = node_cls.fingerprint_inputs(1)
            second = node_cls.fingerprint_inputs(1)
            self.assertNotEqual(first, second)
            self.assertRegex(str(first), r"^[0-9a-f]{16}$")


class LoraHelperTest(unittest.TestCase):
    """_active_lora_stack / _active_lora_triggers rules (README section 11)."""

    @classmethod
    def setUpClass(cls):
        cls.pkg, cls.instance = _stubs.setup()

    @classmethod
    def tearDownClass(cls):
        _stubs.teardown()

    def _stack_kwargs(self):
        all_on = "1,1,1,1,1,1,1,1,1,1,1"
        return {
            # row 1: enabled, phase-active, named, mixed strengths -> in
            "lora_enable_1_1": True, "lora_1_1": "a.safetensors",
            "lora_strength_model_1_1": 1.0, "lora_strength_clip_1_1": 0.8,
            "lora_phases_1_1": all_on,
            # row 2: disabled -> out
            "lora_enable_1_2": False, "lora_1_2": "b.safetensors",
            "lora_phases_1_2": all_on,
            # row 3: phase-inactive -> out
            "lora_enable_1_3": True, "lora_1_3": "c.safetensors",
            "lora_phases_1_3": "0,0,0,0,0,0,0,0,0,0,0",
            # row 4: filename "None" -> out
            "lora_enable_1_4": True, "lora_1_4": "None",
            "lora_phases_1_4": all_on,
            # row 5: both strengths zero -> out
            "lora_enable_1_5": True, "lora_1_5": "e.safetensors",
            "lora_strength_model_1_5": 0.0, "lora_strength_clip_1_5": 0.0,
            "lora_phases_1_5": all_on,
            # row 6: one strength zero -> in
            "lora_enable_1_6": True, "lora_1_6": "f.safetensors",
            "lora_strength_model_1_6": 0.0, "lora_strength_clip_1_6": 0.5,
            "lora_phases_1_6": all_on,
            # row 7: too-short mask -> IndexError fallback treats as active
            "lora_enable_1_7": True, "lora_1_7": "g.safetensors",
            "lora_phases_1_7": "1",
            # row 8: active only in phase 2, default strengths (1.0/1.0)
            "lora_enable_1_8": True, "lora_1_8": "h.safetensors",
            "lora_phases_1_8": "0,1,0,0,0,0,0,0,0,0,0",
        }

    def test_stack_filtering_both_classes(self):
        for node_cls in (self.pkg.MagikNLMetaPrompter,
                         self.pkg.MagikNLMetaPrompterJSON):
            kwargs = self._stack_kwargs()
            phase1 = [name for name, _, _ in node_cls._active_lora_stack(1, kwargs, 1)]
            self.assertEqual(phase1, ["a.safetensors", "f.safetensors",
                                      "g.safetensors"])
            phase2 = [name for name, _, _ in node_cls._active_lora_stack(1, kwargs, 2)]
            self.assertEqual(phase2, ["a.safetensors", "f.safetensors",
                                      "g.safetensors", "h.safetensors"])
            # Strengths pass through unchanged; row 8 uses the 1.0/1.0 defaults.
            stack = node_cls._active_lora_stack(1, kwargs, 1)
            self.assertIn(("a.safetensors", 1.0, 0.8), stack)
            self.assertIn(("f.safetensors", 0.0, 0.5), stack)
            self.assertIn(("h.safetensors", 1.0, 1.0),
                          node_cls._active_lora_stack(1, kwargs, 2))
            # Empty kwargs -> empty stack.
            self.assertEqual(node_cls._active_lora_stack(1, {}, 1), [])

    def test_trigger_bucketing_and_fallback(self):
        for node_cls in (self.pkg.MagikNLMetaPrompter,
                         self.pkg.MagikNLMetaPrompterJSON):
            all_on = "1,1,1,1,1,1,1,1,1,1,1"
            kwargs = {
                # Trigger fires even with no LoRA file selected.
                "lora_enable_1_1": True, "lora_1_1": "None",
                "lora_trigger_word_1_1": "style_a",
                "lora_trigger_point_1_1": "overall",
                "lora_phases_1_1": all_on,
                # Unknown point -> background + warning.
                "lora_enable_1_2": True, "lora_trigger_word_1_2": "weird",
                "lora_trigger_point_1_2": "cosplay",
                "lora_phases_1_2": all_on,
                # Disabled -> skipped.
                "lora_enable_1_3": False, "lora_trigger_word_1_3": "no",
                "lora_phases_1_3": all_on,
                # Phase-inactive -> skipped.
                "lora_enable_1_4": True, "lora_trigger_word_1_4": "later",
                "lora_phases_1_4": "0,0,0,0,0,0,0,0,0,0,0",
                # Blank word -> skipped.
                "lora_enable_1_5": True, "lora_trigger_word_1_5": "   ",
                "lora_phases_1_5": all_on,
            }
            warnings = []
            triggers = node_cls._active_lora_triggers(1, kwargs, 1, warnings)
            self.assertEqual(triggers["overall"], ["style_a"])
            self.assertEqual(triggers["background"], ["weird"])
            self.assertEqual(triggers["character"], [])
            self.assertEqual(triggers["outfit"], [])
            self.assertEqual(triggers["pose"], [])
            self.assertEqual(triggers["action"], [])
            self.assertEqual(len(warnings), 1)
            self.assertIn("cosplay", warnings[0])


if __name__ == "__main__":
    unittest.main()