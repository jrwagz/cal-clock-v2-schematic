# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Pack kigit's 3D diff GUI page and its models into one self-contained HTML file.

Usage:
  python scripts/kigit_3d_page.py GUI_FOLDER OLD_GLB NEW_GLB DIFF_JSON TITLE OUT_HTML

Needs kigit_gui and nicegui, which are installed in the kigit GUI folder (with
`uv run --frozen --no-dev --project GUI_FOLDER`). Nothing outside the standard
library is imported until main runs.
"""

import base64
import gzip
import json
import sys
from pathlib import Path

MODULE_FILES = {
    "/kigit-three/three.module.js": "three.module.js",
    "/kigit-three/modules/GLTFLoader.js": "modules/GLTFLoader.js",
    "/kigit-three/modules/OrbitControls.js": "modules/OrbitControls.js",
    "/kigit-three/modules/BufferGeometryUtils.js": "modules/BufferGeometryUtils.js",
}

SHIM = """const FILES = %s;
const realFetch = window.fetch;
window.fetch = async (r, o) => {
  const data = FILES[(r.url || String(r)).split("/").pop()];
  if (!data) return realFetch(r, o);
  const gz = Uint8Array.from(atob(data), (c) => c.charCodeAt(0));
  return new Response(new Blob([gz]).stream().pipeThrough(new DecompressionStream("gzip")));
};
"""


def _data_url(data):
    return "data:text/javascript;base64," + base64.b64encode(data).decode("ascii")


def pack(page, files, modules):
    """Return one self-contained HTML page with modules and files inlined."""
    style_count = page.count("<style")
    if style_count != 1:
        raise ValueError(
            "page must have exactly one <style> tag, found %d" % style_count
        )

    packed = page
    for address in sorted(modules):
        quoted_double = '"%s"' % address
        quoted_single = "'%s'" % address
        if quoted_double in packed:
            quote = '"'
        elif quoted_single in packed:
            quote = "'"
        else:
            raise ValueError("module address %r is not in the page" % address)
        replacement = "%s%s%s" % (quote, _data_url(modules[address]), quote)
        packed = packed.replace(quoted_double, replacement)
        packed = packed.replace(quoted_single, replacement)

    if "/kigit-three/" in packed:
        raise ValueError(
            "page still contains /kigit-three/ after replacing module addresses"
        )

    for name in sorted(files):
        marker = '"/diffs/%s"' % name
        if marker not in packed:
            raise ValueError(
                "file %r is not in the page as %s" % (name, marker)
            )

    encoded = {
        name: base64.b64encode(gzip.compress(files[name], mtime=0)).decode("ascii")
        for name in sorted(files)
    }
    files_json = json.dumps(encoded, sort_keys=True).replace("</", "<\\/")
    script = "<script>\n" + (SHIM % files_json) + "</script>\n"
    index = packed.index("<style")
    packed = packed[:index] + script + packed[index:]
    return packed


def main(argv=None):
    """Build OUT_HTML from kigit's GUI page and the exported 3D diff files."""
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 6:
        raise SystemExit(
            "usage: kigit_3d_page.py GUI_FOLDER OLD_GLB NEW_GLB DIFF_JSON TITLE OUT_HTML"
        )
    gui_folder, old_glb, new_glb, diff_json, title, out_html = argv

    sys.path.insert(0, str(Path(gui_folder).resolve()))
    from kigit_gui import board3d_diff
    import nicegui

    files = {
        "old.glb": Path(old_glb).read_bytes(),
        "new.glb": Path(new_glb).read_bytes(),
        "diff.json": Path(diff_json).read_bytes(),
    }
    job = board3d_diff.Job(
        title=title,
        new_glb="new.glb",
        old_glb="old.glb",
        diff_json="diff.json",
    )
    page = board3d_diff.page(job)

    three = Path(nicegui.__file__).resolve().parent / "elements" / "lib" / "three"
    modules = {
        address: (three / relative).read_bytes()
        for address, relative in MODULE_FILES.items()
    }

    html = pack(page, files, modules)
    data = html.encode("utf-8")
    Path(out_html).write_bytes(data)
    print("wrote %s: %d bytes" % (out_html, len(data)))


if __name__ == "__main__":
    main()
