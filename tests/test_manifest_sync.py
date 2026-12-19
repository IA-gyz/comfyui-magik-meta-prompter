"""Settings-manifest synchronization and socket-name contract tests.

The README (§18, contract 4) requires settings_manifest.json and
js/magik_nl_settings_manifest.js to stay identical; changing one without the
other drifts defaults/validation between frontend and backend. These tests
pin that sync plus the documented 23 forced-input socket names.

Run from the workspace root, inside an isolated dev environment:

    .dev-comfyui/dev-venv/bin/python -m unittest discover -s comfyui-magik-meta-prompter/tests -v
"""

import json
import os
import unittest

import _stubs


def _parse_js_manifest():
    """Extract the SETTINGS_MANIFEST object literal from the frontend JS."""
    path = os.path.join(_stubs.PACK_DIR, "js", "magik_nl_settings_manifest.js")
    with open(path, encoding="utf-8") as handle:
        source = handle.read()
    marker = source.index("SETTINGS_MANIFEST")
    start = source.index("{", marker)
    manifest, end = json.JSONDecoder().raw_decode(source, start)
    trailing = source[end:].strip()
    if trailing not in ("", ";"):
        raise ValueError(f"unexpected trailing content after manifest: {trailing!r}")
    return manifest


class ManifestSyncTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(_stubs.PACK_DIR, "settings_manifest.json"),
                  encoding="utf-8") as handle:
            cls.backend = json.load(handle)
        cls.frontend = _parse_js_manifest()

    def test_both_variants_present(self):
        self.assertEqual(
            set(self.backend),
            {_stubs.STANDARD_VARIANT, _stubs.JSON_VARIANT})
        self.assertEqual(
            set(self.frontend),
            {_stubs.STANDARD_VARIANT, _stubs.JSON_VARIANT})

    def test_frontend_matches_backend_exactly(self):
        for variant in self.backend:
            self.assertEqual(
                self.frontend[variant], self.backend[variant],
                f"manifest drift in {variant}")

    def test_backend_manifest_loads_identically_in_python(self):
        """The decoder's in-memory MANIFEST must equal the file on disk."""
        pkg, _instance = _stubs.setup()
        try:
            self.assertEqual(_stubs.submodule("magik_nl_settings").MANIFEST,
                             self.backend)
        finally:
            _stubs.teardown()

    def test_forced_socket_names_and_order(self):
        for variant in (self.backend, self.frontend):
            for name in (_stubs.STANDARD_VARIANT, _stubs.JSON_VARIANT):
                definitions = variant[name]
                forced = [key for key, definition in definitions.items()
                          if definition.get("force_input")]
                self.assertEqual(forced, _stubs.EXPECTED_SOCKETS,
                                 f"{name} forced-input order")

    def test_socket_settings_have_string_defaults(self):
        for name, definitions in self.backend.items():
            for socket in _stubs.EXPECTED_SOCKETS:
                definition = definitions[socket]
                self.assertTrue(definition.get("force_input"), socket)
                default = definition.get("default", "")
                self.assertIsInstance(default, str, f"{name}:{socket}")


if __name__ == "__main__":
    unittest.main()