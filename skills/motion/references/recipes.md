# Recipes — potongan kode siap pakai

Semua koordinat di bawah dalam kanvas `1920x1080`. Sesuaikan angkanya, jangan
salin apa adanya.

## Daftar isi

1. [Helper waktu](#1-helper-waktu)
2. [Kartu node](#2-kartu-node)
3. [Alur paket di kurva kuadratik](#3-alur-paket-di-kurva-kuadratik)
4. [Glyph SVG kecil](#4-glyph-svg-kecil)
5. [Lengan robot dua sendi](#5-lengan-robot-dua-sendi)
6. [Caption berjalan dari fase siklus](#6-caption-berjalan-dari-fase-siklus)
7. [Outro overlay](#7-outro-overlay)
8. [Data scene sebagai sumber tunggal](#8-data-scene-sebagai-sumber-tunggal)

---

## 1. Helper waktu

```ts
export const clamp = (v: number, a: number, b: number) => Math.min(b, Math.max(a, v));
export const lerp = (a: number, b: number, t: number) => a + (b - a) * t;

export const easeInOut = (t: number) => {
  const x = clamp(t, 0, 1);
  return x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2;
};

/** 0..1 untuk frame f di dalam [start, start+duration]. */
export const seg = (f: number, start: number, duration: number) =>
  clamp((f - start) / duration, 0, 1);
```

Versi berbasis `interpolate` Remotion (lebih rapi untuk fade masuk/keluar):

```ts
import { Easing, interpolate } from "remotion";

const ease = Easing.bezier(0.16, 1, 0.3, 1);
export const ramp = (frame: number, a: number, b: number) =>
  interpolate(frame, [a, b], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: ease,
  });
```

## 2. Kartu node

Kunci: children diterjemahkan ke origin kartu. Tanpa baris `translate`,
glyph anak tergambar di pojok kiri atas kanvas.

```tsx
const Card: React.FC<{
  box: { x: number; y: number; w: number; h: number };
  color: string;
  active?: number;      // 0..1, kilau saat node sedang berperan
  progress: number;     // 0..1, animasi muncul
  title: string;
  tag: string;
  children?: React.ReactNode;
}> = ({ box, color, active = 0, progress, title, tag, children }) => {
  const scale = 0.94 + 0.06 * progress;
  const cx = box.x + box.w / 2;
  const cy = box.y + box.h / 2;
  return (
    <g
      transform={`translate(${cx},${cy}) scale(${scale}) translate(${-cx},${-cy})`}
      opacity={progress}
    >
      {active > 0.01 && (
        <rect x={box.x - 10} y={box.y - 10} width={box.w + 20} height={box.h + 20}
              rx={24} fill={color} opacity={0.09 * active} />
      )}
      <rect x={box.x} y={box.y} width={box.w} height={box.h} rx={18}
            fill="#121821" stroke={active > 0.15 ? color : "#2B3441"}
            strokeWidth={active > 0.15 ? 2 : 1.5} />
      <rect x={box.x} y={box.y} width={box.w} height={4} rx={2} fill={color} opacity={0.75} />
      <text x={box.x + 22} y={box.y + box.h - 26} fill="#E6E8EC"
            fontFamily={FONT} fontSize={17} fontWeight={700}>{title}</text>
      <text x={box.x + box.w - 22} y={box.y + box.h - 26} fill="#9AA0AB"
            fontFamily={MONO} fontSize={10.5} textAnchor="end">{tag}</text>
      {/* WAJIB: tanpa translate ini, children nyasar ke koordinat kanvas */}
      {children && <g transform={`translate(${box.x},${box.y})`}>{children}</g>}
    </g>
  );
};
```

Glyph anak memakai koordinat lokal `0..w`, `0..h` (bukan absolut).

## 3. Alur paket di kurva kuadratik

```tsx
type P = { x: number; y: number };

const bz = (p0: P, p1: P, p2: P, s: number): P => ({
  x: (1 - s) * (1 - s) * p0.x + 2 * (1 - s) * s * p1.x + s * s * p2.x,
  y: (1 - s) * (1 - s) * p0.y + 2 * (1 - s) * s * p1.y + s * s * p2.y,
});

const pathOf = (p0: P, p1: P, p2: P) =>
  `M ${p0.x} ${p0.y} Q ${p1.x} ${p1.y} ${p2.x} ${p2.y}`;

const Flow: React.FC<{
  flow: { p0: P; p1: P; p2: P; color: string; label: string; at: P };
  frame: number;
  progress: number;   // 0..1, garis tumbuh
  packets: number;    // jumlah penanda yang mengalir bersamaan
  perCycle: number;   // frame untuk satu lintasan penuh
  variant: "video" | "result" | "command";
  offset?: number;
  dashed?: boolean;
}> = ({ flow, frame, progress, packets, perCycle, variant, offset = 0, dashed }) => {
  const d = pathOf(flow.p0, flow.p1, flow.p2);
  return (
    <g opacity={progress}>
      <path d={d} fill="none" stroke={flow.color} strokeWidth={2}
            strokeDasharray={dashed ? "5 7" : undefined} opacity={dashed ? 0.35 : 0.45} />
      <path d={d} fill="none" stroke={flow.color} strokeWidth={2}
            strokeDasharray={dashed ? "5 7" : 1200}
            strokeDashoffset={dashed ? 0 : 1200 * (1 - progress)} opacity={0.8} />
      {Array.from({ length: packets }).map((_, i) => {
        const s = ((frame + i * (perCycle / packets) + offset) % perCycle) / perCycle;
        const pos = bz(flow.p0, flow.p1, flow.p2, s);
        const fade = Math.sin(s * Math.PI);   // hilang di ujung, bukan pop
        return (
          <g key={i} transform={`translate(${pos.x},${pos.y})`}
             opacity={dashed ? 0.35 * fade : 0.35 + 0.65 * fade}>
            {/* bentuk penanda sesuai variant */}
          </g>
        );
      })}
      <text x={flow.at.x} y={flow.at.y} fill={flow.color} fontFamily={MONO}
            fontSize={10} textAnchor="middle" opacity={0.8}>{flow.label}</text>
    </g>
  );
};
```

Label alur diletakkan di luar jalur garis, bukan di atasnya.

## 4. Glyph SVG kecil

Bentuk yang terbaca pada 1920x1080 tanpa perlu ilustrasi detail. Semua lokal
terhadap kotak kartu.

```tsx
// Ponsel sebagai sumber kamera (272x216)
const CameraGlyph: React.FC<{ frame: number; active: number }> = ({ frame, active }) => (
  <g>
    <rect x={26} y={30} width={96} height={126} rx={14} fill="#0B1016"
          stroke="#39455A" strokeWidth={2} />
    <rect x={34} y={44} width={80} height={98} rx={8} fill="#080C11" />
    <rect x={40} y={56} width={68} height={74} rx={6} fill="#101823"
          stroke={active > 0.2 ? "#2F6FED88" : "#26303D"} />
    {[0, 1, 2].map((i) => (
      <rect key={i} x={45 + ((frame * 0.9 + i * 20) % 44)} y={64 + (i % 2) * 14}
            width={11} height={8} rx={2}
            fill={["#2E9E5B", "#2F6FED", "#C98A12"][i]} opacity={0.85} />
    ))}
    <circle cx={46} cy={40} r={3} fill="#2E9E5B" />
  </g>
);

// Rak server (104 lebar per unit, tiga unit bertumpuk)
const ServerGlyph: React.FC<{ frame: number; active: number }> = ({ frame, active }) => (
  <g>
    {[0, 1, 2].map((i) => (
      <g key={i} transform={`translate(24,${30 + i * 30})`}>
        <rect width={104} height={24} rx={5} fill="#0C1218" stroke="#38455A" />
        <rect x={8} y={8} width={44} height={8} rx={2} fill="#1D2734" />
        <circle cx={94} cy={12} r={3.4}
                fill={i === 1 && active > 0.2 ? "#2E9E5B" : "#3F5568"} />
      </g>
    ))}
  </g>
);

// Chip MCU dengan pin (72x72 di dalam kotak)
const ChipGlyph: React.FC<{ active: number }> = ({ active }) => (
  <g transform="translate(26,32)">
    <rect x={14} y={14} width={72} height={72} rx={8} fill="#0B1016"
          stroke="#39455A" strokeWidth={2} />
    <rect x={28} y={28} width={44} height={44} rx={5} fill="#141D27"
          stroke={active > 0.2 ? "#C98A12" : "#2A3542"} strokeWidth={1.6} />
    <text x={50} y={56} fill={active > 0.2 ? "#C98A12" : "#9AA0AB"}
          fontFamily={MONO} fontSize={12} textAnchor="middle" fontWeight={700}>S3</text>
    {Array.from({ length: 5 }).map((_, i) => (
      <g key={i}>
        <line x1={4} y1={26 + i * 13} x2={14} y2={26 + i * 13} stroke="#3A4757" strokeWidth={2.4} />
        <line x1={86} y1={26 + i * 13} x2={96} y2={26 + i * 13} stroke="#3A4757" strokeWidth={2.4} />
        <line x1={26 + i * 13} y1={4} x2={26 + i * 13} y2={14} stroke="#3A4757" strokeWidth={2.4} />
        <line x1={26 + i * 13} y1={86} x2={26 + i * 13} y2={96} stroke="#3A4757" strokeWidth={2.4} />
      </g>
    ))}
  </g>
);
```

## 5. Lengan robot dua sendi

Sudut dihitung dari posisi tangan, jadi tidak perlu keyframe rotasi.

```ts
const solveIK = (
  shoulder: { x: number; y: number },
  target: { x: number; y: number },
  l1: number,
  l2: number,
) => {
  const dx = target.x - shoulder.x;
  const dy = target.y - shoulder.y;
  // jepit jarak supaya tidak pernah di luar jangkauan
  const d = Math.min(Math.max(Math.hypot(dx, dy), 12), l1 + l2 - 4);
  const a = Math.acos(Math.min(1, Math.max(-1, (l1 * l1 + d * d - l2 * l2) / (2 * l1 * d))));
  const base = Math.atan2(dy, dx);
  const elbow = {
    x: shoulder.x + l1 * Math.cos(base - a),
    y: shoulder.y + l1 * Math.sin(base - a),
  };
  const wrist = (Math.atan2(target.y - elbow.y, target.x - elbow.x) * 180) / Math.PI;
  return { elbow, wrist };
};
```

Menggambar: dua `line` per segmen (luar gelap tebal + dalam terang tipis),
lalu `circle` di siku dan ujung tangan, lalu gripper dirotasi `wrist`.

Fase siklus yang menghasilkan gerak masuk akal:

```ts
const CYCLE = 300;
const p = (frame % CYCLE) / CYCLE;

// 0.00–0.08 diam di rest
// 0.08–0.26 turun ke objek (objek ikut bergerak di belt)
// 0.26–0.32 jepit
// 0.32–0.62 angkat + pindah ke bak
// 0.62–0.72 lepas
// 0.72–1.00 kembali ke rest
```

Penting: `CYCLE` harus cukup panjang sehingga perpindahan per frame tidak
terlihat melompat. Pada 30 fps, 300 frame = 10 detik per siklus.

## 6. Caption berjalan dari fase siklus

Satu sumber waktu untuk animasi dan teks, sehingga tidak mungkin melenceng.

```tsx
const caption =
  p < 0.20 ? "Kamera mengirim video ke backend"
  : p < 0.44 ? "Model dijalankan di backend"
  : p < 0.66 ? "Perintah sortir dikirim ke ESP32-S3"
  : "Frontend menampilkan hasil deteksi";
```

Gaya minimal yang bersih:

```tsx
<rect x={72} y={962} width={8} height={44} rx={4} fill={ACCENT} />
<text x={100} y={994} fontSize={20} fontWeight={550} fill="#E6E8EC">{caption}</text>
```

Batang warna di kiri membaca lebih rapi daripada kotak penuh atau emoji.

## 7. Outro overlay

```tsx
const outro = ramp(frame, durationInFrames - 96, durationInFrames - 44);

<g opacity={outro}>
  <rect x={0} y={0} width={1920} height={1080} fill="#080A0E" opacity={0.92} />
  {/* kartu ringkasan, masing-masing masuk bergeser 12 frame */}
  {/* kalimat penutup muncul paling akhir */}
</g>
```

`durationInFrames` diambil dari `useVideoConfig()`. Jangan hardcode; komposisi
bisa berubah panjang.

## 8. Data scene sebagai sumber tunggal

```ts
export const GEO = {
  belt: { top: 560, bottom: 640, speed: 4.2, spawnX: -140 },
  robot: { baseX: 520, shoulder: { x: 520, y: 726 }, l1: 280, l2: 260,
           rest: { x: 520, y: 690 } },
  bins: [
    { id: "B1", x: 604, w: 106 },
    { id: "B2", x: 726, w: 106 },
    { id: "B3", x: 848, w: 106 },
  ],
  binTop: 902,
} as const;

export type Item = {
  id: string; cls: WasteClass; conf: number;
  spawnF: number; w: number; h: number;
  reason: "target" | "low" | "unmapped" | "busy";
  graspF?: number; bin?: number;
};

export const beltX = (item: Item, frame: number) =>
  GEO.belt.spawnX + GEO.belt.speed * (frame - item.spawnF);
```

`beltX` dipakai baik oleh panel kamera top-view maupun panel robot side-view,
sehingga kedua panel tidak mungkin menampilkan posisi objek yang berbeda.

Ingat jebakan `as const`: field yang nanti dihitung ulang butuh anotasi
`{ x: number; y: number }` saat di-destructure ke variabel `let`.
