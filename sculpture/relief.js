// Perspective triangular relief, clipped at depth breaks. Shade before screening.
function relief(src, dep, w, k, time, dx, dy, screen) {
  const h = w * 1.25,
    n = w * h,
    buf = new Uint8Array(n * 4),
    zbuf = new Float32Array(n),
    s = 161,
    verts = new Float32Array(s * s * 6),
    a = ((time % 8) * Math.PI) / 4,
    A = dx * 0.51 + 0.17 * Math.sin(a),
    B = dy * 0.34 + 0.061 * Math.sin(2 * a),
    c = Math.cos(A),
    t = Math.sin(A),
    u = Math.cos(B),
    v = Math.sin(B),
    light = 0.35 * Math.sin(a) + dx * 0.85;
  const b = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5];
  for (let j = 0, p = 0; j < s; j++)
    for (let i = 0; i < s; i++, p += 6) {
      let ix = Math.min(475, (4 + i * 2.945) | 0),
        iy = Math.min(475, (4 + j * 2.945) | 0),
        q = iy * 480 + ix,
        X = i / 80 - 1,
        Y = j / 80 - 1,
        D = dep[q] / 255;
      let Z = (D - 0.52) * (k === 0 || k === 3 ? 0.87 : 0.7),
        x = X * c + Z * t,
        z = Z * c - X * t,
        y = Y * u + z * v;
      z = z * u - Y * v;
      if (k === 1 || k === 7)
        y += Math.pow(Math.max(0, Math.abs(X) - 0.2), 2) * 0.2 * Math.sin(a);
      if (k === 5) x += 0.04 * Math.sin(a * 2 + Y * 15) * Math.max(0, X);
      if (k === 6) {
        let r = 0.18 * Math.sin(a),
          xx = x * Math.cos(r) - y * Math.sin(r);
        y = y * Math.cos(r) + x * Math.sin(r);
        x = xx;
      }
      let scale = (w * 0.437) / (1 - z * 0.235);
      verts[p] = w * 0.5 + x * scale;
      verts[p + 1] = h * 0.5 + y * scale;
      verts[p + 2] = z + 2;
      verts[p + 3] = ix;
      verts[p + 4] = iy;
      verts[p + 5] = D;
    }
  function tri(i, j, l) {
    if (
      Math.max(verts[i + 5], verts[j + 5], verts[l + 5]) -
        Math.min(verts[i + 5], verts[j + 5], verts[l + 5]) >
      0.24
    )
      return;
    let x = verts[i],
      y = verts[i + 1],
      ax = verts[j] - x,
      ay = verts[j + 1] - y,
      bx = verts[l] - x,
      by = verts[l + 1] - y,
      den = ax * by - ay * bx;
    if (den < 0.001) return;
    let end = Math.min(w - 1, x + Math.max(0, ax, bx)),
      bottom = Math.min(h - 1, y + Math.max(0, ay, by)),
      start = Math.max(0, Math.ceil(x + Math.min(0, ax, bx)));
    for (
      let r = Math.max(0, Math.ceil(y + Math.min(0, ay, by)));
      r <= bottom;
      r++
    )
      for (let col = start; col <= end; col++) {
        let f = ((col - x) * by - (r - y) * bx) / den,
          g = ((r - y) * ax - (col - x) * ay) / den,
          e = 1 - f - g;
        if (f < 0 || g < 0 || e < 0) continue;
        let m = r * w + col,
          z = e * verts[i + 2] + f * verts[j + 2] + g * verts[l + 2];
        if (z <= zbuf[m]) continue;
        let U = e * verts[i + 3] + f * verts[j + 3] + g * verts[l + 3],
          V = e * verts[i + 4] + f * verts[j + 4] + g * verts[l + 4],
          q = (V | 0) * 480 + (U | 0),
          R = src[q * 3],
          G = src[q * 3 + 1],
          L = src[q * 3 + 2];
        if (R + G + L < 13 && dep[q] < 95) continue;
        let nx = (dep[q - 4] - dep[q + 4]) * 0.085 + t,
          ny = (dep[q - 1920] - dep[q + 1920]) * 0.085 + v;
        let diffuse = Math.max(
            0.3,
            Math.min(1.45, 1 + (nx * light - ny * 0.45) * 0.45),
          ),
          shine =
            1 /
            (1 + 16 * ((nx - light * 0.65) ** 2 + (ny + 0.26 - dy * 0.5) ** 2));
        let U1 = U / 240 - 1,
          V1 = V / 240 - 1,
          foil = Math.max(
            0,
            1 - Math.abs(U1 + 0.33 * V1 - 0.94 * dx - 0.56 * Math.cos(a)) * 7,
          ),
          warm =
            k === 0
              ? Math.max(
                  0,
                  1 - 4 * Math.abs(V1 + 0.18 - U1 * 0.22 - 0.22 * Math.sin(a)),
                )
              : k === 4
                ? Math.max(0, 1 - Math.hypot(U1, V1 + 0.45) * 1.6) *
                  (0.7 + 0.3 * Math.cos(a))
                : k === 3 || k === 7
                  ? Math.max(
                      0,
                      1 -
                        9 *
                          Math.abs(
                            Math.hypot(U1, V1) - 0.4 - 0.28 * Math.sin(a),
                          ),
                    )
                  : 0;
        let lum = (R * 0.28 + G * 0.54 + L * 0.18) / 255,
          gloss = (shine * 0.66 + foil * 0.72) * Math.min(1, lum * 4),
          ink = Math.pow(lum, 0.66) * (diffuse + warm) + gloss * 0.36;
        let hash = Math.imul(col + 137 * r, 0x45d9f3b);
        hash = Math.imul(hash ^ (hash >>> 16), 0x45d9f3b);
        let noise = ((hash ^ (hash >>> 16)) >>> 0) / 4294967296;
        let threshold =
          screen === 2
            ? 0.38
            : screen === 1
              ? noise
              : 0.68 * ((b[(col & 3) + 4 * (r & 3)] + 0.5) / 16) + 0.32 * noise;
        zbuf[m] = z;
        let o = m * 4;
        buf[o] = buf[o + 1] = buf[o + 2] = 0;
        if (ink > threshold * 0.95 + 0.025) {
          buf[o] = Math.min(255, R * diffuse + 45 + 110 * warm + gloss * 110);
          buf[o + 1] = Math.min(
            255,
            G * diffuse + 32 + 45 * warm + gloss * 155,
          );
          buf[o + 2] = Math.min(255, L * diffuse + 66 + gloss * 150);
        }
      }
  }
  for (let j = 0; j < s - 1; j++)
    for (let i = 0; i < s - 1; i++) {
      let m = (j * s + i) * 6;
      tri(m, m + 6, m + s * 6);
      tri(m + 6, m + s * 6 + 6, m + s * 6);
    }
  for (let j = 0; j < h; j++)
    for (let i = 0; i < w; i++) {
      let m = j * w + i,
        o = m * 4;
      buf[o + 3] = 255;
      let x = ((i - w / 2) * 2) / w,
        y = ((j - h / 2) * 2) / w,
        far = Math.hypot(x + 0.115 * dx, y + 0.09 * dy),
        near = Math.hypot(x - 0.15 * dx, y - 0.12 * dy);
      if (
        (!zbuf[m] && Math.abs(far - 0.865) < 1.4 / w) ||
        (near > 0.976 &&
          near < 1.018 &&
          Math.abs(Math.sin(60 * Math.atan2(x - 0.15 * dx, y - 0.12 * dy))) <
            0.24)
      ) {
        buf[o] = 200;
        buf[o + 1] = 155;
        buf[o + 2] = 88;
      }
    }
  return buf;
}
if (typeof module !== "undefined") module.exports = { relief };
