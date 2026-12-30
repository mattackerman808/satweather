import { useEffect } from "react";
import { Link } from "react-router";
import ProductDetail from "../views/ProductDetail";
import StationPanel from "../wx/StationPanel";
import ZonePanel from "../wx/ZonePanel";
import Panel from "./Panel";
import { PirepCard } from "../wx/Wx";
import type { PirepDecoded } from "../api";
import { canHover } from "../narrow";
import type { Alert } from "./alerts";

// The map's right-hand panel. Everything clicked on the map opens here,
// so the map (zoom, layers, position) is never left behind.
// `at`: where on the map a warning was clicked, so its panel can offer the
// zone forecast for that spot too. `here`: every alert in effect at that
// spot, listed above the open one (`alert`) to switch between them.
export type Inspect =
  | { kind: "product"; id: number; at?: [number, number]; alert?: Alert; here?: Alert[] }
  | { kind: "zone"; lon: number; lat: number }
  | { kind: "station"; id: string }
  | { kind: "pirep"; raw: string; decoded: PirepDecoded; time: string | null };

export default function Inspector({ item, onClose, onOpen, onShowProduct, onZone, onPreview }: {
  item: Inspect;
  onClose: () => void;
  onOpen: (i: Inspect) => void;
  onShowProduct: (id: number) => void;
  onZone: (g: GeoJSON.Geometry | null) => void;
  onPreview: (g: GeoJSON.Geometry | null) => void;
}) {
  const at = item.kind === "product" ? item.at : undefined;
  const here = item.kind === "product" && item.here && item.here.length > 1 ? item.here : null;
  useEffect(() => {
    const k = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [onClose]);

  return (
    <Panel onClose={onClose} closeTitle="Close (Esc)" bar={<>
      {item.kind === "product" && <Link to={`/text/${item.id}`}>Open product ↗</Link>}
      {at && (
        <button className="linkbtn" onClick={() => onOpen({ kind: "zone", lon: at[0], lat: at[1] })}>
          Forecast here
        </button>
      )}
    </>}>
      {item.kind === "product" && here && (
        <AlertList alerts={here} open={item.alert?.key} onPreview={onPreview}
          onPick={(alert) => onOpen({ ...item, id: alert.id, alert })} />
      )}
      {item.kind === "product" && <ProductDetail id={item.id} embedded onShowOnMap={() => onShowProduct(item.id)} />}
      {item.kind === "station" && <StationPanel id={item.id} />}
      {item.kind === "zone" && <ZonePanel lon={item.lon} lat={item.lat} onOpen={onOpen} onZone={onZone} />}
      {item.kind === "pirep" && <PirepCard raw={item.raw} decoded={item.decoded} time={item.time} />}
    </Panel>
  );
}

// Short enough for one line on a phone: "Wed 12:30 AM", or "Jan 9" when the
// weekday alone would be ambiguous.
function until(iso: string): string {
  const d = new Date(iso);
  return d.getTime() - Date.now() < 6 * 86400_000
    ? d.toLocaleString([], { weekday: "short", hour: "numeric", minute: "2-digit" })
    : d.toLocaleDateString([], { month: "short", day: "numeric" });
}

// Overlapping alerts can't be told apart by clicking the map, so they are
// picked here; resting on one outlines its area.
function AlertList({ alerts, open, onPick, onPreview }: {
  alerts: Alert[];
  open?: string;
  onPick: (a: Alert) => void;
  onPreview: (g: GeoJSON.Geometry | null) => void;
}) {
  useEffect(() => () => onPreview(null), [onPreview]);
  const hover = canHover();
  return (
    <div className="picklist">
      <h3>{alerts.length} alerts here</h3>
      {alerts.map((a) => (
        <button key={a.key} className={`pick${a.key === open ? " on" : ""}`} aria-pressed={a.key === open}
          onClick={() => onPick(a)}
          onMouseEnter={() => hover && onPreview(a.geometry)} onMouseLeave={() => hover && onPreview(null)}>
          <span className="sw" style={{ background: a.color }} /> {a.name}
          <span className="dim">{a.office}{a.ends ? ` · until ${until(a.ends)}` : ""}</span>
        </button>
      ))}
    </div>
  );
}
