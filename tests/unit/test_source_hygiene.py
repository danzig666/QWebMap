"""The plugin portal (plugins.qgis.org) runs Bandit on uploads and refuses
"Trojan Source" files (B613): bidirectional control characters must be
written as \\u escapes in the plugin's Python, never as literal characters."""

import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BIDI = re.compile("[‎‏‪-‮⁦-⁩]")


def test_no_literal_bidi_characters_in_the_plugin_source():
    found = []
    for folder in ("src", "resources"):
        for base, _dirs, files in os.walk(os.path.join(ROOT, folder)):
            for name in files:
                if not name.endswith(".py"):
                    continue
                path = os.path.join(base, name)
                with open(path, encoding="utf-8", errors="replace") as handle:
                    for number, line in enumerate(handle, 1):
                        if BIDI.search(line):
                            found.append(f"{os.path.relpath(path, ROOT)}:{number}")
    assert not found, found


def test_the_vendored_s3_sdk_keeps_its_bandit_patches():
    """tools/publishing/vendor_s3.py patches hash calls of the vendored SDK
    that are not for security (Bandit B324, high: the portal refuses those)."""
    import importlib.util  # pylint: disable=import-outside-toplevel
    spec = importlib.util.spec_from_file_location(
        "vendor_s3", os.path.join(ROOT, "tools", "publishing", "vendor_s3.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.PATCHES
    for relative, old, new in module.PATCHES:
        with open(os.path.join(module.TARGET, *relative.split("/")), encoding="utf-8") as handle:
            text = handle.read()
        assert new in text and old not in text, relative
