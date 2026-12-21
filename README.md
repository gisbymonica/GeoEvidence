# Geo Evidence Explorer

A read-only flood evidence prototype. Draw a rectangular area or use the Maryland
example. One query retrieves experimental five-day forecast polygons from NOAA's
public ArcGIS FeatureServer and searches an indexed Sentinel-2 L2A collection with
the NVIDIA GeoNeMo REST API. In the result list, select a scene to outline its full
footprint. GeoNeMo is doing real spatial and date filtering on metadata; the app
is not detecting flooding from imagery.

The redesigned workbench uses a single command bar, a map beside a source evidence rail, and an Esri World Topographic basemap. No ArcGIS API key is required for this read-only demo.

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
