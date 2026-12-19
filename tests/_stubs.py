"""Hermetic ComfyUI stubs and pack loader for the comfyui-magik-meta-prompter tests.

Conventions follow comfyui-magik-delay/tests and
comfyui-magik-metadata-extract/tests: ComfyUI modules are stubbed through
sys.modules with shapes faithful to the verified interfaces, and the
hyphen-named pack directory is loaded as a synthetic package through
spec_from_file_location with submodule_search_locations. The suite needs no
ComfyUI checkout, database, torch, or network (aiohttp and typing_extensions
are the only real third-party imports, both satisfied by the dev venv).

Run from the workspace root, inside an isolated dev environment (never
against production ComfyUI — see DEV_ENVIRONMENT.md):

    .dev-comfyui/dev-venv/bin/python -m unittest discover -s comfyui-magik-meta-prompter/tests -v
"""

import importlib.util
import os
import sys
import tempfile
import types

PACK_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG_NAME = "magik_nl_meta_prompter_pkg"

# The 23 forced text/path sockets, in manifest order. This is the documented
# contract from README section 4; test_manifest_sync and test_nodes pin both
# the manifest and the declared schemas against this list.
EXPECTED_SOCKETS = [
    "Scene_path", "Composition_path", "Lighting_path", "Style_path",
    "Technical_details_path",
    "Posing_path", "Teasing_path", "Groping_path", "Group_Groping_path",
    "Cunni_path", "BJ_path", "Action_path", "Anaction_path", "Group_BJ_path",
    "Group_path",
    "wildcards_path", "Outfit_path",
    "QT+ Common", "QT+ Anime", "QT+ Realism",
    "QT- Common", "QT- Anime", "QT- Realism",
]

STANDARD_VARIANT = "magik_nl_meta_prompter"
JSON_VARIANT = "magik_nl_meta_prompter_json"


class _RouteRegistry:
    """Records (method, path) pairs; handlers pass through unchanged."""

    def __init__(self):
        self.registered = []

    def _register(self, method, path):
        self.registered.append((method, path))

        def decorator(fn):
            return fn

        return decorator

    def get(self, path):
        return self._register("GET", path)

    def post(self, path):
        return self._register("POST", path)


def _make_io_stub():
    """Stand-in for comfy_api.latest.io recording constructor args so tests
    can assert the declared schema (field.type / field.name / field.kwargs)."""
    io_stub = types.ModuleType("comfy_api.latest.io")

    class _Field:
        def __init__(self, type_name, name, **kwargs):
            self.type = type_name
            self.name = name
            self.kwargs = kwargs

    def _namespace(type_name):
        ns = types.SimpleNamespace()
        ns.Input = lambda name, **kw: _Field(type_name, name, **kw)
        ns.Output = lambda name, **kw: _Field(type_name, name, **kw)
        return ns

    class ComfyNode:
        pass

    class Schema:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    class NodeOutput:
        def __init__(self, *outputs, **kwargs):
            self.outputs = outputs
            self.kwargs = kwargs

    io_stub.ComfyNode = ComfyNode
    io_stub.Schema = Schema
    io_stub.NodeOutput = NodeOutput
    for type_name in ("Int", "String", "Model", "Clip", "Boolean", "Combo"):
        setattr(io_stub, type_name, _namespace(type_name))
    return io_stub


def install():
    """Install fresh stub modules and return the PromptServer instance the
    modules under test will see (a SimpleNamespace tests may extend with
    provider attributes such as magik_waifudb_random_character)."""
    io_stub = _make_io_stub()
    latest = types.ModuleType("comfy_api.latest")
    latest.io = io_stub
    latest.ComfyExtension = type("ComfyExtension", (), {})
    latest.ui = types.ModuleType("comfy_api.latest.ui")  # imported by the pack, unused

    comfy_api = types.ModuleType("comfy_api")
    comfy_api.latest = latest

    comfy = types.ModuleType("comfy")
    comfy_utils = types.ModuleType("comfy.utils")
    comfy_utils.load_torch_file = lambda *a, **k: ({}, {})
    comfy_sd = types.ModuleType("comfy.sd")
    comfy_sd.load_lora_for_models = lambda *a, **k: (None, None)
    comfy.utils = comfy_utils
    comfy.sd = comfy_sd

    class PromptServer:
        instance = None

    server = types.ModuleType("server")
    server.PromptServer = PromptServer
    instance = types.SimpleNamespace(routes=_RouteRegistry())
    PromptServer.instance = instance

    folder_paths = types.ModuleType("folder_paths")
    folder_paths.lora_registry = {}  # name -> path, resolved by the stubs
    folder_paths.output_directory = tempfile.mkdtemp(prefix="magik_nl_meta_prompter_out_")

    def get_filename_list(folder):
        if folder == "loras":
            return ["None"] + sorted(folder_paths.lora_registry)
        return []

    def get_full_path_or_raise(folder, name):
        if folder == "loras" and name in folder_paths.lora_registry:
            return folder_paths.lora_registry[name]
        raise FileNotFoundError(f"lora {name!r} not found (folder_paths stub)")

    def get_output_directory():
        return folder_paths.output_directory

    folder_paths.get_filename_list = get_filename_list
    folder_paths.get_full_path_or_raise = get_full_path_or_raise
    folder_paths.get_output_directory = get_output_directory

    sys.modules.update({
        "comfy_api": comfy_api,
        "comfy_api.latest": latest,
        "comfy_api.latest.io": io_stub,
        "comfy": comfy,
        "comfy.utils": comfy_utils,
        "comfy.sd": comfy_sd,
        "server": server,
        "folder_paths": folder_paths,
    })
    return instance


def unload():
    for name in list(sys.modules):
        if name == PKG_NAME or name.startswith(PKG_NAME + "."):
            del sys.modules[name]


def load_package():
    """Load the hyphen-named pack directory as a synthetic package."""
    unload()
    init_path = os.path.join(PACK_DIR, "__init__.py")
    spec = importlib.util.spec_from_file_location(
        PKG_NAME, init_path, submodule_search_locations=[PACK_DIR]
    )
    pkg = importlib.util.module_from_spec(spec)
    sys.modules[PKG_NAME] = pkg
    spec.loader.exec_module(pkg)
    return pkg


def submodule(name):
    """Return a pack submodule, e.g. submodule("magik_nl_settings")."""
    return sys.modules[f"{PKG_NAME}.{name}"]


def setup():
    """Install stubs and load the package fresh. Returns (pkg, instance)."""
    instance = install()
    pkg = load_package()
    return pkg, instance


def teardown():
    unload()
    for name in ("comfy_api", "comfy_api.latest", "comfy_api.latest.io",
                 "comfy", "comfy.utils", "comfy.sd", "server", "folder_paths"):
        sys.modules.pop(name, None)


def fake_request(payload):
    """Minimal aiohttp request stand-in with an async json() body."""

    class _Request:
        async def json(self):
            return payload

    return _Request()