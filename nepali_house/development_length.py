"""Preliminary development-length checks for the M20/Fe500 structural package."""
import math
from collections import defaultdict


def development_length(diameter_mm, compression=False):
    """IS 456 §26.2.1, full design stress in an unbundled deformed bar."""
    bond = 1.2 * 1.60 * (1.25 if compression else 1)
    return math.ceil(diameter_mm * 0.87 * 500 / (4 * bond))


def _key(point):
    return tuple(round(v,4) for v in point)


def _check(location, required, available=None, *, hook=None, strict=False):
    if available is None:
        status = "Detail pending"
    elif available < required or (strict and available == required):
        status = "Geometry short"
    else:
        status = "Geometry fits"
    return dict(location=location, required_mm=required,
                available_mm=available, hook_mm=hook, status=status)


def check_label(check):
    """Compact DXF callout, with the available dimension first."""
    length = f"target {check['required_mm']} mm"
    if check["available_mm"] is not None:
        length = f"{check['available_mm']}/{check['required_mm']} mm"
    hook = f" + {check['hook_mm']} hook" if check["hook_mm"] else ""
    return f"{length}{hook} | {check['status']}"


class DevelopmentLengthAgent:
    """Find anchorage geometry and screen it without crediting unmodelled bends."""

    def run(self, report):
        members = report["iterations"][-1]["members"]
        footings = report.get("surface_foundation_checks",{}).get("footings",[])
        beams_at = defaultdict(list)
        columns_at = defaultdict(list)
        footing_at = {_key((f["x"],f["y"])): f for f in footings}
        for member in members:
            g = member["geometry"]
            a,b = g["start"],g["end"]
            if g["kind"]=="beam":
                for point,other in ((a,b),(b,a)):
                    beams_at[(g["story"],_key(point))].append(other)
            else:
                columns_at[_key(a[:2])].append(member)
        results = []
        for member in members:
            bars=member.get("bars")
            if not bars:
                continue
            g=member["geometry"]
            a,b=g["start"],g["end"]
            rows=[]
            if g["kind"]=="beam":
                for face in tuple(k for k in ("top","bottom","side_face") if k in bars):
                    dia=bars[face]["diameter_mm"]
                    for end,(point,other) in enumerate(((a,b),(b,a)),1):
                        dx,dy=other[0]-point[0],other[1]-point[1]
                        span=math.hypot(dx,dy)
                        candidates=columns_at[_key(point[:2])]
                        supports=[c for c in candidates if
                                  min(c["geometry"]["start"][2],c["geometry"]["end"][2])-1e-4<=point[2]
                                  <=max(c["geometry"]["start"][2],c["geometry"]["end"][2])+1e-4]
                        continuation=any(
                            dx*(p[0]-point[0])+dy*(p[1]-point[1])<0
                            and abs(dx*(p[1]-point[1])-dy*(p[0]-point[0]))<1e-5
                            for p in beams_at[(g["story"],_key(point))])
                        location=f"{face.replace('_',' ')} end {end}"
                        if (supports and not continuation and span>1e-6 and face!="side_face"
                                and (abs(dx)<1e-6 or abs(dy)<1e-6)):
                            dim="width_mm" if abs(dx)>abs(dy) else "depth_mm"
                            available=min(c[dim] for c in supports)-40
                            ldh=math.ceil(500*dia/(4.85*math.sqrt(20)))
                            row=_check(location,ldh,available,hook=12*dia,strict=True)
                        else:
                            row=_check(location,development_length(dia))
                        rows.append(dict(row,diameter_mm=dia,target="Ldh" if row["hook_mm"] else "Ld tension"))
            else:
                dia=bars["diameter_mm"]
                base=abs(a[2])<1e-5
                footing=footing_at.get(_key(a[:2])) if base else None
                depth=footing.get("trial_thickness_m") if footing else None
                available=max(0,math.floor(depth*1000-footing.get("cover_mm",75)+1e-8)) if depth else None
                location=f"base into {footing['tag']}" if footing else ("base" if base else "continuity / splice")
                for compression in (False,True):
                    target="Ld compression" if compression else "Ld tension"
                    rows.append(dict(_check(location,development_length(dia,compression),available),
                                     diameter_mm=dia,target=target))
            member["anchorage"]=rows
            results.extend(dict(row,member=member["frame"],category=g["kind"]) for row in rows)
        for footing in footings:
            dia,size,column=(footing.get(k) for k in ("bar_diameter_mm","size_m","column_m"))
            if not dia:
                continue
            available=(max(0,math.floor((size-column)*500-footing.get("cover_mm",75)+1e-8))
                       if size and column else None)
            row=dict(_check("bottom bars each way",development_length(dia),available),
                     diameter_mm=dia,target="Ld tension")
            footing["anchorage"]=row
            results.append(dict(row,member=footing["tag"],category="footing"))
        return results
