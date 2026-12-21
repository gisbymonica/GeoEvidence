"use strict";
const $ = id => document.getElementById(id);
const noaa = "https://maps.water.noaa.gov/server/rest/services/nwm/mrf_nbm_5day_max_inundation_extent/FeatureServer/0";
const example = [-75.30, 38.25, -75.23, 38.32];
const cap = 300;
let bbox = [...example], first = null, draw = false, catalogEnabled = false, runId = 0;
const map = L.map("map", {preferCanvas: true});
L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{z}/{y}/{x}", {
  maxZoom:19, attribution:'Esri, HERE, Garmin, USGS &amp; contributors'
}).addTo(map);
const floodLayer = L.geoJSON(null, {style:{color:"#174b8a",weight:1.8,fillOpacity:.4}}).addTo(map);
const sceneLayer = L.geoJSON(null, {style:{color:"#087b9c",weight:2,fillOpacity:.08,dashArray:"6 6"}}).addTo(map);
const bounds = b => [[b[1],b[0]],[b[3],b[2]]];
const frame = L.rectangle(bounds(bbox), {color:"#163255",weight:2,dashArray:"4 5",fill:false,interactive:false}).addTo(map);
const marker = L.circleMarker([0,0], {radius:5,color:"#163255",interactive:false});
function select(b, zoom=false){
  bbox = b.map(n => Number(n.toFixed(6)));
  frame.setBounds(bounds(bbox));
  $("bounds").textContent = "Bounds (W, S, E, N): " + bbox.map(n=>n.toFixed(3)).join(", ");
  if(zoom) map.fitBounds(bounds(bbox), {padding:[23,23]});
}
function drawing(on){
  draw=on; first=null; marker.remove();
  $("draw").setAttribute("aria-pressed",String(on));
  $("draw").textContent=on?"Cancel drawing":"Draw area";
  map.getContainer().classList.toggle("crosshair",on);
  $("hint").textContent=on?"Tap the first corner on the map.":"Use the Maryland example or tap two opposite corners to draw your own area.";
}
$("draw").onclick=()=>drawing(!draw);
$("reset").onclick=()=>{drawing(false); select(example,true); invalidate(); };
map.on("click",e=>{
  if(!draw)return;
  const {lat,lng}=e.latlng;
  if(!first){first=[lng,lat]; marker.setLatLng(e.latlng).addTo(map); $("hint").textContent="Now tap the opposite corner.";return;}
  const b=[Math.min(lng,first[0]),Math.min(lat,first[1]),Math.max(lng,first[0]),Math.max(lat,first[1])];
  if(b[2]-b[0]<.0002 || b[3]-b[1]<.0002 || b[2]-b[0]>1 || b[3]-b[1]>1 || b[0]<-180 || b[2]>180 || b[1]<-90 || b[3]>90){
    $("hint").textContent="Choose two distinct corners within a 1° × 1° area."; return;
  }
  select(b); drawing(false); invalidate();
});
function invalidate(){
  ++runId; $("run").disabled=false;
  floodLayer.clearLayers(); sceneLayer.clearLayers(); $("scenes").replaceChildren();
  $("flood-status").textContent="Selection changed. Run a new query.";
  $("catalog-status").textContent=catalogEnabled?"Run a query for the selected area and dates.":"The hosted preview has no persistent GeoNeMo runtime. Use the local build for live catalog search.";
}
for(const k of ["start","end"]) $(k).addEventListener("change",invalidate);
select(example,true);
const local = ["127.0.0.1","localhost","[::1]"].includes(location.hostname);
const config = local ? fetch("./api/config", {cache:"no-store"}).then(r=>r.json()).catch(()=>({})) : Promise.resolve({});
config.then(c=>{
  catalogEnabled=c.catalogEnabled===true;
  $("mode").textContent=catalogEnabled?"Local mode · NOAA and GeoNeMo queried on demand":"Hosted mode · NOAA live; GeoNeMo available in the local build";
  if(!catalogEnabled) $("catalog-status").textContent="The hosted preview has no persistent GeoNeMo runtime. Use the local build for live catalog search.";
  for(const field of ["start","end"]) $(field).disabled=!catalogEnabled;
});
function fetched(){return new Date().toISOString().replace("T"," ").slice(0,19)+" UTC";}
function el(tag,text){const e=document.createElement(tag); e.textContent=text; return e;}
function safeLink(value) {
  try {const u=new URL(value); return u.protocol==="https:" && u.hostname==="earth-search.aws.element84.com" ? u.href : null;}
  catch{return null;}
}
async function runFlood(b,id){
  const query = new URLSearchParams({
    f:"geojson",where:"1=1",geometryType:"esriGeometryEnvelope",geometry:b.join(","),
    inSR:"4326",outSR:"4326",spatialRel:"esriSpatialRelIntersects",
    outFields:"feature_id,reference_time,update_time",resultRecordCount:String(cap),maxAllowableOffset:"0.00007"
  });
  const r=await fetch(noaa+"/query?"+query,{signal:AbortSignal.timeout(30000)});
  const data=await r.json();
  if(!r.ok||data.error||!Array.isArray(data.features)) throw Error("ArcGIS did not return a feature collection.");
  if(id!==runId)return;
  floodLayer.addData(data);
  const n=data.features.length;
  const dates=[...new Set(data.features.map(f=>f.properties?.update_time).filter(Boolean))].sort();
  const refs=[...new Set(data.features.map(f=>f.properties?.reference_time).filter(Boolean))].sort();
  const summary=n?(`${n}${n>=cap || data.exceededTransferLimit?"+":""} forecast features. `+
    (refs.length?`Model run: ${refs.at(-1)} UTC. `:"")+(dates.length?`Source updated: ${dates.at(-1)}. `:"")):"No forecast polygons returned for this area. ";
  $("flood-status").textContent=summary+"Fetched "+fetched()+".";
}
async function runCatalog(b,start,end,id){
  if(!catalogEnabled)return;
  const r=await fetch("./api/catalog",{method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify({bbox:b,start,end}),signal:AbortSignal.timeout(30000)});
  const data=await r.json();
  if(!r.ok || !Array.isArray(data.items)) throw Error(data.error||"Catalog response was not usable.");
  if(id!==runId)return;
  $("catalog-status").textContent=(data.items.length?`${data.items.length}${data.items.length===data.limit?"+":""} matching scenes in the indexed collection.`:"No indexed scenes for this area and date range.")+" Fetched "+fetched()+".";
  for(const hit of data.items){
    const item=el("li",""), meta=hit.metadata||{}, geometry=hit.geometry;
    const b=el("button",hit.id); b.type="button";
    b.disabled=!geometry;
    b.onclick=()=>{sceneLayer.clearLayers(); sceneLayer.addData({type:"Feature",geometry,properties:{}}); map.fitBounds(sceneLayer.getBounds(),{padding:[22,22]});};
    const acquired=hit.acquired_at || meta.acquired_start || "Acquisition date unavailable";
    item.append(b,el("span",acquired+(typeof meta.cloud_cover==="number"?` · ${meta.cloud_cover.toFixed(1)}% cloud cover`:"")));
    const href=safeLink(meta.source_item);
    if(href){const a=el("a","Source scene metadata");a.href=href;a.target="_blank";a.rel="noopener noreferrer";item.append(a);}
    $("scenes").append(item);
  }
}
$("run").onclick=async()=>{
  await config; 
  const start=$("start").value, end=$("end").value;
  if(catalogEnabled&&(!start||!end||start>end)){ $("catalog-status").textContent="Enter a valid imagery date range."; return; }
  const id=++runId, b=[...bbox];
  $("run").disabled=true; floodLayer.clearLayers(); sceneLayer.clearLayers(); $("scenes").replaceChildren();
  $("flood-status").textContent="Querying NOAA…";
  if(catalogEnabled) $("catalog-status").textContent="Searching GeoNeMo…";
  await Promise.all([
    runFlood(b,id).catch(()=>{if(id===runId)$("flood-status").textContent="NOAA did not respond successfully. Retry, or open the source layer directly.";}),
    runCatalog(b,start,end,id).catch(e=>{if(id===runId)$("catalog-status").textContent=e.message||"GeoNeMo did not respond.";})
  ]);
  if(id===runId) $("run").disabled=false;
};
