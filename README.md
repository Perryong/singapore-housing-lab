# BTOlab: Singapore BTO sun study

Pick a unit in an HDB BTO project and see how much direct sun reaches its windows, hour by hour and for any date. The
3D model is built from HDB's own site plan, with the real neighbouring blocks, schools, malls and MRT stations around
it, plus nearby resale prices and a machine-learning estimate of what the unit would resell for.

**Live:** https://singapore-housing-lab.vercel.app · 29 projects (every BTO launched from Oct 2025 to Nov 2026 except
Redhill Peaks II, all traced from HDB's site plans; the Nov 2026 floor plans wait for HDB's sales brochures)

![Sun moving across Kim Keat Crest from 7 am to 7 pm](docs/demo.gif)

## Recent changes

**BTO Build.** The **Build** button opens `/web/build.html?p=<id>`, an assembly drawing that builds the project unit
by unit in 25 seconds: site, void deck, floors rising in parallel, roof, paint by flat type, and a section cut. Every
number on it is real (blocks, levels, stacks, flat types, floor areas); the order is illustrative. **Record** captures
the tab and downloads an MP4 or WebM of one run, for posting.

![BTO Build: Kim Keat Crest half built, with the build sequence, active unit and floors per block](docs/mockups/bto-build-real-10.jpg)

**Future BTO map.** [`/web/future.html`](https://singapore-housing-lab.vercel.app/web/future.html) marks land that could
become BTO in the next 5 to 10 years. It scores vacant residential, White and Reserve parcels in URA's Master Plan 2025
on five visible reasons: an announced growth area, rezoning since 2019, a nearby MRT station (open or planned), nearby
HDB blocks, and plot ratio. The same rules, run on the 2019 plan, are checked against the HDB sites that came after;
they edge out MRT distance alone on a small sample (see [Limits](#limits)).
See [Refresh the future BTO map](#refresh-the-future-bto-map).

![Future BTO map: candidate parcels shaded by likelihood, with a card listing a parcel's reasons](docs/mockups/future-bto-real-desktop.jpg)

**Resale nearby turns off again.** Click "Resale nearby" a second time, or "Back to BTO", to return to the BTO view. The
camera goes back to where it was. Upcoming projects, where this is the only mode button, now have a way back too.

| Resale nearby on | Back to the BTO view |
|---|---|
| ![Resale nearby on, with the Back to BTO button and nearby blocks coloured by price](docs/screenshots/resale-on.jpg) | ![Back on the BTO view, with the camera returned to the project](docs/screenshots/resale-off.jpg) |

**Closed projects.** A project HDB has closed gets a "Closed" tag and stays browsable
(see [Mark a project closed](#mark-a-project-closed)). The picture is a test: no project is marked closed yet.

![A project card in the picker with a grey Closed tag, from a test](docs/screenshots/closed-tag.jpg)

**Weekly data.** `.github/workflows/refresh-resale.yml` refreshes resale data every Friday at 8 am Singapore time and
commits to `main` once the tests pass. The first Friday of each month also retrains the value model, so the estimates
change monthly.

## Results

- **Resale value model:** 3.0% median error on 11,878 unseen recent sales. That is 3× more accurate than the town
  median price (9.2%) and 2× more accurate than a linear model (6.5%). The error holds at 2.9–3.7% across a 3-year
  backtest. Its price range is calibrated with split conformal prediction to hold 80.5% of unseen sales (target 80%).
  See [docs/model](docs/model/README.md).
- **3D in the browser:** 120 fps with up to about 300 extruded surrounding buildings, and about 1 MB downloaded per project.
  A size budget is enforced in CI. Lighthouse: Performance 95 on desktop and 84 on mobile, and 100 for Accessibility,
  Best Practices and SEO. See [docs/performance.md](docs/performance.md).
- **Accuracy of the sun model:** sunrise, solar noon and sunset are within 2 minutes of the US Naval Observatory, and
  moonrise and moonset within 5 minutes (`test/sky_test.mjs`).

## How it works

```mermaid
flowchart LR
  subgraph Offline["Offline pipeline (Python, Blender)"]
    A[HDB site plan PDF] -->|OpenCV: scale bar, colour regions, OCR| B[trace.json: blocks, stacks, flat types]
    B --> C[project.json]
    D[data.gov.sg: HDB footprints, property info] -->|register to the plan| C
    E[OpenStreetMap / OneMap: malls, MRT, schools] --> C
    T[LTA DataMall: bus stops, routes, frequencies] -->|transit graph, door-to-hub search| C
    B -->|headless Blender| F[model.glb]
    G[HDB brochure floor plans] -->|OpenCV + Blender| H[plans3d/*.glb]
    I[data.gov.sg: 240k resale sales] -->|scikit-learn gradient boosting| J[value estimates]
    J --> C
  end
  subgraph Browser["Browser (no build step)"]
    C --> K[app.js: state and events]
    F --> L[three.js scene]
    K --> L
    K --> M[panel HTML: pure, unit-tested modules]
    N[sun.js / moon.js: NOAA and Meeus maths] --> K
  end
```

- **Sun and shade:** for each window the app computes the sun's position (NOAA equations, Singapore time). It then
  casts a ray towards the sun against the project's own blocks (as boxes) and the footprints of the neighbouring HDB
  blocks. A window counts as sunlit only when it faces the sun and nothing blocks the ray.
  Schools, community clubs, libraries, hawker centres, hospitals and polyclinics near the site also block sun. The outer ring of
  surrounding HDB blocks is shown for context but not used for shading.
- **Static site:** plain ES modules and an import map, hosted on Vercel. Each project is one JSON file plus one GLB.

## Key decisions

| Decision | Why |
|---|---|
| Split train and test by time, not at random | The model prices the future from the past. A random split leaks each block's own recent sales and flatters the error. |
| Compare with town-median and linear baselines | A model error means little without a simple baseline beside it. |
| Never place a block at a guessed location | Unlinked blocks are dropped rather than drawn wrong; a wrong shadow is worse than none. |
| Bake the models in Blender offline | The browser downloads a small, ready-made GLB instead of building geometry at load time. |
| Merge the surroundings into one mesh per kind | About 300 extra buildings cost 3 draw calls, so the frame rate stays at 120 fps. |
| Don't publish HDB brochures and site plans | Copyright: the app links to HDB's own pages, and only the floor-plan crops are published. |

## Tests

18 test scripts run in CI on every push (`npm test`, the same command locally). The parts that need HDB's brochures,
site plans or large data.gov.sg files print "skipped" in CI and only run on a machine that has them:
- sun and moon times against the US Naval Observatory;
- the side-panel HTML renderers on a real project;
- the resale model's quality bars;
- per-project download budgets;
- the site-plan tracer and the floor-plan and surroundings extractors;
- the app in a real browser (Playwright): it loads, and a unit can be picked again after clearing the selection;
- that the project catalogue is up to date.

## Development

```
projects/index.json          catalogue (node tools/make_index.js)
projects/<id>/project.json   site, plan scale/north, blocks, stacks, unit types, neighbouring blocks
projects/<id>/trace.json     what was read off HDB's site plan (BTOs)
projects/<id>/siteplan.jpg   site plan laid on the ground
projects/<id>/model.glb      generated — do not edit (node tools/build.js projects/<id>)
web/                         the app (no build step): open /web/ or /web/?p=<id>
blender/build_model.py       layout.json -> study model GLB (unit bodies carry a _UNIT attribute for colouring)
tools/                       derive, build, trace_siteplan, find_scalebar, grid_tiles, fetch_context,
                             make_bto_project, make_upcoming, make_index
api/chat.py                  the chat widget's endpoint (web/chat.js): checks, daily limits, streams the answer.
                             PYTHONPATH=. python3 api/chat.py serves it with the site on localhost:8781
chat/                        chatbot tools and agent (#26); pip install -r requirements.txt; python3 -m chat.graph "question" [project-slug]
                             python3 -m chat.eval scores it on chat/eval.json (calls DeepSeek, not run in CI)
reference/hdb/policy/        HDB rules saved by hand for the chatbot: "# title", "Source: <link>", then the text
supabase/schema.sql          the chatbot's tables and keyword search; fill them with node tools/supabase_seed.mjs
test/sun.test.js             ported logic must reproduce the original Thomson Reserve table (kept out of the catalogue)
```

## Run

```
python3 -m http.server 8781          # then open http://localhost:8781/web/
npm test
```

## Add a launched BTO

1. Put HDB's site plan in `reference/hdb/siteplans/<slug>.jpg` and an entry in `reference/hdb/launched.json`.
2. `python3 tools/find_scalebar.py <plan> x0 y0 x1 y1` → scale bar ends; write `projects/<slug>/trace.json`
   (planBox, scale, legend swatch points per flat type).
3. `python3 tools/trace_siteplan.py projects/<slug> --regions` → `regions.png`; name each stack by region id
   (`"r12"`, or `"r12.a"`/`"r12.b"` for the left/right half of a shared region) or a full-image point; add
   `types` overrides where colour matching is ambiguous. Run without `--regions` and check `trace-debug.png` and
   the flat-type counts against HDB's block table.
4. `python3 tools/make_bto_project.py <slug>` (approximate georeference + neighbouring HDB blocks from data.gov.sg/OneMap).
5. Align the neighbours to the plan: `python3 tools/register_context.py projects/<slug> --apply` fits the footprints onto
   the existing blocks drawn on the sheet (accepted only when ≥65% of on-sheet edges land on drawn outlines). If it
   can't, pin with printed block numbers — `python3 tools/anchor_fit.py projects/<slug> 269:298,964 266:329,1436`
   (block : plan pixel of its label) — then `register_context.py --range 25 --apply`. Check with
   `python3 tools/overlay_context.py projects/<slug> out.png`; `python3 tools/drop_overlaps.py projects/<slug>` removes
   demolished blocks under the new towers.
6. Amenities: `python3 tools/trace_facilities.py projects/<slug>` reads the numbered estate facilities off the site plan
   (legend + markers, OCR); `python3 tools/fetch_amenities.py projects/<slug>` adds nearby MRT/LRT, bus stops,
   schools, preschools, hawker centres, supermarkets, clinics, parks, libraries and CCs from
   `reference/amenities/all.json` (built by `python3 tools/build_amenities.py` from data.gov.sg + OneMap).
7. Commute: `python3 tools/fetch_transit.py` caches LTA DataMall bus data in `reference/transit/` from the weekly
   [sg-bus-data](https://github.com/Perryong/sg-bus-data) files (no LTA key needed; `--lta` fetches straight from DataMall
   instead, with a free [DataMall key](https://datamall.lta.gov.sg/content/datamall/en/request-for-api.html) as `LTA_KEY=...`
   in a git-ignored `.env`) and ~45 MB of OSM bus/rail route relations from Overpass (`--osm` refreshes only those; `--from-local DIR` works offline: it builds from a local copy of sg-bus-data's `data/` and skips OSM), then
   `python3 tools/build_commute.py projects/*/` writes `projects/<slug>/transit.json` and `web/rail.json` from both.
   Live arrivals for the selected stop come from the separate `sg-bus-api` API (github.com/Perryong/sg-bus-api) (LTA BusArrival), polled every
   30 s, from https://sg-bus-api.vercel.app (`PROD_API` in `web/live.js`); locally, run that API on `:8010` to see live minutes.
8. `node tools/build.js projects/<slug>`, `node tools/make_index.js`.
9. Detailed surroundings (optional): `python3 tools/build_osm3d.py projects/<slug>` writes `projects/<slug>/osm3d.glb`,
   which has OSM2World roads, non-HDB buildings and roofs within 600 m, and adds `"osm3d"` to `project.json` so the
   page draws the GLB instead of its own grey boxes there. It needs Java 17+ (`brew install openjdk`), Blender, and the
   OSM2World **latest** build (`OSM2World-latest-bin.zip` from osm2world.org/download, unpacked at
   `tools/osm2world/latest/`, git-ignored; release 0.4.0 writes files 100× larger). HDB blocks and coloured amenity
   buildings are taken out of the OSM data first, so they are never drawn twice. Ground areas are dropped, because
   OneMap already shows them.

## Refresh the future BTO map

1. `python3 tools/fetch_landuse.py` downloads URA's land-use and rail-station layers (2025 and 2019), OSM building
   outlines and the locations of HDB blocks completed since 2020 into `reference/ura/` (git-ignored; the OneMap lookups
   take about half an hour the first time and resume if stopped).
2. Edit `reference/ura/growth-areas.json` when URA or HDB announces a housing area: centre, radius, homes, the year it
   was announced, the first BTO launch year (or `null`) and a source link. Update `reviewed`; the pipeline warns after 90 days.
3. `python3 tools/predict_future.py` writes `web/future.json` and prints the backtest. `test/future_backtest_test.py`
   checks the backtest still beats the baselines (skipped without the caches).

## Search pages

`node tools/build_seo.js` writes `bto/<slug>/index.html`, `bto/index.html`, `sitemap.xml` and `robots.txt` from the
catalogue. Run it after `make_index.js`. CI fails if the committed pages are out of date, and the Friday refresh rebuilds them.

## Mark a project closed

HDB's portal refuses automated requests, so this is a manual step. In `reference/hdb/listing-status.json`, add the
project and update `reviewed` to today. `node tools/make_index.js` applies it, and the Friday refresh does too.
The project stays browsable with a "Closed" tag. `make_index` warns once `reviewed` is over 60 days old.

```json
{ "reviewed": "2026-11-06",
  "projects": { "<slug>": { "availability": "closed", "since": "2026-11-06", "source": "<where HDB said so>" } } }
```

Projects live outside `~/Documents`: macOS revokes access when Blender is launched on files there.

## Limits

- BTO Build: the build order (all blocks rising floor by floor together) is illustrative, not HDB's construction
  programme. Record needs the browser to let the page capture its own tab (Chrome asks once per recording).
- Future BTO map: zoning doesn't say public or private, so a high score means "housing land with BTO-like signs", not
  an HDB plan. It only looks at vacant land: BTOs on redeveloped school or estate land (most of the 2025–26 projects)
  are not predicted. Building cover uses OSM bounding boxes. The backtest is small: on the 2019 plan, 6 of 81 later
  HDB sites (blocks finished 2025–26 and our BTO projects) fell in the top 10% of parcels, against 5 for MRT distance
  alone and about 2 at random. Parcels URA amended after 2019 are left out of that run.
- Shading is tested against simple boxes (as in the original), not the balcony detail in the GLB.
- Stepped blocks are modelled at their tallest height; HDB's plans don't say which stacks step down.
- Neighbouring blocks are fitted to the plan where the sheet draws them; greenfield sheets (e.g. Sembawang, Mount
  Pleasant) show none, so those sites keep their address/pin placement (typically within ~20 m).
- Base map: OneMap Grey tiles © Singapore Land Authority, loaded live around each site.
- Weather: NEA real-time readings and rain radar via data.gov.sg (Open Data Licence). Between stations the map's values are estimates, and wind and rain on a block are estimates from straight-line rays, not airflow or a wind-tunnel test.
- Transit: LTA DataMall bus stops, routes and frequencies (Singapore Open Data Licence). Commute times are a
  weekday-08:00 estimate from timetables and frequencies, not live data.
- Bus route shapes and MRT lines © OpenStreetMap contributors (ODbL), via Overpass; a service whose OSM route strays
  over 300 m from one of its stops is drawn stop to stop instead.
- Amenity distances are straight-line from the site centre, not walking routes; facility numbers are OCR'd from the
  site plan and can occasionally be misread.

## Data not in this repo
HDB's site plans, sales brochures and launch annexes are not committed. After cloning, re-create them locally:
download site plans (`reference/hdb/launched.json` lists the projects), then run `tools/trace_siteplan.py` (writes
`siteplan.jpg`). Until then the app runs without the site-plan overlay. Open data (HDB buildings / property
information, amenity layers, resale prices) is re-downloaded from data.gov.sg by the tools.

Each stack's floor-plan crop (`projects/<id>/layouts/`, cut from HDB's sales brochure by `tools/extract_layouts.py`)
is committed so the deployed site can show it; the unit card also links to the page in HDB's own published brochure
(`project.json["brochure"]`, assets.hdb.gov.sg). Floor plans © Housing & Development Board.
