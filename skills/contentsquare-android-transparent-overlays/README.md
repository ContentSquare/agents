# contentsquare-android-transparent-overlays

An AI skill that finds **transparent overlays** on one screen of an Android app by reading its source code. A transparent overlay is a large View or Composable drawn on top of other content while being fully or partly transparent. If you want, the skill also excludes the overlays from interaction tracking with the CSQ SDK.

Transparent overlays make it difficult to correctly recognize tap and swipe gestures that are actually intended for the content underneath. As a result, the CSQ SDK records interactions on the wrong element.

## What it does

1. Checks that the CSQ SDK (`com.contentsquare.android:sdk` ≥ 1.13.0) is integrated.
2. Finds the screen by its screen name (`CSQ.trackScreenview`) or by its Activity name.
3. Builds the screen's UI tree from the code: XML layouts, Views added in code, Composables and library components.
4. Detects full-screen overlays (≥ 90 % of the screen) and partial overlays (≥ 25 % of the screen). It reports each overlay as fully transparent or semi-transparent, with the content it covers and any existing exclusion. **Source files are not changed in this step.**
5. Asks which overlays to exclude. It then adds `CSQ.ignoreInteractions(...)` for Views or `CsqIgnoreInteraction(...)` for Compose.

The analysis is based on source code only, so verify every reported overlay manually in the running app.

## How to use it

In your favorite AI tool, run the skill with a screen name or an Activity name:

```
/contentsquare-android-transparent-overlays ---Home---
/contentsquare-android-transparent-overlays HomeActivity
```

You can also just ask, for example *"Find transparent overlays for screen '---Home---'."*

## Helper scripts

These scripts are in `scripts/`. They only read files and are used by the skill:

- `xmltree.py <layout.xml> [...] [--depth N]`: prints the View hierarchy of layout files with the attributes that matter for overlays.
- `overlays.py <tree.json> [--content x,y,w,h]`: computes overlay candidates from a JSON UI tree.
