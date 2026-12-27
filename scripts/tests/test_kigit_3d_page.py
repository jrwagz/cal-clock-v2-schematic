# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Unit tests for kigit_3d_page.py's HTML packing."""

import base64
import gzip
import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import kigit_3d_page  # noqa: E402

MODULES = {
    "/kigit-three/three.module.js": b"export const three = 1;\n",
    "/kigit-three/modules/GLTFLoader.js": b"export const loader = 2;\n",
    "/kigit-three/modules/OrbitControls.js": b"export const controls = 3;\n",
    "/kigit-three/modules/BufferGeometryUtils.js": b"export const utils = 4;\n",
}

FILES = {
    "new.glb": b"new-model-bytes\x00\x01",
    "old.glb": b"old-model-bytes\x00\x02",
    "diff.json": b'{"changes": []}',
}

PAGE = """<!doctype html>
<html><head>
<script type="importmap">{"imports": {
  "/kigit-three/three.module.js": "/kigit-three/three.module.js",
  "/kigit-three/modules/GLTFLoader.js": "/kigit-three/modules/GLTFLoader.js",
  "/kigit-three/modules/OrbitControls.js": "/kigit-three/modules/OrbitControls.js",
  "/kigit-three/modules/BufferGeometryUtils.js": "/kigit-three/modules/BufferGeometryUtils.js"
}}</script>
<style>body { margin: 0; }</style>
</head><body>
<script type="module">
fetch("/diffs/new.glb");
fetch("/diffs/old.glb");
fetch("/diffs/diff.json");
</script>
</body></html>
"""


class PackTests(unittest.TestCase):
    def test_files_are_embedded_and_decode_to_the_input(self):
        packed = kigit_3d_page.pack(PAGE, FILES, MODULES)
        match = re.search(r"const FILES = (\{.*?\});", packed)
        self.assertIsNotNone(match)
        embedded = json.loads(match.group(1))
        self.assertEqual(set(embedded), set(FILES))
        for name, raw in FILES.items():
            decoded = gzip.decompress(base64.b64decode(embedded[name]))
            self.assertEqual(decoded, raw)

    def test_modules_become_data_addresses_that_decode_to_the_input(self):
        packed = kigit_3d_page.pack(PAGE, FILES, MODULES)
        self.assertNotIn("/kigit-three/", packed)
        for raw in MODULES.values():
            expected = "data:text/javascript;base64," + base64.b64encode(raw).decode(
                "ascii"
            )
            self.assertIn('"%s"' % expected, packed)
            prefix = "data:text/javascript;base64,"
            payload = expected[len(prefix) :]
            self.assertEqual(base64.b64decode(payload), raw)

    def test_shim_is_before_style(self):
        packed = kigit_3d_page.pack(PAGE, FILES, MODULES)
        shim = packed.index("const FILES =")
        style = packed.index("<style")
        self.assertLess(shim, style)
        self.assertIn('DecompressionStream("gzip")', packed)
        self.assertEqual(packed.count("<style"), 1)

    def test_same_input_gives_same_output(self):
        self.assertEqual(
            kigit_3d_page.pack(PAGE, FILES, MODULES),
            kigit_3d_page.pack(PAGE, FILES, MODULES),
        )

    def test_embedded_gzip_timestamp_is_zero(self):
        packed = kigit_3d_page.pack(PAGE, FILES, MODULES)
        match = re.search(r"const FILES = (\{.*?\});", packed)
        self.assertIsNotNone(match)
        embedded = json.loads(match.group(1))
        gz = base64.b64decode(embedded["new.glb"])
        self.assertEqual(gz[4:8], b"\x00\x00\x00\x00")

    def test_module_address_not_in_page_raises(self):
        modules = dict(MODULES, **{"/kigit-three/missing.js": b"x"})
        with self.assertRaises(ValueError) as context:
            kigit_3d_page.pack(PAGE, FILES, modules)
        self.assertIn("/kigit-three/missing.js", str(context.exception))

    def test_page_without_one_style_raises(self):
        no_style = PAGE.replace("<style>body { margin: 0; }</style>", "")
        with self.assertRaises(ValueError) as context:
            kigit_3d_page.pack(no_style, FILES, MODULES)
        self.assertIn("<style>", str(context.exception))
        two_styles = PAGE.replace("<style>", "<style></style><style>")
        with self.assertRaises(ValueError):
            kigit_3d_page.pack(two_styles, FILES, MODULES)

    def test_file_not_in_page_raises(self):
        files = dict(FILES, **{"missing.glb": b"x"})
        with self.assertRaises(ValueError) as context:
            kigit_3d_page.pack(PAGE, files, MODULES)
        self.assertIn("/diffs/missing.glb", str(context.exception))

    def test_leftover_kigit_three_path_raises(self):
        page = PAGE.replace(
            "</body>", '<script src="/kigit-three/extra.js"></script></body>'
        )
        with self.assertRaises(ValueError) as context:
            kigit_3d_page.pack(page, FILES, MODULES)
        self.assertIn("/kigit-three/", str(context.exception))


if __name__ == "__main__":
    unittest.main()
