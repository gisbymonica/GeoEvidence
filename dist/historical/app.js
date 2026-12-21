"use strict";
const get = id => document.getElementById(id);
function loadModules(ids) {
  return new Promise((resolve, reject) => {
    if (typeof require !== "function") return reject(Error("ArcGIS SDK did not load"));
    require(ids, (...modules) => resolve(modules), reject);
  });
}
async function start() {
  const response = await fetch("data/result.json");
  if (!response.ok) throw Error("Result manifest unavailable");
  const data = await response.json();
  const [Map, MapView, MediaLayer, ImageElement, ExtentAndRotationGeoreference, Extent, GeoJSONLayer] =
    await loadModules(["esri/Map", "esri/views/MapView", "esri/layers/MediaLayer", "esri/layers/support/ImageElement",
      "esri/layers/support/ExtentAndRotationGeoreference", "esri/geometry/Extent", "esri/layers/GeoJSONLayer"]);
  const [xmin,ymin,xmax,ymax] = data.web_mercator_extent;
  const spatialReference = {wkid: 3857};
  const extent = new Extent({xmin,ymin,xmax,ymax,spatialReference});
  const media = (image, visible) => new MediaLayer({visible, source:[new ImageElement({
    image: new URL("data/"+image, window.location.href).href,
    georeference: new ExtentAndRotationGeoreference({extent})
  })]});
  const before = media("before.jpg",true);
  const after = media("after.jpg",false);
  const change = media("change.png",false);
  const flood = new GeoJSONLayer({visible:false, url:new URL("data/flood.geojson",window.location.href).href,
    title:"Copernicus EMSR773 flood delineation", renderer:{type:"simple",symbol:{type:"simple-fill",
      color:[32,222,242,0.07], outline:{color:[89,244,248,1],width:1.6}}}});
  const world = new Map({layers:[before,after,change,flood]});
  const view = new MapView({map:world,container:"map",spatialReference,extent, constraints:{rotationEnabled:false,snapToZoom:false},
    background:{color:[11,29,48,1]},padding:{right:innerWidth>650?290:0}});
  await view.when();
  await Promise.all([before.load(),after.load(),change.load(),flood.load()]);
  function date(which) {
    before.visible = which === "before";
    after.visible = !before.visible;
    get("before").setAttribute("aria-pressed", String(before.visible));
    get("after").setAttribute("aria-pressed", String(after.visible));
    get("layer-label").textContent = "SENTINEL-2 · "+(before.visible ? "26 OCT 2024" : "10 NOV 2024");
  }
  function report(open) {
    get("report").hidden = !open;
    get("details").setAttribute("aria-expanded",String(open));
    if(open) get("close-report").focus();
  }
  date("before");
  get("before").onclick = () => date("before");
  get("after").onclick = () => date("after");
  get("change").onchange = e => { change.visible=e.target.checked; };
  get("flood").onchange = e => { flood.visible=e.target.checked; };
  get("details").onclick = () => report(get("report").hidden);
  get("close-report").onclick = () => { report(false); get("details").focus(); };
  get("collapse").onclick = () => {
    const panel=get("panel");
    panel.hidden=!panel.hidden;
    get("collapse").setAttribute("aria-expanded",String(!panel.hidden));
    get("collapse").querySelector("span").textContent=panel.hidden?"＋":"−";
  };
  const {quality,measurement} = data.result.data;
  const stats = [["Comparable in both scenes",(100*quality.observable_fraction).toFixed(1)+"%"],
    ["Above the change threshold",measurement.changed_area_km2.toFixed(2)+" km²"],
    ["Normalized threshold",measurement.threshold.toFixed(2)]];
  const row=document.createElement("div"); row.className="metricrow";
  stats.forEach(([name,value]) => {
    const cell=document.createElement("div");
    const v=document.createElement("strong"); v.textContent=value;
    const k=document.createElement("span"); k.textContent=name;
    cell.append(v,k);row.append(cell);
  });
  get("metrics").append(row);
  [["Before source",data.sources.before.item],["After source",data.sources.after.item],
    ["Copernicus EMSR773","https://mapping.emergency.copernicus.eu/activations/EMSR773/"],
    ["Analysis manifest","data/result.json"]].forEach(([name,link]) => {
    const a=document.createElement("a"); a.href=link;a.textContent=name;a.target="_blank";a.rel="noopener";get("source-links").append(a);
  });
  get("status").textContent="GeoNeMo CPU result · Precomputed evidence";
  document.documentElement.dataset.ready="true";
}
start().catch(error => {
  get("status").textContent="Could not load the evidence or ArcGIS map.";
  console.error(error);
});

