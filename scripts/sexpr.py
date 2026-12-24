# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Read KiCad's S-expression files."""

import re


def sexpr(text):
    stack = [[]]
    for m in re.finditer(r'"((?:[^"\\]|\\.)*)"|([()])|([^\s()"]+)', text):
        if m[2] == "(":
            stack.append([])
        elif m[2] == ")":
            done = stack.pop()
            stack[-1].append(done)
        else:
            stack[-1].append(m[3] if m[1] is None else m[1])
    return stack[0][0]


def kids(node, name):
    return [n for n in node if isinstance(n, list) and n and n[0] == name]


def props(node):
    return {p[1]: p[2] for p in kids(node, "property")}
