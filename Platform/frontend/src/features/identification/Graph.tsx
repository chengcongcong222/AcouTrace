import { useState, useRef } from "react";
export type Trace = { label: string; x: number[]; y: number[] };
const num = (x: number) => Number(x.toPrecision(4));
function save(b: Blob, name: string) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(b);
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 10000);
}
// Tag a native high-resolution vector render with its actual print density.
async function png(svg: Blob) {
  const im = new Image();
  im.src = URL.createObjectURL(svg);
  await im.decode();
  const c = document.createElement("canvas");
  c.width = 5953;
  c.height = Math.round((5953 * 296) / 760);
  c.getContext("2d")!.drawImage(im, 0, 0, c.width, c.height);
  URL.revokeObjectURL(im.src);
  const raw = await new Promise<Blob>((resolve) =>
    c.toBlob((b) => resolve(b!)),
  );
  const bytes = new Uint8Array(await raw.arrayBuffer()),
    v = new DataView(bytes.buffer);
  const offset = 33;
  const chunk = new Uint8Array(21),
    view = new DataView(chunk.buffer);
  view.setUint32(0, 9);
  view.setUint32(4, 0x70485973);
  view.setUint32(8, 35433);
  view.setUint32(12, 35433);
  chunk[16] = 1;
  let crc = -1;
  for (const b of chunk.subarray(4, 17)) {
    crc ^= b;
    for (let i = 0; i < 8; i++) crc = (crc >>> 1) ^ (crc & 1 ? 0xedb88320 : 0);
  }
  view.setUint32(17, ~crc);
  const parts = [bytes.slice(0, offset), chunk];
  for (let i = offset; i < bytes.length;) {
    const end = i + 12 + v.getUint32(i);
    if (v.getUint32(i + 4) !== 0x70485973) parts.push(bytes.slice(i, end));
    i = end;
  }
  return new Blob(parts, { type: "image/png" });
}
export function Graph({
  lines,
  title,
  axis,
  nonnegative = false,
  raw,
  identity,
}: {
  lines: Trace[];
  title: string;
  axis: string;
  nonnegative?: boolean;
  raw?: () => Promise<Trace[]>;
  identity: string;
}) {
  const [zoom, set] = useState(1),
    [at, point] = useState(0.5),
    [error, fail] = useState("");
  const svg = useRef<SVGSVGElement>(null);
  const colors = ["#086888", "#ce6b23", "#7358a4"];
  const first = Math.min(...lines.map((t) => t.x[0])),
    last = Math.max(...lines.map((t) => t.x.at(-1)!));
  const span = (last - first || 1) / zoom,
    lo = Math.max(
      first,
      Math.min(last - span, first + at * (last - first) - span / 2),
    );
  const data = lines.map((t) =>
    t.x.flatMap((x, i) => (x >= lo && x <= lo + span ? [[x, t.y[i]]] : [])),
  );
  let min = Infinity,
    max = -Infinity;
  for (const a of data)
    for (const [, y] of a) {
      min = Math.min(min, y);
      max = Math.max(max, y);
    }
  if (!Number.isFinite(min)) {
    min = 0;
    max = 1;
  }
  const pad = (max - min || 1) * 0.08;
  min = nonnegative ? 0 : min - pad;
  max += pad;
  const X = (x: number) => 91 + (635 * (x - lo)) / span,
    Y = (y: number) => 239 - (190 * (y - min)) / (max - min);
  const paths = (a: number[][]) =>
    a
      .map(
        ([x, y], i) =>
          (i ? "L" : "M") + X(x).toFixed(3) + " " + Y(y).toFixed(3),
      )
      .join("");
  const cursor = lo + span * at,
    name = identity + "-" + title;
  async function download(ext: string) {
    try {
      const all = raw ? await raw() : lines;
      if (ext === "csv") {
        save(
          new Blob(
            [
              "\uFEFF序列," + axis + "," + title + "\n",
              ...all.map(
                (t) =>
                  t.x.map((x, i) => [t.label, x, t.y[i]].join(",")).join("\n") +
                  "\n",
              ),
            ],
            { type: "text/csv" },
          ),
          name + ".csv",
        );
        return;
      }
      const clone = svg.current!.cloneNode(true) as SVGSVGElement;
      clone.querySelector("[data-cursor]")?.remove();
      clone.setAttribute("width", "168mm");
      clone.setAttribute("height", "65.43mm");
      clone.querySelectorAll("path").forEach((p, i) => {
        const t = all[i];
        p.setAttribute(
          "d",
          paths(
            t.x.flatMap((x, j) =>
              x >= lo && x <= lo + span ? [[x, t.y[j]]] : [],
            ),
          ),
        );
      });
      const b = new Blob([new XMLSerializer().serializeToString(clone)], {
        type: "image/svg+xml",
      });
      save(ext === "svg" ? b : await png(b), name + "." + ext);
    } catch (e) {
      fail(String(e));
    }
  }
  return (
    <div className="ci-chart">
      <div className="ci-row">
        <strong>{title}</strong>
        <span>
          {[1, 4, 16].map((n) => (
            <button key={n} aria-pressed={zoom === n} onClick={() => set(n)}>
              {n}×
            </button>
          ))}{" "}
          {raw &&
            ["csv", "svg", "png"].map((e) => (
              <button
                title={e === "png" ? "900 DPI · 168 mm" : e}
                key={e}
                onClick={() => void download(e)}
              >
                {e.toUpperCase()}
              </button>
            ))}
        </span>
      </div>
      <svg
        ref={svg}
        role="img"
        aria-label={title}
        tabIndex={0}
        onKeyDown={(e) => {
          if (e.key.startsWith("Arrow"))
            point(
              Math.min(
                1,
                Math.max(0, at + (e.key === "ArrowLeft" ? -0.01 : 0.01)),
              ),
            );
        }}
        onPointerMove={(e) => {
          if (zoom === 1)
            point(
              Math.max(
                0,
                Math.min(
                  1,
                  (((e.clientX - e.currentTarget.getBoundingClientRect().left) *
                    760) /
                    e.currentTarget.clientWidth -
                    91) /
                    635,
                ),
              ),
            );
        }}
        viewBox="0 0 760 296"
        fontFamily="sans-serif"
        fontSize="14"
        fill="#324960"
      >
        <rect width="760" height="296" fill="white" />
        <text x="14" y="24" fontWeight="bold">
          {title}
        </text>
        {Array.from({ length: 6 }, (_, i) => (
          <g key={i}>
            <line
              x1="91"
              x2="726"
              y1={49 + 38 * i}
              y2={49 + 38 * i}
              stroke="#d6e1eb"
            />
            <line
              x1={91 + i * 127}
              x2={91 + i * 127}
              y1="49"
              y2="239"
              stroke="#e4edf3"
            />
            <text x="84" y={54 + i * 38} textAnchor="end">
              {num(i === 5 ? min : max - ((max - min) * i) / 5)}
            </text>
            <text x={91 + i * 127} y="261" textAnchor="middle">
              {num(lo + (span * i) / 5)}
            </text>
          </g>
        ))}
        {lines.map((t, i) => (
          <g key={i} stroke={colors[i]}>
            <line
              x1={305 + i * 144}
              x2={332 + i * 144}
              y1="20"
              y2="20"
              strokeDasharray={i === 1 ? "6 3" : ""}
              strokeWidth="2"
            />
            <text x={339 + i * 144} y="25" stroke="none">
              {t.label}
            </text>
            <path
              d={paths(data[i])}
              fill="none"
              strokeWidth="1.5"
              strokeDasharray={i === 1 ? "6 3" : ""}
            />
          </g>
        ))}
        <text x="402" y="286" textAnchor="middle">
          {axis}
        </text>
        <line
          data-cursor=""
          x1={X(cursor)}
          x2={X(cursor)}
          y1="46"
          y2="242"
          stroke="#557891"
          strokeDasharray="3 3"
        />
      </svg>
      <div className="ci-read">
        {axis}　{num(cursor)}　
        {data
          .map((a, i) =>
            a.length
              ? lines[i].label +
                " " +
                num(
                  a.reduce((v, w) =>
                    Math.abs(w[0] - cursor) < Math.abs(v[0] - cursor) ? w : v,
                  )[1],
                )
              : "",
          )
          .join("　")}
      </div>
      {error && <div role="alert">{error}</div>}
    </div>
  );
}
