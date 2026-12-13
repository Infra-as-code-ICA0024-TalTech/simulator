# Design of the concept simulators

How the ICA0024 concept simulators are built: what they are for, how the pages are put together, the shared frame,
how a simulation is written, and how the site is checked, recorded and published. The README has the short version
and the step-by-step "how to add a simulation"; this document explains the parts behind it.

## Purpose

Nineteen small animated simulations, one Infrastructure as Code or GitOps idea each (idempotence, desired state,
images, push and pull, plan and state, locking, module versions, checks, GitOps, Kubernetes controllers). The same
pages serve two uses:

- **In a lecture** the instructor projects a simulation at 1280x720 and steps through it.
- **On their own** students open the same page, step through at their own pace and try the buttons.

There is one UI per concept and no modes: every step shows a caption, a short "why" under it, and at most one line
of real code. A simulation shows what happens and why; it is not a tool tutorial and needs no knowledge of HCL or
YAML syntax. Buttons act on the concept itself (run the script again, edit the code, change the cloud by hand,
revert a commit), not on the view.

## Constraints

- Static HTML, CSS and JavaScript. No build step, no runtime dependencies, no framework.
- Nothing is loaded from elsewhere: no CDN, no web fonts from Google, no analytics. A page works straight from disk
  (`file://`) as well as over HTTP, so a lecture room needs no network. The fonts (PT Sans, JetBrains Mono, SIL Open
  Font License) are self-hosted in `assets/fonts/`.
- The look is the eXtreme Automation (XA) design system, light only.
- English only, plain hyphens only (no en or em dashes), neutral fictional names (web-1, team "payments", repo
  `network-infra`).

## Structure

```
index.html              start page: groups and cards, built from the registry
assets/sims.js          the registry (SIM_GROUPS, SIMS)
assets/frame.js         the frame: page chrome, step engine, keyed rendering, keyboard, layout
assets/frame.css        tokens, fonts, frame, drawing helpers, start page
assets/logo.svg, favicon.png, fonts/, icons/
sims/<id>.html          one simulation per file (19)
tests/test_page.py      static checks (Python standard library only)
tests/fixture.html      a small test sim for checking the frame in a browser
tools/record.py         companion GIFs and card posters (uv script: Playwright, Pillow)
justfile, .vscode/tasks.json, .github/workflows/pages.yml
```

Every sim page loads the same three files, in this order, from `../assets/`: `frame.css`, `sims.js`, `frame.js`.
The rest of the page is the sim's own `<style>` (its drawing classes) and one script that calls `Sim.create`.

## The registry and the start page

`assets/sims.js` sets two globals:

- `window.SIM_GROUPS`: the start page sections in order (`concepts`, `images`, `servers`, `resources`, `modularity`,
  `workflows`, `kubernetes`), each with a title and a one-line idea.
- `window.SIMS`: one entry per simulation: `id` (also the file name `sims/<id>.html`), `group`, `title`, `idea`,
  `lecture` (the lecture that teaches the concept first or most fully), `status` (`ready` or `coming`) and `icon`
  (a tiny inline SVG for the card, coloured by classes mapped in `frame.css`).

The order of `SIMS` is the order of the cards and of the Prev and Next links; a group's entries stay together. The
frame takes a sim's title, its group (for the "All sims" link back to the right section) and its neighbours from
the registry, so a sim never repeats them.

`index.html` builds a section per group and a card per entry. A ready card links to its sim; a `coming` card is a
flat, dashed, grey tile. When the poster `sims/<id>.png` exists, it replaces the icon at the top of the card, and
hovering or focusing the card swaps in the looping GIF `sims/<id>.gif`. Without them (a fresh checkout) the card
keeps its icon.

## The frame (`assets/frame.js`)

`Sim.create(def)` builds the whole page around the sim's drawing:

- **Top bar**: the sim title (a link back to its group on the start page), the step counter, the (i) recap
  button; the XA logo in the middle; Prev, All sims and Next on the right.
- **Stage**: the drawing, scaled to fit.
- **Bottom bar**: the caption, the "why" line, the sim's buttons on the left and Reset, Auto and Step on the
  right, then the "In code:" line and a small copyright note.
- **Recap popover**: Remember, Common mistake, Simplified here, Lecture (HTML allowed in the values).

### State, steps and replay

A sim is a function of its state. `state()` returns a fresh state object; `render(s, sim)` draws the whole picture
from `s` every time. The story is `intro` (step 0) plus `steps`, each with a `caption`, a `why`, an optional `code`,
an optional `buttons` list (the button set from that step on) and a `run(s, sim)` that changes the state. A run may
be `async` and animate in phases: change `s`, `sim.render()`, `await sim.wait(ms)`, repeat.

Step back and Reset do not undo anything: they start again from `state()` and replay the first k steps instantly
(`sim.wait` resolves at once and transitions are off while replaying). That is why steps must be deterministic. A
generation counter makes stale animations stop when the user steps back or resets in the middle of one.

Free buttons (`buttons: { id: { label, caption, why, code, run } }`) run on the current state; the step stays where
it is. A label may be a function of the state, which makes a button a switch (for example "Make script idempotent"
and back). Inside a run, `sim.say(caption, code, why)` sets text that depends on what happened.

Caption and why change together after a short fade; only the latest request is applied, so a quick step back can
never be overwritten by a fade still pending from the step before.

### Keyed rendering

`sim.box(key, cls)` returns the element for a key (a `div` with class `k` plus `cls`), creating it on first use;
`sim.place(el, x, y, w, h)` positions it in drawing pixels. After each render the frame removes the keys the render
did not ask for. Because the same key keeps the same element, CSS transitions on `.canvas .k` animate every change of
position, size and colour; a new key fades in, a dropped key fades out. A sim keeps no DOM state of its own.

### Layout

The drawing has a fixed coordinate space, `size` (landscape, usually 1200x540), and optionally `portrait` (for
phones and tall windows; all 19 sims have one). `layout()` picks the size, scales the canvas to fit the stage with a
small margin and centres it. On screens under 700 px wide the page may scroll: the stage takes the drawing's height
and the bottom bar follows. A `ResizeObserver` re-runs the layout, and the sim re-renders when the size switches
between landscape and portrait (`sim.portrait` tells `render` which one it draws).

The bottom bar keeps a steady height between steps: the caption reserves two lines, the why line two lines, and the
"In code:" line is hidden (not removed) when a step has no code, so the drawing does not jump.

### Keyboard

Right arrow or Space: next step. Left arrow: step back. R: reset. A: auto-play (pauses on any button). 1-4: the
visible buttons. Esc: close the recap, otherwise back to the start page. `?speed=0.5` in the URL changes the
animation speed; reduced-motion users get shorter animations.

## The shared stylesheet (`assets/frame.css`)

- **Tokens**: the XA palette plus semantic tokens that sims use instead of raw colours: `--accent` (highlights, the
  Step button), `--edge` (outlines, headings), `--read` (in sync, success), `--warn` (changed, drift, pending),
  `--bad` (error, destroy), `--info` (read, busy), `--skip` (not involved), `--m1`...`--m4` (categories),
  `--surface`, `--surface-2`, `--line`, `--line-strong`, `--muted`, and `--t`, the base animation time.
- **Frame**: top bar, stage, bottom bar, buttons, recap popover, the narrow-screen rules.
- **Drawing helpers**: `.canvas .k` (the transitions for keyed elements), `.lbl`, `.big`, and `.mk ok` / `.mk no`,
  a check or a cross drawn in CSS for labels such as "ok" and "error" (the fonts have no check-mark glyph).
- **Start page**: hero, how-to line, groups, cards, badges, card icon colours, footer.

JetBrains Mono's contextual ligatures are switched off, so `->`, `~>` and `>=` show as typed.

## Text sizes at 1280x720

The projector size is the design target. Measured at 1280x720 on every step of every sim:

- caption 28 px bold, why line 16.4 px, "In code:" label 14.8 px and its code at least 16 px;
- the drawing is scaled by about 0.75 (0.80-0.93 in the three sims whose drawings fit the stage better), so
  drawing text shows at 0.75 times its size in drawing units: code in the drawings at about 9-17 px (most sims
  between 10 and 14.5 px), the smallest sans-serif labels at 8-11 px.

Drawing text is set per sim in drawing units; making it larger means a larger font in that sim's own style and
usually wider boxes, checked step by step.

## Anatomy of a simulation

A sim file is a copy of the common `<head>`, the sim's own styles, and one script:

```js
Sim.create({
  id: 'idempotence',                 // registry id = file name
  size: [1200, 540], portrait: [640, 920],
  recap: { remember: '...', mistake: '...', simplified: '...', lecture: 'Lecture 1' },
  state: fresh,                      // function returning a new state
  render: function (s, sim) { ... }, // sim.box / sim.place for every element
  intro: { caption: '...', why: '...', code: '' },
  steps: [ { caption, why, code, buttons, run }, ... ],   // about 4-7 steps
  buttons: { id: { label, caption, why, code, run }, ... } // at most 4 visible at a time
});
```

Typical helpers inside a sim: a `geometry(sim)` function that returns the landscape or portrait layout numbers, small
pure functions that change the state (a run of a script, a plan, a commit), and caption builders for button results
that keep within the caption length.

Content rules (in the README): one idea; captions of about 110 characters (120 at most); a why of one to three
plain sentences (340 characters at most); at most one short line of real code; facts general and tool-neutral, a
tool named only where the code line or a contrast needs it; "usually" or "often" for tendencies; illustrative
numbers marked as such in the recap.

Steps and buttons pass the same state through the same functions, so what a student finds with the buttons matches
what the story showed.

## Checks

`python3 tests/test_page.py` (also `just test`, and the first CI step) checks, with no dependencies:

- every page is self-contained: no external URLs (except the credit link `https://extremeautomation.io` as an
  `href`), no `@import`, `fetch`, XHR, dynamic or module imports; every local `src`, `href` and CSS `url()` exists;
  fonts ship with their licence;
- the registry: every planned id present and no unknown ones, ids unique, groups in order and kept together,
  numeric lectures that match the course plan, an icon per entry, a file for every ready entry;
- every sim page loads the three frame files and calls `Sim.create` with its own id;
- every ready sim: captions and whys single-quoted, within their lengths, and each caption followed by its why; a
  recap with all four parts and the right lecture;
- no en or em dashes in pages, scripts, styles or the README.

Browser checks are manual, with the README's checklist: 1280x720 on every step and button (no scrolling, the bottom
bar fits), 1920x1080 and 390x844, step back from every step, Auto to the end, `file://` and `http://` with no console
errors and no network requests. `tests/fixture.html` is a small sim for checking the frame itself.

## Companion GIFs and posters

`tools/record.py` (a uv script; Playwright and Pillow pinned in its header) opens each ready sim from disk in
headless Chromium at 800x470, hides everything but the title, step counter, drawing and caption, and presses Right
through the story. It takes screenshots at 10 frames per second while a step animates, holds each finished step long
enough to read its caption, drops caption sentences that point at the buttons, and writes:

- `sims/<id>.gif`: a looping GIF with one shared palette and unchanged pixels made transparent (small files);
- `sims/<id>.png`: the last frame, 480 px wide, the card poster.

The files are not in git (`.gitignore`); the Pages build records them, so the published GIFs always match the
sims. Locally: `just gifs` or `just gifs <id> ...`. A page error during recording fails the run.

## Build and publish

- `just serve` serves the folder at http://127.0.0.1:8000 (opening `index.html` from disk works too); `just test`
  runs the checks; `just gifs` records; `just pages` builds the site into `public/` (copies `index.html`, `assets`
  and `sims`, then records the GIFs into it); `just ci` runs the checks and the build; `just package` and
  `just package-worktree` zip the source. `.vscode/tasks.json` offers the same recipes and is generated from the
  justfile.
- `.github/workflows/pages.yml` runs on every push and pull request: the checks, the static copy into `public/`,
  Chromium for the recorder, and the recording. On `main`, when the repository variable `PAGES_ENABLED` is `true`,
  it uploads `public/` and deploys it to GitHub Pages. `tests/`, `tools/` and `docs/` are never published.
- The site is https://infra-as-code-ica0024-taltech.github.io/simulator/. A push to `main` goes live for students.

## Adding a simulation

Add or pick the entry in `assets/sims.js` (and its id and lecture in `EXPECTED_IDS` and `LECTURES` in the checks),
copy a finished sim to `sims/<id>.html`, write its state, render, story and buttons, set the entry to `ready`, run
the checks, go through the browser checklist and record its GIF. The README lists the fields and rules in detail.
