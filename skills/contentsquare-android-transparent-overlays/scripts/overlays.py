#!/usr/bin/env python3
"""Find transparent overlay candidates in a UI tree (JSON) built from source code.

Usage: python3 -I overlays.py <tree.json> [--content <x>,<y>,<w>,<h>]

Tree format (one object per node, children in CHILD order = order of insertion
into the parent at runtime, first = inserted first; see SKILL.md section 3):
{
  "label": "FrameLayout @+id/loading_overlay",     # human readable
  "src": "res/layout/activity_main.xml:42",        # file:line
  "x": 0, "y": 0, "w": 411, "h": 914,              # dp, RELATIVE to the parent
  "visible": true,                                 # false = GONE/INVISIBLE/not composed; alpha 0 remains true
  "leaf_content": false,                           # draws something itself (text, image, button, background)
  "opaque": false,                                 # its own drawing covers its whole rect (opaque background,
                                                   #   image filling its bounds); text/icons alone are not opaque
  "content": false,                                # real content: text, image, icon, button, clickable or
                                                   #   scrollable element; a plain color/decoration is NOT content
  "scroll": {"axis": "y", "extent": 1755},         # optional: scroll container, extent of its content (dp)
  "clip": false,                                   # optional: whether the node clips its children to its own bounds.
                                                   #   Default true (View ViewGroups: clipChildren=true). Set false for
                                                   #   clipChildren="false" and for Compose layouts without
                                                   #   Modifier.clip/clipToBounds (Box, Row, Column do not clip)
  "z": 3,                                          # optional: effective Z among its siblings (dp; Views:
                                                   #   elevation + translationZ incl. defaults, Compose: zIndex)
  "decoration": true,                              # optional: library-created decoration of a container meant to
                                                   #   wrap the content (e.g. ProtectionLayout protections); not a
                                                   #   visible part for the classification, still covers as opaque
  "children": [ ... ]
}
The root node is the screen (its w x h is the screen size). `opaque` or `content` imply `leaf_content`.
`opaque` is also true for a background whose effective opacity is >= 50 % (content behind it is visible only weakly).
Drawing and touch order = children sorted by `z` (stable, default 0).
Without an explicit `content`, a node that draws counts as content (conservative); set `content: false` for
plain backgrounds/decoration.

Candidates come from the geometric heuristic in child order (size >= 90 % of the reference area = full-screen
overlay, or >= 25 % = partial overlay; later sibling over an earlier sibling with content) or from the drawing order (a sibling with content lies below it because of its Z). For
every candidate the script checks, at the start AND end position of all scroll containers, whether real content
(`content: true`) of the siblings drawn below it lies under transparent parts of the candidate and is not
hidden by opaque elements drawn after it (between it and the candidate, or above). If not, the candidate is reported as REJECTED. Earlier siblings drawn
above the candidate because of a higher Z are listed; they are not covered by it and get touches first.
A partial overlay must also be (almost) fully transparent: no visible part with content or opaque drawing,
at most a background with an opacity below 50 % (leaf_content without content/opaque); otherwise it is
REJECTED as a normal UI element. For semi-transparent candidates, transparent containers inside them that reach
the same threshold are listed ("exclude too"). Scroll containers always clip their children; other nodes clip
them unless `clip` is false, so a child larger than its clipping parent only counts within the parent's bounds
(intersected with every clipping ancestor). Only reads the file.
"""
import json
import sys


def area(r):
    return max(0.0, r[2]) * max(0.0, r[3])


def intersect(a, b):
    x1, y1 = max(a[0], b[0]), max(a[1], b[1])
    x2, y2 = min(a[0] + a[2], b[0] + b[2]), min(a[1] + a[3], b[1] + b[3])
    return (x1, y1, max(0.0, x2 - x1), max(0.0, y2 - y1))


def draws(node):
    return node.get("leaf_content", False) or node.get("opaque", False) or node.get("content", False)


def is_content(node):
    """Real content; without an explicit `content` flag, anything that draws counts (conservative)."""
    return node["content"] if "content" in node else draws(node)


def prepare(node, state, ox=0.0, oy=0.0, clip=None, hidden=False, parent=None):
    """Absolute (clipped) rectangles for one scroll state ('start' or 'end')."""
    node["parent"] = parent
    node["ax"], node["ay"] = ox + node.get("x", 0), oy + node.get("y", 0)
    full = (node["ax"], node["ay"], node.get("w", 0), node.get("h", 0))
    node["rect"] = intersect(full, clip) if clip else full
    node["hidden"] = hidden or not node.get("visible", True)
    cx, cy, child_clip = node["ax"], node["ay"], clip
    scroll = node.get("scroll")
    if scroll or node.get("clip", True):
        child_clip = node["rect"]
    if scroll:
        if state == "end":
            if scroll.get("axis", "y") == "y":
                cy -= max(0.0, scroll.get("extent", 0) - node.get("h", 0))
            else:
                cx -= max(0.0, scroll.get("extent", 0) - node.get("w", 0))
    for child in node.get("children", []):
        prepare(child, state, cx, cy, child_clip, node["hidden"], node)


def walk(node):
    yield node
    for c in node.get("children", []):
        yield from walk(c)


def by_z(children):
    return sorted(children, key=lambda c: c.get("z", 0))


def draw_walk(node):
    """Pre-order in effective drawing order (siblings sorted by Z, stable)."""
    yield node
    for c in by_z(node.get("children", [])):
        yield from draw_walk(c)


def shown(node):
    return not node["hidden"] and area(node["rect"]) > 0


def has_content(node):
    """Visible, non-zero-size drawing in the node or its subtree."""
    return shown(node) and (draws(node) or any(has_content(c) for c in node.get("children", [])))


def decorated(n):
    while n is not None:
        if n.get("decoration"):
            return True
        n = n.get("parent")
    return False


def visible_parts(node):
    """Visible parts for the classification (decoration of wrapping containers does not count)."""
    return [n for n in walk(node) if shown(n) and draws(n) and not decorated(n)]


def has_scroll(node):
    return any(n.get("scroll") and shown(n) for n in walk(node))


class Grid:
    """1 dp raster of the screen."""

    def __init__(self, w, h):
        self.w, self.h = int(round(w)), int(round(h))
        self.rows = [bytearray(self.w) for _ in range(self.h)]

    def _span(self, r):
        x1, y1 = max(0, int(round(r[0]))), max(0, int(round(r[1])))
        x2, y2 = min(self.w, int(round(r[0] + r[2]))), min(self.h, int(round(r[1] + r[3])))
        return x1, y1, x2, y2

    def fill(self, r, value):
        x1, y1, x2, y2 = self._span(r)
        if x2 > x1:
            for y in range(y1, y2):
                self.rows[y][x1:x2] = bytes([value]) * (x2 - x1)

    def count(self, r=None):
        x1, y1, x2, y2 = self._span(r) if r else (0, 0, self.w, self.h)
        return sum(self.rows[y][x1:x2].count(1) for y in range(y1, y2)) if x2 > x1 else 0


def exposed_content(root, cand, below):
    """Content of `below` under transparent parts of `cand`, not hidden by opaque elements drawn after it
    (elements between the content and the candidate, the candidate's opaque parts, and elements above it)."""
    order = list(draw_walk(root))
    index = {id(n): i for i, n in enumerate(order)}
    result, total = [], 0
    for sib in below:
        for n in walk(sib):
            if not (shown(n) and is_content(n)):
                continue
            target = intersect(n["rect"], cand["rect"])
            if area(target) == 0:
                continue
            after = index[id(n)] + sum(1 for _ in walk(n))  # skip the content's own subtree
            grid = Grid(root["rect"][2], root["rect"][3])
            grid.fill(target, 1)
            for c in order[after:]:
                if shown(c) and c.get("opaque"):
                    grid.fill(c["rect"], 0)
            exposed = grid.count()
            if exposed:
                result.append((n, exposed))
                total += exposed
    return total, result


def analyse(root, threshold, state):
    prepare(root, state)
    found = {}
    for parent in walk(root):
        children = parent.get("children", [])
        drawn = by_z(children)
        for i, node in enumerate(children):
            if not shown(node) or area(node["rect"]) < threshold:
                continue

            def overlaps(s):
                return shown(s) and area(intersect(s["rect"], node["rect"])) > 0 and has_content(s)
            earlier = [s for s in children[:i] if overlaps(s)]
            j = next(k for k, c in enumerate(drawn) if c is node)
            below = [s for s in drawn[:j] if overlaps(s)]
            if earlier or below:
                ids = {id(s) for s in below}
                above = [s for s in earlier if id(s) not in ids]
                found[id(node)] = (node, earlier, below, above, exposed_content(root, node, below))
    return found


def almost_transparent(node):
    """No visible part with real content or opaque drawing (weak backgrounds are allowed)."""
    return not any(n.get("opaque") or is_content(n) for n in visible_parts(node))


def transparent_containers(node, threshold):
    """Descendants of a semi-transparent overlay that are transparent themselves (draw nothing, no decoration)
    and reach the threshold; excluding only the overlay with includeSubtree = false would leave them tracked."""
    result = []
    for n in walk(node):
        if (n is node or not shown(n) or draws(n) or n.get("scroll") or decorated(n)
                or area(n["rect"]) < threshold):
            continue
        result.append((n, "false" if visible_parts(n) else "true"))
    return result


def fmt(n):
    return f"{n.get('label')} [{n.get('src', '?')}]"


def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        sys.exit(2)
    with open(args[0], encoding="utf-8") as f:
        root = json.load(f)
    prepare(root, "start")
    ref = root["rect"]
    if "--content" in args:
        ref = tuple(float(v) for v in args[args.index("--content") + 1].split(","))
    full_threshold = 0.9 * area(ref)
    threshold = 0.25 * area(ref)
    print(f"reference area {ref[2]:g} x {ref[3]:g} dp, full-screen overlay >= {full_threshold:g} dp^2, "
          f"partial overlay >= {threshold:g} dp^2")

    states = {s: analyse(root, threshold, s) for s in ("start", "end")}
    prepare(root, "start")
    keys = list(dict.fromkeys(list(states["start"]) + list(states["end"])))
    kept = 0
    keys.sort(key=lambda k: area((states["start"].get(k) or states["end"][k])[0]["rect"]) < full_threshold)
    for key in keys:
        node, earlier, below, above, _ = (states["start"].get(key) or states["end"][key])
        r = node["rect"]
        parts = visible_parts(node)
        kind = "semi-transparent" if parts else "fully transparent"
        exposed = {s: states[s][key][4] if key in states[s] else (0, []) for s in states}
        full = area(r) >= full_threshold
        category = "full-screen overlay" if full else f"partial overlay, {100 * area(r) / area(ref):.0f} % of the area"
        normal = not full and not almost_transparent(node)
        keep = any(exposed[s][0] > 0 for s in exposed) and not normal
        kept += keep
        if keep:
            verdict = "CANDIDATE"
        elif normal:
            verdict = "REJECTED (partial: has visible parts with content or opaque parts, normal UI element)"
        elif not below:
            verdict = "REJECTED (all covered siblings are drawn above it because of a higher Z)"
        else:
            verdict = "REJECTED (hides no content below its transparent parts)"
        print(f"\n{verdict} {fmt(node)}\n  category: {category}")
        print(f"  abs rect {r[0]:g},{r[1]:g} {r[2]:g} x {r[3]:g} dp; suggested: {kind}")
        if node.get("scroll"):
            print("  WARNING: the candidate itself is a scroll container; exclude at most with includeSubtree = false")
        print(f"  z {node.get('z', 0):g}")
        print("  earlier siblings in child order: " + ("; ".join(fmt(s) for s in earlier) or "none"))
        print("  drawn below it (covered): " + ("; ".join(fmt(s) for s in below) or "none"))
        ids = {id(s) for s in earlier}
        extra = [s for s in below if id(s) not in ids]
        if extra:
            print("  below it only because of Z: " + "; ".join(f"{fmt(s)} z {s.get('z', 0):g}" for s in extra))
        if above:
            print("  z-order deviation, drawn ABOVE it and gets touches first (not covered): "
                  + "; ".join(f"{fmt(s)} z {s.get('z', 0):g}" for s in above))
        if any(has_scroll(s) for s in below):
            print("  covers scrollable content: " + "; ".join(
                fmt(n) for s in below for n in walk(s) if n.get("scroll") and shown(n)))
        for s in ("start", "end"):
            total, items = exposed[s]
            detail = "; ".join(f"{fmt(n)} {a} dp^2" for n, a in items) if items else "nothing"
            print(f"  exposed content at scroll {s}: {total} dp^2 -> {detail}")
        for p in parts:
            print(f"  visible part: {fmt(p)}{' (opaque)' if p.get('opaque') else ''}")
        if parts and keep:
            for c, sub in transparent_containers(node, full_threshold if full else threshold):
                print(f"  transparent container in overlay (exclude too, includeSubtree = {sub}): {fmt(c)}")
    print(f"\n{kept} candidate(s), {len(keys) - kept} rejected. Verify each one by hand.")


if __name__ == "__main__":
    main()
