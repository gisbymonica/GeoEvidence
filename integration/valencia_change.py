"""Rebuild the fixed Valencia evidence case with NVIDIA's upstream CPU skill."""
import argparse
import hashlib
import json
import subprocess
import shutil
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

import numpy as np
from PIL import Image
import rasterio as rio
from rasterio.enums import Resampling
from rasterio.transform import from_bounds
from rasterio.warp import reproject, transform_bounds

ROOT = Path(__file__).resolve().parents[1]
STAC = "https://earth-search.aws.element84.com/v1"
EMS = "https://rapidmapping.emergency.copernicus.eu/backend/dashboard-api/public-activations/?code=EMSR773"
BOUNDS = (-0.48, 39.365, -0.32, 39.447)
DATES = ("2024-10-26", "2024-11-10")
CLEAR = (4, 5, 6)
ASSETS = ("visual", "scl")
COMMIT = "d7d7f93cc6d8f9fb28ed6e3d832c229bd32e9d81"
SKILL = "skills/skills/geonemo-change-analysis/scripts/analyze_change.py"
SCRIPT_HASH = "2405ff6e62a82245a14785a1cb5465967a2ba6cb"  # Git blob ID for upstream bytes

def request(url):
    with urlopen(Request(url, headers={"User-Agent":"GeoEvidenceExplorer/1.0"}), timeout=90) as response:
        return response.read()

def write_json(path, payload):
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

def source_url(asset):
    u = urlsplit(asset["href"])
    if u.scheme == "s3" and u.netloc == "sentinel-cogs" and u.path.startswith("/sentinel-s2-l2a-cogs/"):
        return "https://sentinel-cogs.s3.us-west-2.amazonaws.com" + u.path
    if u.scheme == "https" and u.hostname in {"sentinel-cogs.s3.us-west-2.amazonaws.com", "sentinel-cogs.s3.amazonaws.com"}:
        return asset["href"]
    raise ValueError("Unexpected Sentinel-2 asset host")

def scene(item_id, cache=None):
    snapshot = cache / "stac.json" if cache else None
    if snapshot and snapshot.is_file():
        return next(row for row in json.loads(snapshot.read_bytes())["features"] if row["id"] == item_id)
    return json.loads(request(f"{STAC}/collections/sentinel-2-l2a/items/{item_id}"))

def stage(item, path, grid, cache=None):
    crs, affine, width, height = grid
    def local_asset(name):
        filename = f'{item["id"]}-{name}.tif'
        supplied = cache / filename if cache else None
        if supplied and supplied.is_file():
            return supplied
        local = path.parent / filename
        # Download only the exact public HTTPS asset, then keep GDAL on local files.
        with urlopen(Request(source_url(item["assets"][name]),
                             headers={"User-Agent":"GeoEvidenceExplorer/1.0"}),timeout=120) as response:
            with local.open("wb") as out:
                shutil.copyfileobj(response,out,length=1024*1024)
        return local
    rgb=np.zeros((3,height,width),dtype="uint8")
    scl=np.zeros((height,width),dtype="uint8")
    with rio.open(local_asset("scl")) as src:
        reproject(rio.band(src,1),scl,dst_transform=affine,dst_crs=crs,dst_nodata=0,
                  resampling=Resampling.nearest)
    with rio.open(local_asset("visual")) as src:
        if src.count < 3:
            raise RuntimeError("Expected a three-band Sentinel-2 visual asset")
        reproject(rio.band(src,[1,2,3]),rgb,dst_transform=affine,dst_crs=crs,dst_nodata=0,
                  resampling=Resampling.bilinear)
    valid=np.isin(scl,CLEAR) & np.any(rgb>0,axis=0)
    # Reserve nodata outside the valid mask: zero in a single color band may be a valid value.
    nodata=65535
    with rio.open(path,"w",driver="GTiff",width=width,height=height,count=3,
                  dtype="uint16",nodata=nodata,crs=crs,transform=affine,compress="deflate") as dst:
        dst.write(np.where(valid,rgb.astype("uint16"),np.uint16(nodata)))
    return rgb,valid

def render(rgb, grid, display, path):
    crs, affine, _, _ = grid
    extent, out_affine, width, height = display
    target = np.zeros((3,height,width),dtype="uint8")
    reproject(rgb,target,src_transform=affine,src_crs=crs,dst_transform=out_affine,
              dst_crs="EPSG:3857",src_nodata=0,dst_nodata=0,resampling=Resampling.bilinear)
    pixels = target
    Image.fromarray(np.moveaxis(pixels,0,2)).save(path,quality=88,optimize=True)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skill-script",type=Path,help="Optional exact upstream analyze_change.py file.")
    parser.add_argument("--asset-cache",type=Path,help="Trusted copies of the exact STAC COGs, named ITEM-ASSET.tif.")
    parser.add_argument("--output",type=Path,default=ROOT/"dist"/"historical"/"data")
    args=parser.parse_args()
    output=args.output.resolve()
    output.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="geo-evidence-") as td:
        work=Path(td)
        script=work/"analyze_change.py"
        raw=args.skill_script.read_bytes() if args.skill_script else request(f"https://raw.githubusercontent.com/NVIDIA/GeoNeMo/{COMMIT}/{SKILL}")
        digest=hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()
        if digest != SCRIPT_HASH:
            raise RuntimeError("Upstream GeoNeMo script version or bytes do not match the pinned blob")
        script.write_bytes(raw)
        before=scene("S2A_30SYJ_20241026_0_L2A",args.asset_cache)
        after=scene("S2B_30SYJ_20241110_0_L2A",args.asset_cache)
        for item,date in zip((before,after),DATES):
            if item["properties"]["datetime"][:10]!=date:
                raise RuntimeError("Unexpected scene acquisition date")
        e=transform_bounds("EPSG:4326","EPSG:32630",*BOUNDS)
        width,height=(round((e[2]-e[0])/10),round((e[3]-e[1])/10))
        g=("EPSG:32630",from_bounds(*e,width,height),width,height)
        extent=transform_bounds("EPSG:32630","EPSG:3857",*e)
        dw,dh=1150,round(1150*(extent[3]-extent[1])/(extent[2]-extent[0]))
        d=(extent,from_bounds(*extent,dw,dh),dw,dh)
        manifest={"threshold":0.25,"minimum_region_pixels":9,"region_limit":12,"max_pixels":6_000_000}
        sources={}
        for side,item in (("before",before),("after",after)):
            fp=work/f"{side}.tif"
            print(side,item["id"],flush=True)
            rgb,valid=stage(item,fp,g,args.asset_cache)
            render(rgb,g,d,output/f"{side}.jpg")
            manifest[side]={"collection":"sentinel-2-l2a","record_id":item["id"],
                "asset_id":"derived-rgb-scl-masked", "media_contract_version":"2.0",
                "media_type":"image/tiff","media_role":"manifest","georeferencing_method":"affine_crs","file":fp.name}
            sources[side]={"id":item["id"],"datetime":item["properties"]["datetime"],
                "item":f"{STAC}/collections/sentinel-2-l2a/items/{item['id']}",
                "assets":{k:source_url(item["assets"][k]) for k in ASSETS},
                "clear_fraction_native_grid":float(valid.mean())}
        (work/"change-out").mkdir()
        cmd=[sys.executable,str(script),"analyze","--staging-dir",str(work),"--output-dir","change-out"]
        run=subprocess.run(cmd,input=json.dumps(manifest),text=True,capture_output=True)
        result=json.loads(run.stdout)
        if run.returncode or not result.get("ok") or result["status"]!="detected":
            raise RuntimeError(f"Unusable analysis: {result}; {run.stderr}")
        result_data=result["data"]
        evidence={x["kind"]:x for x in result_data["evidence"]}
        mask_entry=evidence["thresholded_change_mask"]
        mask_path=work/mask_entry["file"]
        for artifact in evidence.values():
            if hashlib.sha256((work/artifact["file"]).read_bytes()).hexdigest()!=artifact["sha256"]:
                raise RuntimeError("Upstream evidence checksum mismatch")
        with Image.open(mask_path) as im:
            mask=np.asarray(im)[:,:,3]
        if np.count_nonzero(mask)!=result_data["measurement"]["changed_pixels"]:
            raise RuntimeError("Changed-cell count differs from evidence mask")
        eq=transform_bounds("EPSG:4326","EPSG:6933",*result_data["analysis_bounds_wgs84"])
        ma=from_bounds(*eq,result_data["grid"]["width"],result_data["grid"]["height"])
        area=abs(ma.a*ma.e)
        if abs(area/result_data["grid"]["pixel_area_m2"]-1)>0.001:
            raise RuntimeError("Evidence georegistration area check failed")
        overlay=np.zeros((dh,dw),dtype="uint8")
        reproject(mask,overlay,src_transform=ma,src_crs="EPSG:6933",dst_transform=d[1],
                  dst_crs="EPSG:3857",resampling=Resampling.nearest)
        rgba=np.zeros((dh,dw,4),dtype="uint8")
        rgba[:,:,:3]=(233,53,153)
        rgba[:,:,3]=np.where(overlay>0,215,0)
        Image.fromarray(rgba).save(output/"change.png",optimize=True)
        ems=make_reference(output,extent,args.asset_cache)
        write_json(output/"result.json",{"result":result,"sources":sources,"web_mercator_extent":extent,
                   "requested_wgs84_bbox":BOUNDS,"copernicus_reference":ems,
                   "geonemo_commit":COMMIT,"skill_blob":SCRIPT_HASH,
                   "preprocessing":"One UTM 30N grid, Sentinel-2 TCI RGB display values (not calibrated reflectance), SCL classes 4/5/6 only. No vision model.",
                   "evidence_display":"change.png is a Web Mercator rendering of the upstream mask. Source hashes refer to the upstream temporary evidence, not the rendering."})
        print(json.dumps({"status":result["status"],"quality":result_data["quality"],"measurement":result_data["measurement"]}))

def make_reference(output, extent, cache=None):
    from shapely.geometry import shape, mapping
    from shapely import make_valid
    from rasterio.warp import transform_geom
    from shapely.geometry import box
    snap=cache / "ems.json" if cache else None
    data=json.loads(snap.read_bytes() if snap and snap.is_file() else request(EMS))
    act=next(x for x in data["results"] if x["code"]=="EMSR773")
    aoi=next(x for x in act["aois"] if x["number"]==1)
    product=next(x for x in aoi["products"] if x["type"]=="DEL" and x["monitoringNumber"]==0)
    url=product["downloadPath"]
    if urlsplit(url).hostname!="rapidmapping.emergency.copernicus.eu":
        raise RuntimeError("Unexpected Copernicus download host")
    service=next(x["json"] for x in product["layers"] if "observedEventA" in x["name"])
    if not service.startswith("https://rapidmapping-viewer.s3.eu-west-1.amazonaws.com/EMSR773/AOI01/DEL_PRODUCT/"):
        raise RuntimeError("Unexpected Copernicus layer host")
    layer=cache / "ems-observed.json" if cache else None
    raw=layer.read_bytes() if layer and layer.is_file() else request(service)
    study=box(*extent)
    features=[]
    for f in json.loads(raw)["features"]:
        if not f.get("geometry"):
            continue
        projected=make_valid(shape(transform_geom("EPSG:4326","EPSG:3857",f["geometry"])))
        if not projected.intersects(study): continue
        clipped=projected.intersection(study).simplify(8,preserve_topology=True)
        parts=list(clipped.geoms) if clipped.geom_type in ("MultiPolygon","GeometryCollection") else [clipped]
        for part in parts:
            if part.geom_type!="Polygon" or part.is_empty or part.area<=0: continue
            geometry=transform_geom("EPSG:3857","EPSG:4326",mapping(part),precision=6)
            features.append({"type":"Feature","geometry":geometry,"properties":{"notation":f["properties"].get("notation")}})
    if not features:
        raise RuntimeError("Copernicus flood reference does not intersect the display extent")
    geo={"type":"FeatureCollection","features":features}
    (output/"flood.geojson").write_text(json.dumps(geo,separators=(",",":")),encoding="utf-8")
    return {"activation":"EMSR773","product":"AOI01 first delineation / observedEventA",
            "source":url,"source_sha256":hashlib.sha256(raw).hexdigest(),"source_layer":service,
            "attribution":"© European Union, Copernicus Emergency Management Service",
            "features_in_display":len(features)}

if __name__=="__main__":
    main()

