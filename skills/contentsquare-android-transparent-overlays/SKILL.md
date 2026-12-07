---
name: contentsquare-android-transparent-overlays
description: Detect transparent overlays (full-screen or large partial Views or Composables drawn on top of other content, fully or partly transparent) in the Android source code of one screen, and on request exclude them from interaction tracking with the CSQ SDK API (CSQ.ignoreInteractions / View.csqIgnoreInteractions / CsqIgnoreInteraction). Use when the user wants to find, check or fix transparent overlays for a screen name (CSQ.trackScreenview) or an Activity.
---

# Contentsquare Android SDK, handle transparent overlays

Find the transparent overlays of one screen by reading the source code, report them, and, if the user agrees, exclude them with the CSQ SDK API.

## 0. Checklist (work through it in this order)

1. Check the prerequisites: CSQ SDK present and version ≥ 1.13.0 (section 1). Stop if they are not met.
2. Find the starting point from the screen name or Activity name (section 2).
3. Build the UI tree of the screen from the source code and save it to the scratchpad (section 3).
4. Detect and classify the overlays, and check for existing API calls (section 4). **No source changes in this step.**
5. Report the overlays and ask which ones should be excluded (section 5).
6. Only after the user's answer: apply the API, build the debug variant, and write the final report (section 6).

**Scripts** (in `scripts/` next to this file; run with `python3 -I`, they only read files):
- `xmltree.py <layout.xml> [...] [--depth N]`: prints the View hierarchy of layout files with line numbers and the attributes relevant here (id, size, weight, margins, constraints, visibility, alpha, background, elevation, translation, `<include>`/`ViewStub` layouts). Use it to get an overview of large layouts before reading the relevant parts in detail (section 3).
- `overlays.py <tree.json> [--content x,y,w,h]`: computes absolute rectangles from the tree (section 3) and prints the overlay candidates of the heuristic (section 4) with the siblings they cover, their visible parts, and the content below their transparent parts at the start and end scroll position (candidates hiding no content are printed as `REJECTED`). It is a starting point; verify every candidate by hand.

## 1. Prerequisites

**Input**: a screen name or the name of an Activity. If neither is in the prompt, ask for it.

**CSQ SDK check**:
- Look for the dependency `com.contentsquare.android:sdk` in all build files of the project (`build.gradle`, `build.gradle.kts`, `gradle/libs.versions.toml` and other version catalogs, `buildSrc`, convention plugins, BOMs). Resolve the version through variables, catalog entries and properties. If it cannot be resolved statically (e.g. a system property or a dynamic version), identify an existing debug variant of the application module and run `./gradlew :<app module>:dependencies --configuration <variant>RuntimeClasspath` (e.g. `debugRuntimeClasspath` without flavors or `freeDebugRuntimeClasspath` for a `free` flavor), then read the resolved version. If several variants are relevant, ask the user which one to analyse.
- Other Contentsquare artifacts (e.g. the legacy `com.contentsquare.android:library`) do **not** count as the CSQ SDK.
- **SDK missing**: tell the user to integrate the CSQ SDK completely before using this skill, point them to https://docs.contentsquare.com/en/csq-sdk-android/experience-analytics/, and stop.
- **Version below 1.13.0**: tell the user to update the CSQ SDK to the latest version first, and stop.
- **Compose**: if the screen uses Compose, `CsqIgnoreInteraction` needs `com.contentsquare.android:sdk-compose` (same version). If it is missing, say so in the report of section 5. Detection still runs; Compose overlays cannot be fixed until the artifact is added.

## 2. Find the starting point

- **Screen name** given: search for `CSQ.trackScreenview("<screen_name>"` (Kotlin and Java, also with `customVars`). Also check whether the name is passed through a constant, a string resource or a wrapper function (e.g. search for the literal and then for its usages). The starting point is the Activity, Fragment or Composable that sends this screen view.
- **Activity** given: search for the class (`class <Name>` in Kotlin/Java) and its `<activity>` entry in the manifest.
- **Unclear** whether it is a screen name or an Activity: do both searches.
- **Several matches** (or none that fits exactly but similar ones): let the user choose one of the matches (`AskUserQuestion`, with file and line for each option). If nothing matches, say so and stop.

## 3. Build the UI tree

Read the code in depth, starting from the file of section 2:
- **Views**: `setContentView`, ViewBinding/DataBinding (`ActivityXxxBinding` → `activity_xxx.xml`), inflated layouts, Fragments (`FragmentContainerView`, `supportFragmentManager` transactions, Navigation graph start destinations), Views added in code (`addView`, `WindowManager`, dialogs, `PopupWindow`).
- **Elements added or changed in code**: read the whole Activity/Fragment/custom View code (not only the layout) for everything that adds children or changes visible properties at runtime, e.g. `Toolbar` title/subtitle/menu items/navigation icon/logo (`title = ...`, `menu.add`, `inflateMenu`, `setNavigationIcon`), `TabLayout.addTab`, `BottomNavigationView` menus, `addView`, adapters filling lists, `setBackground*`, `setImage*`, `text = ...`, `visibility`/`isVisible`/`alpha` changes, padding. Add each to the tree at the right place with `src` pointing to the code line and a label ending in "(added in code)" or "(changed in code)". Check whether code anywhere changes the visibility of its ancestors.
- **XML**: for an overview, run `python3 -I <skill dir>/scripts/xmltree.py <layout files>` (with `--depth N` for very large files), then read the relevant parts. Elements that are too small to reach the 25 % threshold for partial overlays (section 4) and whose subtree cannot extend beyond them do not need to be analysed in detail. Follow `<include>`, `<merge>`, `<ViewStub>` (inflated or not), custom View classes (read their constructors and `init` blocks), styles/themes that set backgrounds, `android:alpha`, `android:visibility`, `android:clickable`, resource qualifiers (use the default layout unless the user names a configuration).
- **Compose**: `setContent`, `ComposeView`, every called Composable in other files (follow the calls), `Scaffold` slots (topBar, bottomBar, snackbarHost, floatingActionButton, content), `Box` stacking, `Dialog`/`Popup`, conditional branches (`if`/`when` around a Composable), `AnimatedVisibility`, `Modifier.alpha`/`graphicsLayer`, `Modifier.fillMaxSize()`.
- **Library Composables and Views**: also look inside components from libraries that stack layers internally (e.g. Material `ModalBottomSheetLayout`, `BottomSheetScaffold`, `BackdropScaffold`, `ModalDrawer`/`ModalNavigationDrawer`, `Scaffold`, `ModalBottomSheet`; Views such as `DrawerLayout`, `BottomSheetDialog`). Read their source in the version the project uses (sources JAR in the Gradle cache, e.g. `~/.gradle/caches/modules-2/files-2.1/<group>/<artifact>-android/<version>/*/…-sources.jar`) and add the internal elements (e.g. a scrim) to the tree with `src` pointing to the library file and line and a label ending in "(library-internal)". Record their states (e.g. scrim alpha 0 without touch handling while the sheet is hidden, a semi-transparent scrim that dismisses on tap while it is shown).
- **Containers meant to wrap the content**: some library containers are documented to be the **parent** of the screen content and draw only decoration on top of it, e.g. `androidx.core.view.insets.ProtectionLayout` (Javadoc: "A layout drawing views under system bars, called Protections, to ensure enough contrast between the system bars … and the app content"; its protection Views are added by the library in `onAttachedToWindow`, sized to the system bar insets, always above the other children). Read the Javadoc/documentation of such a container and record whether it is used as documented (parent of the content) or not (e.g. added as a **sibling** above the content, such as `rootView.addView(ProtectionLayout(...))` on the DecorView). Mark its library-created children as "decoration (library-internal)".
- **Mixed**: `AndroidView` inside Compose and `ComposeView` inside XML keep their nesting.

**Tree content**: for every element (View or Composable) record:
- name/label (class + id/testTag/function name) and the source location (file:line),
- position (x, y relative to the parent), width and height in dp, derived from the layout parameters for a reference screen (use 411 x 914 dp, a typical phone, unless the code suggests something else; `match_parent`/`fillMaxSize` take the parent's size, `wrap_content` an estimate from the content). Mark estimated values,
- background color, alpha and other transparency properties (`alpha`, transparent/`#00...` colors, `Color.Transparent`, `graphicsLayer`),
- **opaque**: whether the element's own drawing covers its whole rectangle (an opaque background or an image filling its bounds). A background also counts as opaque if its **effective opacity is at least 50 %** (alpha of the colour, e.g. `#DEDEDEDE` = 0xDE/0xFF ≈ 87 %, multiplied by the `alpha` of the element and of its ancestors): content behind it is visible only weakly. Text, icons, fully transparent backgrounds and backgrounds with a lower opacity (e.g. a 30 % scrim) are not opaque; a container is not opaque just because its children are,
- **content vs. background**: whether the element carries real content (text, image, icon, button, a clickable or scrollable element) or only background (a plain color fill or decoration). Only real content counts when checking what an overlay hides (section 4),
- **clipping**: whether the element clips its children to its own bounds. Views (`ViewGroup`) clip by default (`clipChildren=true`); set `clip: false` for `android:clipChildren="false"`/`setClipChildren(false)`. Compose layouts (`Box`, `Row`, `Column`, `ConstraintLayout`, ...) do **not** clip unless `Modifier.clip`, `clipToBounds` or a scroll modifier is applied, so set `clip: false` for them by default and omit it only where they clip. A child larger than its clipping parent counts only within the parent's bounds; without this, an oversized opaque child would wrongly count as covering the content below the overlay,
- **scrolling**: whether the element is a scroll container (`verticalScroll`/`horizontalScroll`, `LazyColumn`/`LazyRow`/lazy grids, `RecyclerView`, `ScrollView`/`NestedScrollView`/`HorizontalScrollView`, `ViewPager`/`ViewPager2`), its scroll axis and the extent of its content (estimate; include paddings such as system bar insets at the start and end),
- visibility (`gone`/`invisible`, `isVisible = false`, Composables not emitted because of a condition: note the condition), visible content of its own (text, image, icon, button, non-transparent background), animations that change visibility or alpha.
- **child order**: the position of the element among its siblings in the UI tree **at runtime** (later = drawn on top, see "Child order" below) and every property that changes the drawing order (see "Elevation and z-order" below).

**Child order**: what counts is the order in which the element instances are inserted into their parent in the UI tree at runtime, not where an element is defined in the code (a View created in a field, a Composable function in another file).
- XML: the order of the elements in the file; `<include>`/`<merge>` insert their elements at their position, an inflated `ViewStub` replaces the stub at its position.
- Views in code: the order of the `addView` calls at runtime (`addView(child)` appends, `addView(child, index)` inserts at `index`), inflation with `attachToRoot`, later calls such as `bringToFront()` (moves to the end), `removeView` + `addView`, Views added after an asynchronous event (callback, `post`, coroutine). Follow the execution order (`onCreate`, `onViewCreated`, `onResume`, listeners), not the order of declarations.
- Compose: the order in which the child Composables are **emitted** while the parent's content runs (calls in the executed branch of `if`/`when`, loop iterations, Composables passed as parameters at the point where they are invoked). Composables are drawn in the order in which their layout **places** them; for `Box`, `Column`, `Row`, `ConstraintLayout` this is the emission order, custom `Layout`s and `SubcomposeLayout`s can differ (e.g. `Scaffold` places the content first, then top bar, snackbar host, bottom bar and FAB, whatever order the parameters are written in).
- Custom drawing order: `ViewGroup.getChildDrawingOrder` / `isChildrenDrawingOrderEnabled` (e.g. in custom ViewGroups) change the drawing order; record the resulting order.

**Elevation and z-order**: the child order is not always the drawing and touch order.
- Views: a sibling with a higher Z (`elevation` + `translationZ`) is drawn **above** siblings with a lower Z, regardless of the order, and `ViewGroup` also dispatches touches in this Z order, so it receives touches first. Include default elevations of Material components (e.g. `AppBarLayout`, `BottomNavigationView`, `MaterialCardView`, `FloatingActionButton`, `NavigationRailView`; check the theme/style if in doubt). Record the effective Z of every sibling.
- Compose: `Modifier.zIndex` changes the drawing and touch order among the children of the same parent in the same way.
- Keep the `children` in the JSON tree in **child order** and give every sibling with a non-zero effective Z the field `z` (dp; e.g. a `Button` with the default `stateListAnimator` of `Widget.Material.Button`/`AppCompatButton` has Z = 2 dp). `overlays.py` uses the child order for the heuristic and the Z order (stable sort) for drawing, covering and touches.
- Elements with a higher Z that come earlier in the child order lie **above** an overlay candidate: the candidate does not cover them, and they get the touches first. The candidate stays a candidate (section 4), but these elements do not count as content below it; if all covered siblings lie above it, it hides nothing and is rejected. State this in the report (section 5).

**Dynamic states**: overlays are often shown only in some states (loading, error, dialog). If visibility depends on state, record each relevant state and evaluate it in section 4 as if the element were visible, noting the condition. Do not run the app.

**Saving the tree**: write the tree as JSON (format in the docstring of `scripts/overlays.py`: relative `x`, `y`, `w`, `h`, `visible`, `leaf_content`, `opaque`, `content` (set `content: false` explicitly for background-only elements), `scroll` (`axis`, `extent`), `clip` (default true; `false` for Compose layouts and `clipChildren="false"`), `z`, `decoration`, `children` in child order, plus `label` and `src`) to the scratchpad, e.g. `<scratchpad>/<screen>_tree.json`, and run `python3 -I <skill dir>/scripts/overlays.py <scratchpad>/<screen>_tree.json` (with `--content x,y,w,h` when the screen is clearly split into system bars + content). For screens with many elements, include every container and every element relevant to overlap; long lists may be summarised as one node with their full size.

## 4. Detect transparent overlays (no source changes!)

**Do not modify any source file in this step.**

**Heuristic:** an element is an overlay candidate if
1. its area (width × height) is **≥ 90 %** of the screen area, or of the content area if the screen is clearly split into system bars + content (**full-screen overlay**), or **≥ 25 %** (**partial overlay**, see below), **and**
2. it comes **later** among its parent's children than other sibling(s) (drawn on top), and at least one of those earlier siblings **really overlaps it geometrically** (the rectangles intersect with a non-zero area) and carries content beneath it. Earlier siblings that do not count: zero-size elements, invisible elements, and siblings that only lie next to it (e.g. stacked sections in a column). An element without earlier siblings is no candidate, even if it is large. **And**
3. it is not invisible itself (and has no invisible ancestor). Elements visible only in some states (section 3) count as visible; report the condition.

The heuristic uses the **child order** (section 3). Whether a candidate really covers its earlier siblings depends on the **drawing order** (Z, section 3): earlier siblings with a higher Z lie above it and are not covered. A sibling that comes later in the child order but lies below the candidate because of a lower Z is covered and also makes the element a candidate.

Check the candidates (rectangles in absolute coordinates, from `overlays.py`) and verify each one by hand before reporting.

**Partial overlays** (≥ 25 % and < 90 % of the area) are checked like full-screen overlays (child order, Z, content below the transparent parts, scrolling), with one more condition: they must be **(almost) fully transparent**, i.e. have no visible part of their own with real content and no opaque part; at most a background with an effective opacity below 50 % is allowed. Otherwise they are normal UI elements (cards, panels, sections) and are rejected. Typical cases: several transparent layers that each cover a part of the screen (e.g. a third each) above a list. Report them in their own group (section 5); do not add them together into one full-screen overlay.

**Content below the transparent parts:** being large and on top is not enough; a candidate only stays a transparent overlay if it really hides something. The transparent parts of a candidate are its area minus the areas of its opaque descendants (and its own area, if it is opaque itself). The candidate stays an overlay only if **real content** (text, image, icon, button, clickable or scrollable element; not plain backgrounds or decoration) of the covered earlier siblings lies under these transparent parts **and** is not hidden there by opaque elements drawn later (e.g. a header or bottom bar above it). `overlays.py` computes this ("exposed content").
- Do not decide by the size of the transparent area: real screens have gaps between cards, side margins and lists without a background, so transparent parts are normal. What matters is whether content lies below them.
- Evaluate **both** the start and the end scroll position of every scroll container (content can be shorter than the viewport, paddings at the end leave gaps). If content is exposed in at least one position, the candidate stays.
- If no content is exposed in any position, reject the candidate and report it as "hides no content below its transparent parts" with a short reason (what lies below the gaps, what covers them). This also covers an opaque full-screen element that hides everything below it.

**Scrolling:**
- **The candidate is itself a scroll container** (e.g. the main list of the screen): it is usually the main content, and its scroll gestures are interactions the SDK must record. It only stays a candidate if content is exposed (see above). If it stays, add a warning to the report and exclude it at most with `includeSubtree = false`, never with `includeSubtree = true` (that would exclude the whole content).
- **Scrollable content below the overlay** (e.g. a list under a transparent layer): this is the typical problem pattern, because the overlay receives the swipe gestures meant for the list. It does not change the detection, but record it for the report.

**Classify** the candidates:
- **Fully transparent overlay**: nothing visible of its own (no visible leaf content such as text, button, image, or only zero-size children). Often used for placeholders, progress indicators, dialogs, snackbar hosts.
- **Semi-transparent overlay**: contributes visible parts itself (e.g. app bar and bottom bar on top of a list that fills the screen). Only those parts are visible; the rest is transparent.
- **Backgrounds**: a visible background (opacity > 0) is a visible part of its own, even without content, so an overlay with such a background is never fully transparent. A background with an effective opacity of at least 50 % counts as opaque (section 3) and hides the content behind it, so usually such an overlay is rejected ("hides no content below its transparent parts").
- **Decoration of containers meant to wrap the content** (section 3, e.g. the protection Views of a `ProtectionLayout`): they do not count as visible parts for the classification, even if they are drawn with an opaque or gradient background; a container with only such children is **fully transparent** (`includeSubtree = true`). They still count as opaque where they cover content (content below them is hidden).
- If the classification is unclear, pick the more plausible one and list it as an assumption in the report.
- **Elements added or changed in code** (section 3) count for the classification like XML elements: visible ones make the overlay semi-transparent. Code-added elements below an invisible ancestor (e.g. menu items of a `gone` Toolbar) do not count, but record which classification would apply if that ancestor became visible (usually semi-transparent with `includeSubtree = false`).

**Transparent containers inside a semi-transparent overlay**: `includeSubtree = false` excludes only the overlay element itself (for Compose: only the node(s) emitted directly inside `CsqIgnoreInteraction`), not its descendants. Transparent containers between the overlay and its visible parts (e.g. the single `ConstraintLayout` child of an overlay `LinearLayout`, or a chain of `FullBox`/`Box(fillMaxSize)` wrappers) cover the content just as much and would stay tracked. For every semi-transparent overlay, list each descendant that
- is visible and reaches the same size threshold as the overlay (90 % for full-screen, 25 % for partial overlays),
- draws nothing itself (no background, no content, not library decoration) and is no scroll container (scrollable elements are content),

as a **transparent container in the overlay**. It is excluded together with the overlay: with `includeSubtree = false` if visible parts lie below it, with `includeSubtree = true` if its subtree has no visible part. `overlays.py` prints them ("transparent container in overlay"). Not needed for fully transparent overlays (`includeSubtree = true` covers them).

**Existing API calls**: for every overlay check whether it is already excluded:
- Views: `CSQ.ignoreInteractions(<view>)` / `CSQ.ignoreInteractions(<view>, includeSubtree = ...)` (Java: `CSQ.ignoreInteractions(view, true|false)`) or the extension `<view>.csqIgnoreInteractions(...)`. Resolve which View the argument refers to (binding property, `findViewById`, variable). The default of `includeSubtree` is `true`.
- Composables: wrapped (directly or through the calling function) in `CsqIgnoreInteraction(ignore = ..., includeSubtree = ...) { ... }`. Note the value of `ignore` (only `true`, or a condition that is true while the overlay is shown, counts as excluded).
- **Wrapper functions**: projects often call the API through their own helpers (e.g. `ContentsquareWrapper.ignoreInteractions(view, includeSubtree)` that calls `CSQ.ignoreInteractions(view, includeSubtree)`, or a custom Composable that wraps `CsqIgnoreInteraction`). Before checking the overlays, search the project for every function whose body calls `CSQ.ignoreInteractions`, `csqIgnoreInteractions` or `CsqIgnoreInteraction`, and treat calls of these wrappers like direct API calls. Resolve how the wrapper's parameters map to `includeSubtree` and `ignore` (including defaults), and note conditions inside the wrapper. Report the wrapper call and the wrapper's location.
- **SDK tags for library components**: `CsqTag(CsqTag.<Tag>) { ... }` (package `com.contentsquare.api.compose`, e.g. `CsqTag.ModalBottomSheetLayout`) marks a library component for special SDK processing (for `ModalBottomSheetLayout` the SDK treats its scrim as transparent and detects it as an overlay). It is **not** an exclusion of interactions; report it as "SDK tag present" next to the result of the check. For a `ModalBottomSheetLayout` without this tag, recommend adding it in the report (do not add it automatically).
- Also check an excluded **ancestor**: an ancestor excluded with `includeSubtree = true` already excludes the overlay and its children.
- Compare with the classification: fully transparent ↔ `includeSubtree = true`, semi-transparent ↔ `includeSubtree = false`. Record "matches" or "does not match" (with the expected value).
- For a semi-transparent overlay, check its transparent containers in the same way; the overlay only counts as correctly excluded if all of them are excluded too.

## 5. Report to the user

Print a list of all overlays in two groups, **full-screen overlays** first, then **partial overlays** (with their share of the area in %), one entry each, with:
- label (class, id/testTag/function name) and source location (file:line, layout file and line for Views), the Activity/Fragment/Composable it belongs to,
- absolute position and size (dp, mark estimates), fully or semi-transparent, the visible parts (for semi-transparent) and the content below it,
- **exposed content**: the content of the covered elements that lies under the transparent parts and is not hidden by later elements (with file:line), at the start and end scroll position,
- **scrolling**: "covers scrollable content: <element, file:line>" if scrollable content lies below the overlay; for an overlay that is itself a scroll container, the warning that it is likely the main content and must be excluded at most with `includeSubtree = false`,
- **elements added or changed in code** inside the overlay: each one with its code location (file:line), what it is (e.g. "Toolbar title", "2 menu actions", "navigation icon", "padding = system bars") and whether it is visible. For code-added elements below an invisible ancestor, name that ancestor (with the location of its visibility, e.g. `android:visibility="gone"` at file:line), state that the code never makes it visible (or where it does), and give the classification that would apply if it became visible. Write "none" if there are none; never base "empty" or "fully transparent" on the XML alone,
- **visibility**: either "always visible" or, for an overlay visible only in some states, an explicit marker **"Conditional: visible only when <condition>"** (e.g. `uiState.isLoading == true`, file:line of the condition). Put this marker in the first line of the entry so it cannot be overlooked; never report a conditional overlay without it,
- **transparent containers in the overlay** (semi-transparent overlays only): each with label, file:line, size and the planned `includeSubtree` value, and whether it is already excluded; or "none",
- **z-order deviations**: elements drawn above the overlay because of a higher elevation/`translationZ`/`zIndex` although they come earlier in the child order (label, file:line, effective Z), with the note that these areas are not covered by the overlay and receive touches first; or "none",
- the existing API call (location, `includeSubtree` value; for a wrapper: the wrapper call, the wrapper's location and the API call it makes) and whether it matches the classification; or "not excluded",
- assumptions (unclear classification, estimated sizes).

**Containers used against their documentation** (section 3): for an overlay that is a container meant to wrap the content but used as a sibling above it, add the note **"Incorrect usage: according to the documentation, <class> is meant to be the parent of the screen content (<doc link or Javadoc quote>)"**, and say that the proper fix is to make it the parent of the content, which also removes the overlay; excluding it with the API is the alternative if the structure cannot be changed. The API fix is still offered in the question below. Used as documented, such a container is no candidate (it has no covered sibling, and its decoration is usually far below the 25 % threshold); mention it only if it would otherwise look suspicious.

**Library-internal overlays** (created inside a library component, section 3): first check whether the overlay can be wrapped on its own at a call site in the project code (e.g. the library offers a slot or parameter for it). If it cannot, mark the entry with **"Library-internal: cannot be excluded on its own with the API"** in its first line and list the possible variants with their consequences instead of offering a fix, e.g. for a scrim inside `ModalBottomSheetLayout`:
- `CsqIgnoreInteraction(ignore = true, includeSubtree = false) { ModalBottomSheetLayout(...) }` only excludes the outer node of the component; the scrim stays tracked,
- the same with `includeSubtree = true` excludes the whole component including the screen content and the sheet,
- changing the component's parameters (e.g. `scrimColor = Color.Unspecified`) removes the overlay but changes the behaviour (no dimming, no tap to dismiss) and is not an API call.
Name the SDK tag status (section 4). Such overlays are not offered in the question below and are not changed in section 6.

Also mention notable candidates that were rejected, with the reason (e.g. "partial: has visible parts with content or opaque parts, normal UI element", "hides no content below its transparent parts" with what lies below the gaps and what covers them, "all covered siblings are drawn above it because of a higher Z" with the elements and their Z, no earlier sibling, only invisible siblings). If there are no overlays, say so and end here.

**Manual verification (mandatory)**: the analysis is based on the source code only (estimated sizes, assumed insets and default styles, states that depend on runtime data). Before the question below, always end the report with a clearly visible request to the user to verify each reported overlay manually.

Then ask (`AskUserQuestion`, multi-select, one option per overlay (full-screen or partial; name the category in the option) that is not excluded correctly and is not library-internal, plus "all"; at most 4 options per question, so with 4 or more overlays leave out "all" and say that selecting every option means all, or split them into several questions) which overlays should be excluded with the CSQ SDK API. Overlays that already match are not offered. For a mismatching existing call, offer to correct it. If no overlay is left to offer (all excluded correctly or library-internal), do not ask and end after the report.

## 6. Apply the API

Only for the overlays the user selected.

Always insert the CSQ SDK API calls **directly** (`CSQ.ignoreInteractions`, `CsqIgnoreInteraction`), even if the project has its own wrapper functions (section 4). Wrappers are only recognised when checking existing calls, never used for new ones.

**Android Views**: in `onCreate` of the Activity the View belongs to, after the content view is set (`setContentView` / binding), add
```kotlin
import com.contentsquare.CSQ

CSQ.ignoreInteractions(<view>, includeSubtree = true)   // fully transparent
CSQ.ignoreInteractions(<view>, includeSubtree = false)  // semi-transparent
```
- Fully transparent: `includeSubtree = true` (the overlay and all its children are excluded).
- Semi-transparent: `includeSubtree = false` (only the overlay, not its children).
- Get the View the way the file already does (binding property, `findViewById`). Java: `CSQ.ignoreInteractions(view, true|false);`.
- If the View is not available in the Activity's `onCreate` (it lives in a Fragment, an inflated `ViewStub`, a dialog or a View created later), add the call at the earliest point where the View exists (e.g. `Fragment.onViewCreated`, right after inflating) and list it as a deviation in the report.
- Correcting an existing call: change its `includeSubtree` value instead of adding a second call.
- Transparent containers of a selected semi-transparent overlay (section 4) are excluded together with it, each with its own call, directly after the overlay's call.

**Composables**: wrap the overlay Composable in `CsqIgnoreInteraction`; `ignore` is always `true`:
```kotlin
import com.contentsquare.api.compose.CsqIgnoreInteraction

CsqIgnoreInteraction(ignore = true, includeSubtree = true) {    // fully transparent
    LoadingOverlay()
}
CsqIgnoreInteraction(ignore = true, includeSubtree = false) {   // semi-transparent
    OverlayWithBars()
}
```
- Fully transparent: `includeSubtree = true`; semi-transparent: `includeSubtree = false`.
- Wrap at the call site of the overlay (keep the modifiers on the overlay itself, keep conditions such as `if (loading)` outside the wrapper). Do not change anything else (no added/removed modifiers, no changed order).
- Correcting an existing wrapper: change its parameters instead of nesting a second one.
- Transparent containers of a selected semi-transparent overlay (section 4) get their own `CsqIgnoreInteraction` at their call site (inside the overlay's Composable; nested wrappers are allowed, each one marks the nodes emitted directly inside it). If a container is created inside a library, the rules for library-internal overlays (section 5) apply to it.

**Build**: after all changes, build the debug variant of the application module (`./gradlew :<app module>:assembleDebug`; find the module with the `com.android.application` plugin). Fix compiler errors caused by the changes and build again. If the build fails for reasons unrelated to the changes, say so with the error output.

**Final report**: a short report with
1. every changed location (file:line, the overlay, the added/changed call with its `includeSubtree` value, and the "Conditional: visible only when <condition>" marker for conditional overlays), and deviations from the `onCreate` placement,
2. overlays not changed (not selected, already correct, library-internal with the variants and the SDK tag status),
3. the build result (command, success or the errors).

Do not commit unless the user asks.
