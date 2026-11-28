// Small geo helpers: haversine distance, bearing, geohash (port of rs/geo.py).
const R_EARTH = 6371000.0;
const B32 = "0123456789bcdefghjkmnpqrstuvwxyz";
const rad = (d: number) => (d * Math.PI) / 180;
const deg = (r: number) => (r * 180) / Math.PI;

export function haversine_m(lat1: number, lon1: number, lat2: number, lon2: number): number {
  const p1 = rad(lat1), p2 = rad(lat2);
  const dp = p2 - p1, dl = rad(lon2 - lon1);
  const a = Math.sin(dp / 2) ** 2 + Math.cos(p1) * Math.cos(p2) * Math.sin(dl / 2) ** 2;
  return 2 * R_EARTH * Math.asin(Math.sqrt(a));
}

const pmod = (a: number, n: number) => ((a % n) + n) % n; // python-style modulo

export function bearing_deg(lat1: number, lon1: number, lat2: number, lon2: number): number {
  const p1 = rad(lat1), p2 = rad(lat2);
  const dl = rad(lon2 - lon1);
  const y = Math.sin(dl) * Math.cos(p2);
  const x = Math.cos(p1) * Math.sin(p2) - Math.sin(p1) * Math.cos(p2) * Math.cos(dl);
  return pmod(deg(Math.atan2(y, x)) + 360, 360);
}

export function angle_diff(a: number, b: number): number {
  return Math.abs(pmod(a - b + 180, 360) - 180);
}

export function geohash(lat: number, lon: number, precision = 8): string {
  const latI = [-90.0, 90.0], lonI = [-180.0, 180.0];
  const out: string[] = [];
  const bits = [16, 8, 4, 2, 1];
  let bit = 0, ch = 0, even = true;
  while (out.length < precision) {
    const rng = even ? lonI : latI;
    const val = even ? lon : lat;
    const mid = (rng[0] + rng[1]) / 2;
    if (val > mid) { ch |= bits[bit]; rng[0] = mid; } else { rng[1] = mid; }
    even = !even;
    if (bit < 4) bit += 1; else { out.push(B32[ch]); bit = 0; ch = 0; }
  }
  return out.join("");
}
