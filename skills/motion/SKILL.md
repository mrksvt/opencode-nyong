---
name: motion
description: Bikin video programatik dengan Remotion (React) — video demo produk, penjelasan arsitektur, animasi diagram, bumper/opening, atau mp4 hasil render dari kode. Pakai skill ini setiap kali user minta "bikin video", "video demo", "video arsitektur", "animasi diagram", "render mp4", "motion graphics", "explainer video", "video dari kode", atau menyebut Remotion, FFmpeg, atau frame/komposisi. Juga dipakai saat memperbaiki video Remotion yang hasil rendernya kosong, elemennya menumpuk, atau glyph-nya nyasar ke pojok kanvas.
---

# Motion — video programatik dengan Remotion

Video dibuat sebagai fungsi murni dari nomor frame. Tidak ada timer, tidak ada
CSS transition, tidak ada `requestAnimationFrame`. Kalau frame ke-N dirender dua
kali, hasilnya harus identik. Ini yang membuat render bisa paralel, bisa
di-pause di frame mana pun, dan bisa diverifikasi lewat still frame.

## Kapan dipakai

- Video demo produk/fitur, penjelasan arsitektur, animasi diagram alur.
- Membuat mp4 dari data atau mockup yang belum ada di dunia nyata (simulasi visual).
- Merombak video Remotion yang hasilnya salah: kanvas kosong, elemen menumpuk,
  teks menabrak bentuk lain, komponen tidak muncul di posisi yang benar.

Kalau user cuma butuh satu gambar diam, jangan pakai Remotion — cukup HTML/SVG.

## Prasyarat

Ikuti aturan preflight repo kalau pekerjaan ini berat (install dependency,
render ratusan frame). Cek `node -v`, `npm -v`, ruang disk, dan RAM dulu.

Remotion butuh unduhan Chromium headless (~100 MB) pada render pertama. Itu
normal dan hanya sekali per mesin.

## Alur kerja

1. **Tetapkan durasi dan kanvas lebih dulu.** `1920x1080` @ `30 fps` adalah default
   aman. `30 detik = 900 frame`, `54 detik = 1620 frame`. Tulis durasi sebagai
   `durationInFrames` di `Composition`, bukan sebagai hitungan detik di dalam kode.
2. **Tulis fakta dan geometri ke satu berkas data.** Semua koordinat, waktu
   kejadian, dan isi teks ada di `src/data/*.ts`. Komponen hanya membaca.
   Ini memisahkan "apa yang terjadi" dari "bagaimana digambar", dan membuat
   penyetelan waktu cukup mengubah satu angka.
3. **Bangun satu SVG penuh 1920x1080.** Satu `viewBox="0 0 1920 1080"`,
   `width/height: 100%`. Semua elemen gambar hidup di koordinat absolut kanvas.
   Jangan campur div/CSS layout dengan SVG transform — nanti sulit dilacak.
4. **Render still di beberapa frame kunci, lalu ukur pikselnya.** Jangan menilai
   dari kode. Lihat `scripts/probe.py` dan bagian Verifikasi di bawah.
5. **Render penuh, cek durasi dan ukuran dengan `ffprobe`.** Baru laporkan.

## Struktur proyek

```
video/
├── package.json          remotion + @remotion/cli + react 18 + typescript
├── tsconfig.json         jsx: react-jsx, moduleResolution: Bundler
├── public/assets/        gambar/font yang dipakai staticFile()
└── src/
    ├── index.ts          registerRoot(RemotionRoot)
    ├── Root.tsx          satu <Composition> per video
    ├── theme.ts          palet warna, font, nama kelas warna
    ├── lib/anim.ts       ease, lerp, seg, pop, IK, bezier
    ├── data/scene.ts     geometri panggung + timeline kejadian
    └── components/
        ├── ui.tsx        Label, Panel, Pill, Rule, Brackets
        └── <Video>.tsx   komposisi utama
```

`package.json` minimal:

```json
{
  "scripts": {
    "start": "remotion studio src/index.ts",
    "render": "remotion render src/index.ts <Id> out/<nama>.mp4",
    "preview": "remotion still src/index.ts <Id> out/preview.png --frame=180"
  },
  "dependencies": {
    "@remotion/cli": "^4.0.0",
    "react": "^18.3.1",
    "react-dom": "^18.3.1",
    "remotion": "^4.0.0"
  }
}
```

`Root.tsx` menampung semua komposisi; menambah video baru berarti menambah satu
`<Composition>`, bukan membuat proyek baru.

```tsx
<Composition id="ArchitectureDemo" component={ArchitectureVideo}
  durationInFrames={900} fps={30} width={1920} height={1080} />
```

## Pola animasi deterministik

Helper kecil ini menutup hampir semua kebutuhan. Taruh di `lib/anim.ts`.

```ts
export const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
export const lerp = (a, b, t) => a + (b - a) * t;
export const easeInOut = (t) => {
  const x = clamp(t, 0, 1);
  return x < 0.5 ? 4*x*x*x : 1 - Math.pow(-2*x + 2, 3) / 2;
};
// potongan waktu: frame f memetakan 0..1 dalam [start, start+duration]
export const seg = (f, start, duration) => clamp((f - start) / duration, 0, 1);
```

Pola yang terbukti:

- **Muncul-membesar**: `scale = 0.94 + 0.06 * progress`, `opacity = progress`.
  Terasa mahal tanpa perlu easing rumit.
- **Denyut status aktif**: `sin(frame / 14)` untuk opasitas, bukan animasi CSS.
- **Paket data mengalir di kurva**: precompute string path kuadratik, lalu gerakkan
  penanda pada parameter `s = ((frame + offset) % perCycle) / perCycle`. Fade
  dengan `sin(s * PI)` supaya muncul dan hilang di ujung, tidak "pop".
- **Lengan robot**: IK dua sendi dari posisi tangan. Sudut dihitung, bukan
  di-keyframe manual; hasilnya selalu masuk akal walau target berubah.
- **Giliran fase**: satu `CYCLE` frame, `p = (frame % CYCLE) / CYCLE`, lalu pilih
  node aktif dari rentang `p`. Caption juga diturunkan dari `p`, jadi teks dan
  animasi tidak mungkin melenceng.

Semua posisi diturunkan dari `frame`. Kalau sebuah nilai butuh state yang
bertahan antar frame, itu tanda desainnya salah — pindahkan ke fungsi waktu.

## Jebakan yang sudah terbukti

Empat bug ini muncul di proyek nyata. Semuanya lolos typecheck dan baru ketahuan
dari pengukuran piksel.

1. **Children kartu tidak ikut koordinat kartu.** Kalau `<Card>` menggambar
   `<rect x={box.x} .../>` tetapi merender `{children}` apa adanya, glyph anak
   tergambar di koordinat kanvas (biasanya pojok kiri atas) dan menimpa header.
   Bungkus: `{children && <g transform={`translate(${box.x},${box.y})`}>{children}</g>}`.
   Atau minta children memakai koordinat lokal dan selalu terjemahkan.

2. **`as const` pada objek geometri mengunci tipe jadi literal.** Setelah
   `export const CELL = { rest: { x: 110, y: 396 } } as const`, baris
   `let hand = { ...CELL.rest }` bertipe `{ x: 110; y: 396 }`, sehingga
   `hand = { x: hitung(), y: hitung() }` gagal dengan `TS2322: Type 'number'
   is not assignable to type '110'`. Beri anotasi eksplisit:
   `let hand: { x: number; y: number } = { ...CELL.rest }`.

3. **Indeks array literal ke `Record<Union, string>`.** `CLASS[["A","B","C"][i]]`
   membuat TS membaca `string`, lalu `TS7053`. Pakai
   `const BIN_CLASS = ["A","B","C"] as const;` lalu `CLASS[BIN_CLASS[i]]`.

4. **Label menabrak bentuk.** Teks di pusat ring/lingkaran menimpa stroke-nya.
   Taruh label di luar bentuk (di bawah atau di samping), dan sisakan jarak
   minimal ~14 px dari garis terdekat.

Tambahan yang sering membuat hasil terlihat murah: base/body yang terlalu gemuk
sampai menutupi objek lain di depannya; elemen yang berhenti mendadak tanpa
fase keluar; dan teks status yang bertumpuk dengan angka besar. Kurangi elemen
daripada mengecilkan semuanya.

## Verifikasi render

Typecheck tidak membuktikan apa pun soal tampilan. Setelah render still:

```bash
npx tsc --noEmit
npx remotion still src/index.ts <Id> out/frames/f255.png --frame=255
python3 scripts/probe.py out/frames/f255.png --map cam:130,452,402,668:8
```

`probe.py` mencetak peta kerapatan ASCII dan persen piksel terang per kotak.
Kotak yang seharusnya berisi glyph tapi `light% ≈ 0` berarti elemen tidak
tergambar — biasanya bug koordinat (jebakan 1). Bandingkan juga area yang
seharusnya kosong (header, celah antar kartu) untuk memastikan tidak ada yang
nyasar ke sana.

Untuk video penuh:

```bash
npx remotion render src/index.ts <Id> out/<nama>.mp4
ffprobe -v error -show_entries format=duration,size \
  -of default=noprint_wrappers=1 out/<nama>.mp4
```

Durasi yang keluar harus sama dengan `durationInFrames / fps`. Kalau beda,
ada frame yang gagal dirender.

Biaya waktu kasar pada mesin 8 core: 1920x1080 30 fps, ~900 frame ≈ 1,5 menit,
~1620 frame ≈ 4 menit. Render pertama menambah unduhan Chromium.

## Aturan isi

Video ini sering dipakai untuk mempresentasikan proyek yang belum selesai.
Karena itu:

- **Jangan klaim kemampuan yang belum ada.** Kalau perangkat keras, integrasi,
  atau sensor belum terpasang, tulis di layar: `simulasi visual`, `belum
  terhubung`, `belum terverifikasi`. Penonton harus bisa membedakan mana yang
  nyata dan mana animasi tanpa harus bertanya.
- **Bedakan "gerakan selesai" dari "objek berhasil diambil".** Tanpa sensor atau
  verifikasi visual, hasilnya "belum terverifikasi", bukan sukses.
- **Angka di layar harus berasal dari konfigurasi nyata atau diberi label contoh.**
  Jangan mengarang ambang, kecepatan, atau akurasi supaya video terlihat bagus.
- **Sedikit teks.** User biasanya minta visual yang bersih: satu judul, label
  node singkat, satu caption berjalan, satu penutup. Kalimat panjang
  mengalahkan animasinya.

## Checklist akhir

- `npx tsc --noEmit` bersih.
- Still frame di awal, tengah, dan outro diperiksa dengan `probe.py`; tidak ada
  area yang kosong padahal seharusnya berisi, dan tidak ada elemen di area
  yang seharusnya kosong.
- `ffprobe` menunjukkan durasi = `durationInFrames / fps`.
- Semua klaim di layar sesuai status proyek sebenarnya.
- Komposisi baru ditambahkan ke `Root.tsx`, bukan proyek terpisah.

## Referensi

- `references/recipes.md` — potongan kode siap pakai: kartu node, alur paket,
  glyph SVG sederhana, IK lengan, caption berjalan, outro.
- `scripts/probe.py` — ukur keterisian area frame render.
