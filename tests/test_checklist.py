"""Contract tests for magik_nl_checklist.build_checklist (README §20, v12).

The checklist inspects effective inputs without consuming random draws.
These tests use temporary files/directories for source checks and the
folder_paths stub's lora registry for LoRA resolution.

Run from the workspace root, inside an isolated dev environment:

    .dev-comfyui/dev-venv/bin/python -m unittest discover -s comfyui-magik-meta-prompter/tests -v
"""

import os
import shutil
import sys
import tempfile
import unittest

import _stubs

LABELS = ["Mode & output path", "Character source", "Outfit",
          "Scene & background", "Connected inputs", "LoRAs", "Prompt sources"]


class ChecklistTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pkg, cls.instance = _stubs.setup()
        cls.mod = _stubs.submodule("magik_nl_checklist")
        cls.fp = sys.modules["folder_paths"]

    @classmethod
    def tearDownClass(cls):
        _stubs.teardown()

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="magik_nl_checklist_")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.fp.lora_registry.clear()
        self.fp.output_directory = self.tmp

    def values(self, **over):
        base = {"is_test": False,
                "use_Scene": False, "use_Composition": False,
                "use_Lighting": False, "use_Style": False,
                "use_Technical_details": False}
        base.update(over)
        return base

    def build(self, values=None, connected=None, slot=1, phase=1, clothing=1,
              path="", model=None, clip=None, stack=(), json_node=False,
              warnings=()):
        rows = self.mod.build_checklist(
            values if values is not None else self.values(),
            connected if connected is not None else {},
            slot, phase, clothing, path, model, clip, list(stack),
            json_node=json_node, warnings=list(warnings))
        return {row["label"]: row for row in rows}

    def write_file(self, name, content="line\n"):
        path = os.path.join(self.tmp, name)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return path

    # -- structure ----------------------------------------------------------

    def test_seven_rows_in_order(self):
        rows = self.mod.build_checklist(
            self.values(), {}, 1, 1, 1, "", None, None, [])
        self.assertEqual([row["label"] for row in rows], LABELS)

    # -- mode / character / outfit rows --------------------------------------

    def test_mode_row(self):
        rows = self.build(values=self.values(is_test=True), path="")
        self.assertEqual(rows["Mode & output path"]["status"], "error")
        self.assertIn("Test", rows["Mode & output path"]["detail"])

        rows = self.build(values=self.values(), path="out.png")
        self.assertEqual(rows["Mode & output path"]["status"], "ready")
        self.assertIn("Gen", rows["Mode & output path"]["detail"])

    def test_character_source_row(self):
        for over, expected in (({}, "Manual"),
                               ({"randomize_character_1": True}, "Random"),
                               ({"randomize_character_1": True,
                                 "random_character_locked_1": True}, "Locked")):
            rows = self.build(values=self.values(**over))
            self.assertEqual(rows["Character source"]["detail"], expected, str(over))

    def test_outfit_row_clothing_stages(self):
        stages = ["Dressed", "Clothes lifted / panties aside",
                  "Clothes lifted / no panties", "Nude"]
        for index, label in enumerate(stages, start=1):
            rows = self.build(clothing=index)
            self.assertIn(label, rows["Outfit"]["detail"], label)
        rows = self.build(values=self.values(random_outfit_1=True))
        self.assertIn("Random", rows["Outfit"]["detail"])

    def test_scene_row(self):
        rows = self.build(values=self.values(use_Scene=True, Scene_path="/x/s.txt"))
        self.assertIn("Scene input", rows["Scene & background"]["detail"])
        rows = self.build(values=self.values(use_Scene=False))
        self.assertEqual(rows["Scene & background"]["detail"], "Combo 1 background")

    # -- connected inputs row --------------------------------------------------

    def test_connected_inputs_disabled_without_connections(self):
        rows = self.build()
        self.assertEqual(rows["Connected inputs"]["status"], "disabled")
        self.assertIn("No connected text overrides", rows["Connected inputs"]["detail"])

    def test_connected_inputs_empty_active_source_warns(self):
        rows = self.build(values=self.values(use_Scene=True, Scene_path="/x/s.txt"),
                          connected={"Scene_path": ""})
        self.assertEqual(rows["Connected inputs"]["status"], "warning")
        self.assertIn("Empty active sources: Scene_path",
                      rows["Connected inputs"]["detail"])
        self.assertIn("override stored settings", rows["Connected inputs"]["detail"])

    def test_connected_inputs_ready_when_filled(self):
        rows = self.build(
            values=self.values(use_Scene=True, Scene_path="/x/s.txt",
                               Posing_path="/x/p.txt"),
            connected={"Scene_path": "/x/s.txt", "Posing_path": "/x/p.txt"})
        self.assertEqual(rows["Connected inputs"]["status"], "ready")

    def test_phase_11_requires_bj_path(self):
        rows = self.build(phase=11, connected={"BJ_path": ""})
        self.assertEqual(rows["Connected inputs"]["status"], "warning")
        self.assertIn("BJ_path", rows["Connected inputs"]["detail"])

    # -- LoRA row ----------------------------------------------------------------

    def test_lora_row_empty_stack_disabled(self):
        rows = self.build()
        self.assertEqual(rows["LoRAs"]["status"], "disabled")

    def test_lora_row_ready_with_registered_file(self):
        lora_path = self.write_file("my_lora.safetensors", "x")
        self.fp.lora_registry["my_lora.safetensors"] = lora_path
        rows = self.build(stack=[("my_lora.safetensors", 1.0, 0.8)],
                          model="M", clip="C")
        self.assertEqual(rows["LoRAs"]["status"], "ready")
        self.assertIn("1 active in phase 1", rows["LoRAs"]["detail"])

    def test_lora_row_error_on_missing_file(self):
        rows = self.build(stack=[("absent.safetensors", 1.0, 0.8)],
                          model="M", clip="C")
        self.assertEqual(rows["LoRAs"]["status"], "error")
        self.assertIn("Missing absent.safetensors", rows["LoRAs"]["detail"])

    def test_lora_row_warning_without_model_or_clip(self):
        lora_path = self.write_file("my_lora.safetensors", "x")
        self.fp.lora_registry["my_lora.safetensors"] = lora_path
        rows = self.build(stack=[("my_lora.safetensors", 1.0, 0.8)])
        self.assertEqual(rows["LoRAs"]["status"], "warning")

    # -- prompt sources row ------------------------------------------------------

    def test_prompt_sources_ready_with_real_files(self):
        scene = self.write_file("scenes.txt")
        posing = self.write_file("posing.txt")
        rows = self.build(values=self.values(use_Scene=True, Scene_path=scene,
                                             Posing_path=posing))
        self.assertEqual(rows["Prompt sources"]["status"], "ready")
        self.assertIn("Scene_path: ready", rows["Prompt sources"]["detail"])
        self.assertIn("Posing_path: ready", rows["Prompt sources"]["detail"])

    def test_prompt_sources_warning_on_empty_file(self):
        empty = os.path.join(self.tmp, "empty.txt")
        open(empty, "w").close()
        rows = self.build(values=self.values(use_Scene=True, Scene_path=empty,
                                             Posing_path=self.write_file("p.txt")))
        self.assertEqual(rows["Prompt sources"]["status"], "warning")
        self.assertIn("Scene_path: empty or unavailable",
                      rows["Prompt sources"]["detail"])

    def test_prompt_sources_json_template_directory_states(self):
        good = os.path.join(self.tmp, "templates")
        os.makedirs(good)
        with open(os.path.join(good, "a.json"), "w", encoding="utf-8") as handle:
            handle.write("{}")
        rows = self.build(values=self.values(Posing_path=good), json_node=True)
        self.assertEqual(rows["Prompt sources"]["status"], "ready")
        self.assertIn("Posing_path: templates ready", rows["Prompt sources"]["detail"])

        empty_dir = os.path.join(self.tmp, "notemplates")
        os.makedirs(empty_dir)
        rows = self.build(values=self.values(Posing_path=empty_dir), json_node=True)
        self.assertEqual(rows["Prompt sources"]["status"], "warning")
        self.assertIn("no JSON templates", rows["Prompt sources"]["detail"])

        rows = self.build(values=self.values(Posing_path=os.path.join(self.tmp, "ghost")),
                          json_node=True)
        self.assertIn("unavailable directory", rows["Prompt sources"]["detail"])

    def test_prompt_sources_standard_adds_enabled_optional_files(self):
        posing = self.write_file("posing.txt")
        rows = self.build(values=self.values(use_Scene=False, Posing_path=posing,
                                             use_Lighting=True,
                                             Lighting_path=self.write_file("l.txt"),
                                             use_Composition=True))
        detail = rows["Prompt sources"]["detail"]
        self.assertIn("Lighting_path: ready", detail)
        self.assertIn("Composition_path: empty or unavailable", detail)
        self.assertEqual(rows["Prompt sources"]["status"], "warning")

    def test_warnings_surface_in_prompt_sources(self):
        posing = self.write_file("posing.txt")
        rows = self.build(values=self.values(Posing_path=posing),
                          warnings=["boom"])
        self.assertEqual(rows["Prompt sources"]["status"], "warning")
        self.assertIn("boom", rows["Prompt sources"]["detail"])


if __name__ == "__main__":
    unittest.main()