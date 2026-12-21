# Geo Evidence Explorer

A read-only flood evidence prototype. Draw a rectangular area or use the Maryland
example. One query retrieves experimental five-day forecast polygons from NOAA's
public ArcGIS FeatureServer and searches an indexed Sentinel-2 L2A collection with
the NVIDIA GeoNeMo REST API. In the result list, select a scene to outline its full
footprint. GeoNeMo is doing real spatial and date filtering on metadata; the app
is not detecting flooding from imagery.

The redesigned workbench uses a single command bar, a map beside a source evidence rail, and an Esri World Topographic basemap. No ArcGIS API key is required for this read-only demo.

## Historical case: observed surface change in Valencia

The ArcGIS Maps SDK viewer compares Sentinel-2 L2A imagery from **26 October 2024**
and **10 November 2024**, before and after the 29 October Valencia flood. The
second image shows the aftermath, not peak inundation.

```sh
python -m http.server 8765 --bind 127.0.0.1 --directory dist
```

Open **http://127.0.0.1:8765/historical/**. Switch dates and toggle the magenta
GeoNeMo change mask and the independently mapped cyan Copernicus outline.
The viewer loads precomputed evidence and needs internet access for the ArcGIS
SDK, but does not need an API key, a GeoNeMo server, a GPU, or a model endpoint.
The two overlays answer different questions and are not expected to coincide.

### Reproduce the analysis

With Python 3.12, install the historical case dependencies and run:

```sh
python -m pip install -r integration/requirements-change.txt
python integration/valencia_change.py
```

The script fetches the two exact Earth Search STAC records and reads the bounded
true-color visual asset and scene classification layer. It compares display RGB, not calibrated reflectance. It excludes pixels not identified as
vegetation, bare ground, or water in each date's classification. It stages the
two georeferenced RGB crops, invokes the pinned NVIDIA GeoNeMo
[Change Analysis skill](https://nvidia.github.io/GeoNeMo/_parts/skills/geonemo-change-analysis/references/examples.html),
verifies the evidence checksums and changed-pixel count, and reprojects the
measured mask for display. The status, bounds, source IDs, native-scene validity,
common coverage, threshold, and output area are recorded in
[`result.json`](dist/historical/data/result.json). A qualifying region is
needed for detected status; reported thresholded area includes all qualifying
pixels, including individual pixels outside the largest regions.

This demonstrates optical surface change, not flood classification, causation,
a peak flood boundary, or a model accuracy evaluation. No vision model was run.
The NOAA forecast workflow remains separate.

- Contains modified Copernicus Sentinel data 2024, accessed through
  [Element 84 Earth Search](https://github.com/Element84/earth-search).
- Copernicus Emergency Management Service (© 2024 European Union),
  [EMSR773](https://mapping.emergency.copernicus.eu/activations/EMSR773/),
  AOI01 first delineation, observed-event polygons clipped and simplified for display.

## Run both sources locally

With Docker and Compose v2 installed and running, extract this folder and run:

```sh
docker compose -f integration/compose.yaml up --build
```

Once the terminal prints `Explorer: http://127.0.0.1:8765`, open that URL on the
same computer and click **Query sources**. Stop with Ctrl+C; named volumes persist.
The stack seeds real public imagery reasonably close to the example area, and
runs entirely on CPU. First build needs internet access and may take several
minutes. If the PostGIS image has no variant for your architecture, select an
amd64-capable Docker environment or use the upstream stack below.
Do not expose this development stack publicly: the toolkit authentication is
disabled and only the browser-facing gateway is mapped to a loopback host port.

Alternatively, run NVIDIA's [documented local development stack](https://nvidia.github.io/GeoNeMo/deploy/local-stack.html)
and run the following from the root of this folder with Python 3.12:

```sh
python integration/seed.py
python integration/serve.py
```

The default toolkit endpoint is `http://127.0.0.1:8101`. To use a different developer
toolkit, set `GEONEMO_URL` and, if needed, `GEONEMO_TOKEN` in the local environment.
Use an approved credential that can ingest and read for seeding and a read-only
credential for the browser-facing bridge. Never embed credentials in browser code.

## Data behavior and limits

- The Site version is static: it queries NOAA on demand but cannot run PostgreSQL
  or the native GeoNeMo toolkit. The packaged local mode queries both services.
- The initial collection is a deliberately small batch of genuine public
  [Sentinel-2 scenes](https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a).
  The app searches only those records, not the entire archive. To add another
  batch, run `python integration/seed.py --help` or use
  `docker compose -f integration/compose.yaml exec explorer python integration/seed.py --help`.
  The NOAA forecast is independent of the imagery date filter.
- Open the NOAA result panel for model run, source update and fetch timestamps.
  No polygons does not imply safety; coverage is limited and forecast-dependent.
  NOAA returns features that intersect the area, which may extend beyond it. The
  request simplifies geometry for display and limits the response to 300 features.
- The footprint is not a flood observation. The app indexes metadata and links to
  source scenes, without downloading or running inference on rasters. It is not
  intended for emergency decisions.

## Verification scope

The cloud smoke test ran the pinned native GeoNeMo REST server on PostgreSQL/PostGIS
and exercised the explorer's catalog bridge, positive and negative area/date
queries, and NOAA's real ArcGIS request. The Compose launcher packages the same
components but was not run in that cloud computer, which did not have Docker.
