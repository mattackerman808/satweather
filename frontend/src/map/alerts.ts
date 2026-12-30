// Everything in effect at a clicked spot: warnings, watches, advisories and
// mesoscale discussions, which routinely lie on top of each other.
export type Alert = {
  key: string;
  id: number; // the product; one product can carry several alerts
  name: string;
  color: string;
  office: string;
  ends: string | null;
  geometry: GeoJSON.Geometry;
  rank: number[];
};

// Short-fused threats to life, ahead of longer-lived warnings:
// tornado, extreme wind, severe thunderstorm, flash flood, snow squall, dust storm.
const URGENT = ["TO", "EW", "SV", "FF", "SQ", "DS"];

// Relative size only (square degrees scaled by latitude), for ranking.
function area(g: GeoJSON.Geometry): number {
  const polys = g.type === "Polygon" ? [g.coordinates] : g.type === "MultiPolygon" ? g.coordinates : [];
  const ring = (r: GeoJSON.Position[]) => {
    let a = 0, lat = 0;
    for (let i = 0, j = r.length - 1; i < r.length; j = i++) {
      a += r[j][0] * r[i][1] - r[i][0] * r[j][1];
      lat += r[i][1];
    }
    return Math.abs(a / 2) * Math.cos((lat / r.length) * (Math.PI / 180));
  };
  return polys.reduce((sum, [outer, ...holes]) => sum + ring(outer) - holes.reduce((h, r) => h + ring(r), 0), 0);
}

export function fromWarning(f: GeoJSON.Feature): Alert {
  const p = f.properties!;
  const warning = p.significance === "W";
  return {
    key: p.key, id: p.product_id, name: p.name, color: p.color, office: p.office, ends: p.ends, geometry: f.geometry,
    rank: [warning ? 0 : 1, warning && URGENT.includes(p.phenomena) ? 0 : 1, p.storm_based ? 0 : 1,
      p.significance === "A" ? 0 : 1, area(f.geometry)],
  };
}

export function fromDiscussion(f: GeoJSON.Feature): Alert {
  const p = f.properties!;
  const spc = p.kind === "MCD";
  return {
    key: `disc.${p.product_id}`, id: p.product_id, color: p.color, office: spc ? "SPC" : "WPC", ends: p.expires,
    name: `${spc ? "Mesoscale Discussion" : "Precipitation Discussion"}${p.number ? ` ${p.number}` : ""}`,
    geometry: f.geometry, rank: [2, 1, 1, 1, area(f.geometry)],
  };
}

// Most urgent, then most local, first: warnings; then polygons drawn for
// this spot; then watches before advisories; smaller areas before bigger
// ones. Discussions cover whole regions and come last.
export function byRank(a: Alert, b: Alert): number {
  for (let i = 0; i < a.rank.length; i++) if (a.rank[i] !== b.rank[i]) return a.rank[i] - b.rank[i];
  return 0;
}
