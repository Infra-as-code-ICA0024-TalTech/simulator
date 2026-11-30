# /// script
# requires-python = ">=3.11"
# dependencies = ["playwright==1.58.0", "pillow==12.0.0"]
# ///
"""Record a companion GIF for every ready simulation: the drawing and the caption only, played through its steps.

The page is opened from disk in headless Chromium with the top bar reduced to the title and step counter, and
without the why line, the buttons and the code line. The recorder presses Right through the steps, takes
screenshots while each step animates, and holds each finished step long enough to read its caption.

    uv run tools/record.py                     # all ready sims -> sims/<id>.gif and sims/<id>.png (card poster)
    uv run tools/record.py idempotence push-pull
    uv run tools/record.py --out public/sims   # the Pages build

Browser: the Chromium build of this Playwright version (CI: `playwright install --with-deps chromium`);
if it is not installed, the local Chrome is used.
"""
import argparse
import asyncio
import io
import pathlib
import sys
import time

from PIL import Image, ImageChops
from playwright.async_api import async_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
VIEW = (800, 470)          # viewport of the recording (CSS px); the drawing scales to fit
SETTLE = 0.75              # seconds to keep recording after a step's run has finished (CSS transitions)
FRAME = 0.1                # seconds between screenshots while a step animates (10 fps keeps the files small)
POSTER_W = 480             # width of the card poster

# Simplified frame: title and step counter on top, the drawing, one caption line below.
CAPTURE_CSS = """
.tb-home, .tb-nav, .tb-info, .whyline, .controls, .bottomline, .note { display: none !important; }
.topbar { display: flex !important; min-height: 0 !important; padding: 6px 14px !important; box-shadow: none !important; }
.tb-title { font-size: 19px !important; }
.tb-step { font-size: 13px !important; padding: 1px 9px !important; }
.bottombar { padding: 6px 14px 8px !important; }
.caption { font-size: 18px !important; margin: 0 !important; min-height: 2.44em !important; }
* { caret-color: transparent !important; }
"""

# The GIF has no buttons: drop caption sentences that point to them ("Now try the buttons.").
DROP_BUTTON_HINTS = """() => {
  const cap = document.querySelector('.caption');
  const fix = () => {
    const t = cap.textContent, s = t.replace(/\\s*(Now )?try the buttons[^.]*\\.?/gi, '');
    if (s !== t) cap.textContent = s;
  };
  new MutationObserver(fix).observe(cap, { childList: true, characterData: true, subtree: true });
  fix();
}"""


def hold_for(caption: str) -> float:
    """Seconds to show a finished step: long enough to read its caption."""
    return min(5.5, max(2.6, 1.2 + 0.035 * len(caption)))


async def record(browser, sim_id: str, out: pathlib.Path) -> str:
    page = await browser.new_page(viewport={"width": VIEW[0], "height": VIEW[1]}, device_scale_factor=1)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    await page.goto((ROOT / "sims" / f"{sim_id}.html").as_uri())
    await page.add_style_tag(content=CAPTURE_CSS)
    await page.evaluate(DROP_BUTTON_HINTS)
    await page.evaluate("document.fonts.ready.then(() => true)")
    busy = "document.documentElement.hasAttribute('data-busy')"
    await page.wait_for_function(f"document.documentElement.getAttribute('data-step') === '0' && !{busy}")
    await asyncio.sleep(0.6)
    total = int((await page.locator(".tb-step").inner_text()).split("/")[-1])

    frames = []                     # [png bytes, seconds shown]
    last_t = None

    async def snap(extra=0.0):
        nonlocal last_t
        png = await page.screenshot(type="png", animations="allow")
        now = time.monotonic()
        if frames and last_t is not None:
            frames[-1][1] += now - last_t
        frames.append([png, 0.0])
        last_t = now
        if extra:
            frames[-1][1] += extra
            last_t = time.monotonic()

    async def caption():
        return await page.locator(".caption").inner_text()

    await snap(hold_for(await caption()))
    for _ in range(total):
        await page.keyboard.press("ArrowRight")
        idle_since = None
        while True:
            started = time.monotonic()
            await snap()
            if await page.evaluate(busy):
                idle_since = None
            elif idle_since is None:
                idle_since = time.monotonic()
            elif time.monotonic() - idle_since >= SETTLE:
                break
            await asyncio.sleep(max(0.0, FRAME - (time.monotonic() - started)))
        frames[-1][1] += hold_for(await caption())
        last_t = time.monotonic()
    frames[-1][1] += 2.0            # the last step stays a little longer before the loop starts again
    await page.close()
    if errors:
        raise RuntimeError(f"{sim_id}: page errors: {errors}")

    # Merge identical consecutive frames.
    merged = []
    for png, dur in frames:
        if merged and merged[-1][0] == png:
            merged[-1][1] += dur
        else:
            merged.append([png, dur])
    images = [Image.open(io.BytesIO(png)).convert("RGB") for png, _ in merged]

    # One palette for the whole GIF (flat colours; no dithering), so colours do not shimmer between frames.
    sample = images[:: max(1, len(images) // 12)] + [images[-1]]
    sheet = Image.new("RGB", (VIEW[0], VIEW[1] * len(sample)))
    for n, im in enumerate(sample):
        sheet.paste(im, (0, VIEW[1] * n))
    palette = sheet.quantize(colors=255, method=Image.Quantize.MEDIANCUT)
    pal_frames = [im.quantize(palette=palette, dither=Image.Dither.NONE) for im in images]
    # Pixels a frame does not change become transparent (index 255): they show the previous frame through and
    # compress far better (palette indices 0-254 hold the colours).
    flat = [Image.frombytes("L", f.size, f.tobytes()) for f in pal_frames]
    for n in range(len(pal_frames) - 1, 0, -1):
        same = ImageChops.difference(flat[n], flat[n - 1]).point(lambda v: 255 if v == 0 else 0)
        idx = flat[n].copy()
        idx.paste(255, mask=same)
        frame = Image.frombytes("P", idx.size, idx.tobytes())
        frame.putpalette(pal_frames[n].getpalette())
        pal_frames[n] = frame
    durations = [max(40, round(d * 100) * 10) for _, d in merged]

    gif = out / f"{sim_id}.gif"
    pal_frames[0].save(gif, save_all=True, append_images=pal_frames[1:], duration=durations, loop=0,
                       optimize=False, disposal=1, transparency=255)
    poster = images[-1].resize((POSTER_W, round(VIEW[1] * POSTER_W / VIEW[0])), Image.Resampling.LANCZOS)
    poster.save(out / f"{sim_id}.png", optimize=True)
    secs = sum(durations) / 1000
    return f"{gif.relative_to(ROOT) if gif.is_relative_to(ROOT) else gif}: {len(pal_frames)} frames, " \
           f"{secs:.0f} s, {gif.stat().st_size // 1024} KB"


async def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("ids", nargs="*", help="sim ids (default: all ready sims in assets/sims.js)")
    ap.add_argument("--out", default=str(ROOT / "sims"), help="output folder (default: sims/)")
    ap.add_argument("--jobs", type=int, default=3, help="sims recorded at the same time (default: 3)")
    args = ap.parse_args()
    out = pathlib.Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)

    async with async_playwright() as pw:
        try:
            browser = await pw.chromium.launch()
        except Exception:
            browser = await pw.chromium.launch(channel="chrome")
        page = await browser.new_page()
        await page.goto((ROOT / "index.html").as_uri())
        ready = await page.evaluate("Sim.registry().filter(s => s.status === 'ready').map(s => s.id)")
        await page.close()
        ids = args.ids or ready
        unknown = [i for i in ids if i not in ready]
        if unknown:
            print(f"not ready or unknown: {', '.join(unknown)}", file=sys.stderr)
            return 1

        gate = asyncio.Semaphore(args.jobs)
        failed = []

        async def one(sim_id):
            async with gate:
                try:
                    print(await record(browser, sim_id, out), flush=True)
                except Exception as e:  # report every sim, then fail
                    failed.append(sim_id)
                    print(f"{sim_id}: FAILED: {e}", file=sys.stderr, flush=True)

        await asyncio.gather(*(one(i) for i in ids))
        await browser.close()
    if failed:
        print(f"failed: {', '.join(failed)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
