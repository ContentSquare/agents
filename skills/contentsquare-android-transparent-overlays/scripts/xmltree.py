#!/usr/bin/env python3
"""Print the View hierarchy of Android layout XML files with the attributes relevant for overlay detection.

Usage: python3 -I xmltree.py <layout.xml> [<layout.xml> ...] [--depth N]

One line per element: <line number> <indent><tag> <attributes>. Shown attributes (only when set):
id, w/h (layout_width/height), weight, margins (mt/mb/ms/me), gravity, constraints (c=...), visibility,
alpha, background, elevation (android:/app:), translationX/Y/Z, clickable, tag, include/ViewStub layout.
`<view class="...$Name">` is shown as `view:Name`. `<include>` and `<ViewStub>` are only listed; run the
script on the referenced layout as well. Only reads the files.
"""
import re
import sys
import xml.etree.ElementTree as ET
from xml.parsers import expat

A = "{http://schemas.android.com/apk/res/android}"
P = "{http://schemas.android.com/apk/res-auto}"

KEYS = [
    ("id", A + "id"), ("w", A + "layout_width"), ("h", A + "layout_height"), ("weight", A + "layout_weight"),
    ("mt", A + "layout_marginTop"), ("mb", A + "layout_marginBottom"),
    ("ms", A + "layout_marginStart"), ("me", A + "layout_marginEnd"), ("gr", A + "layout_gravity"),
    ("vis", A + "visibility"), ("alpha", A + "alpha"), ("bg", A + "background"),
    ("elev", A + "elevation"), ("app:elev", P + "elevation"),
    ("tx", A + "translationX"), ("ty", A + "translationY"), ("tz", A + "translationZ"),
    ("clk", A + "clickable"), ("tag", A + "tag"), ("layout", "layout"), ("stub", A + "layout"),
]
CONSTRAINT = re.compile(re.escape(P) + r"layout_constraint(\w+?)_to(\w+?)Of$")


def short(value):
    return value.split("/")[-1]


def describe(element):
    parts = []
    for key, attr in KEYS:
        value = element.get(attr)
        if value is not None:
            parts.append(f"{key}={short(value) if key in ('id', 'layout', 'stub') else value}")
    constraints = []
    for attr, value in element.attrib.items():
        m = CONSTRAINT.match(attr)
        if m:
            constraints.append(f"{m.group(1)}>{m.group(2)}:{short(value)}")
    if constraints:
        parts.append("c=" + ",".join(constraints))
    return " ".join(parts)


def tag_name(element):
    tag = element.tag.split(".")[-1]
    if tag == "view":
        tag = "view:" + re.split(r"[.$]", element.get("class", "?"))[-1]
    return tag


def dump(path, max_depth):
    with open(path, encoding="utf-8") as f:
        source = f.read()
    # start lines of the elements in document order, taken from the XML parser itself (comments, CDATA etc. can't confuse it)
    start_lines = []
    parser = expat.ParserCreate()
    parser.StartElementHandler = lambda name, attrs: start_lines.append(parser.CurrentLineNumber)
    parser.Parse(source.encode("utf-8"), True)
    lines = iter(start_lines)
    print(f"== {path}")

    def walk(element, depth):
        line = next(lines)
        if depth <= max_depth:
            print(f"{line:5} {'  ' * depth}{tag_name(element)} {describe(element)}".rstrip())
        for child in element:
            walk(child, depth + 1)

    walk(ET.fromstring(source), 0)


def main():
    args = sys.argv[1:]
    max_depth = 999
    if "--depth" in args:
        i = args.index("--depth")
        max_depth = int(args[i + 1])
        del args[i:i + 2]
    if not args:
        print(__doc__)
        sys.exit(2)
    for path in args:
        dump(path, max_depth)


if __name__ == "__main__":
    main()
