/**
 * Giriş ekranı görseli: yaşa göre persentil eğrileri (P3, P15, P50, P85, P97),
 * P15–P85 bandı ve bir sporcunun oturumlar boyunca ölçüm noktaları.
 * Tamamen dekoratif (aria-hidden); veriler örnektir.
 */
const W = 560;
const H = 360;
const ages = Array.from({ length: 13 }, (_, i) => 6 + i); // 6–18 yaş

// Basit büyüme eğrisi: medyan doğrusal olmayan artış, yayılım yaşla genişler.
function centile(age: number, z: number) {
  const t = (age - 6) / 12;
  const median = 0.18 + 0.62 * (1 - Math.pow(1 - t, 1.7));
  const spread = 0.06 + 0.05 * t;
  return median + z * spread;
}

const x = (age: number) => 24 + ((age - 6) / 12) * (W - 48);
const y = (v: number) => H - 28 - v * (H - 60);

/** Eğriyi sık örnekleyip düz çizgi parçalarıyla çizer (eğri zaten pürüzsüz bir fonksiyon). */
function path(z: number) {
  const pts: string[] = [];
  for (let i = 0; i <= 96; i++) {
    const a = 6 + (12 * i) / 96;
    pts.push(`${i ? "L" : "M"}${x(a).toFixed(1)},${y(centile(a, z)).toFixed(1)}`);
  }
  return pts.join(" ");
}

// Sporcunun ölçümleri: P30 civarından P75'e doğru gelişim.
const athlete = [
  [9, -0.55],
  [9.5, -0.4],
  [10, -0.2],
  [10.6, 0.05],
  [11.2, 0.3],
  [11.9, 0.55],
  [12.5, 0.7],
] as const;

export function CentileArt({ className }: { className?: string }) {
  const samples = Array.from({ length: 97 }, (_, i) => 6 + (12 * i) / 96);
  const lower = samples.map((a) => `${x(a).toFixed(1)},${y(centile(a, -1.04)).toFixed(1)}`).reverse();
  const upper = samples.map((a) => `${x(a).toFixed(1)},${y(centile(a, 1.04)).toFixed(1)}`);
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className={className} aria-hidden="true" fill="none">
      <defs>
        <linearGradient id="pf-band" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stopColor="#4FB3A9" stopOpacity="0.05" />
          <stop offset="1" stopColor="#4FB3A9" stopOpacity="0.22" />
        </linearGradient>
        <linearGradient id="pf-trace" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stopColor="#E8A83A" stopOpacity="0.2" />
          <stop offset="1" stopColor="#E8A83A" />
        </linearGradient>
      </defs>
      {/* ızgara */}
      {ages.map((a) => (
        <line key={a} x1={x(a)} x2={x(a)} y1={20} y2={H - 28} stroke="#fff" strokeOpacity={a % 2 === 0 ? 0.07 : 0.03} />
      ))}
      <line x1={24} x2={W - 24} y1={H - 28} y2={H - 28} stroke="#fff" strokeOpacity="0.18" />
      {ages.filter((a) => a % 2 === 0).map((a) => (
        <text key={a} x={x(a)} y={H - 8} textAnchor="middle" fontSize="11" fill="#fff" fillOpacity="0.4" fontFamily="inherit">
          {a}
        </text>
      ))}
      {/* P15–P85 bandı */}
      <polygon points={[...upper, ...lower].join(" ")} fill="url(#pf-band)" />
      {/* persentil eğrileri */}
      {[
        [-1.88, 0.18, "P3"],
        [-1.04, 0.3, "P15"],
        [0, 0.65, "P50"],
        [1.04, 0.3, "P85"],
        [1.88, 0.18, "P97"],
      ].map(([z, op, label]) => (
        <g key={label as string}>
          <path d={path(z as number)} stroke="#A7D8D3" strokeOpacity={op as number} strokeWidth={z === 0 ? 1.75 : 1.25} strokeDasharray={z === 0 ? undefined : "3 5"} />
          <text x={W - 20} y={y(centile(18, z as number)) + 4} fontSize="11" fill="#A7D8D3" fillOpacity={(op as number) + 0.2} fontFamily="inherit">
            {label as string}
          </text>
        </g>
      ))}
      {/* sporcu izi */}
      <path
        d={athlete.map(([a, z], i) => `${i ? "L" : "M"}${x(a).toFixed(1)},${y(centile(a, z)).toFixed(1)}`).join(" ")}
        stroke="url(#pf-trace)"
        strokeWidth="2.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      {athlete.map(([a, z], i) => (
        <circle
          key={a}
          cx={x(a)}
          cy={y(centile(a, z))}
          r={i === athlete.length - 1 ? 6 : 3.5}
          fill={i === athlete.length - 1 ? "#E8A83A" : "#04201F"}
          stroke="#E8A83A"
          strokeWidth="2"
        />
      ))}
      <circle cx={x(12.5)} cy={y(centile(12.5, 0.7))} r="14" stroke="#E8A83A" strokeOpacity="0.35" />
    </svg>
  );
}

