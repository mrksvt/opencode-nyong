# opencode-nyong

Kumpulan **74 skill**, **script**, dan **MCP server** untuk [opencode](https://opencode.ai) — dipakai sebagai dokumentasi dan sumber instalasi.

```
opencode-nyong/
├── skills/    74 skill (SKILL.md per folder)
├── scripts/   work-file — generator artifact .work/
└── mcp/       whatsvault-release — MCP server rilis WhatsVault
```

## Katalog skill

### 1. Pipeline kerja (role-based)

State-driven: rencanakan → kerjakan → audit → review (`PLAN.md`).

| Skill | Folder | Deskripsi |
|-------|--------|-----------|
| `orchestrator` | `skills/Orchestrator/` | Autopilot lifecycle Planner → Executor → QC → Auditor → Reviewer. |
| `planner` | `skills/Planner/` | Susun PLAN: work package, traceability, dependensi, risiko. |
| `executor` | `skills/Executor/` | Kerjakan satu WP: klaim `wip`, implementasi, gate mutu, flip `qc`. |
| `qc` | `skills/QC/` | Audit independen WP `qc`, buktikan checklist, flip `done`/`rework`. |
| `auditor` | `skills/Auditor/` | Audit validitas proses, evidence, coverage, kesimpulan QC. |
| `reviewer` | `skills/Reviewer/` | Final review delivery: konsistensi, coverage, risiko, acceptance. |

### 2. Disiplin engineering

| Skill | Deskripsi |
|-------|-----------|
| `test-driven-development` | Test dulu sebelum kode. |
| `systematic-debugging` | Debug sistematis sebelum usul perbaikan. |
| `verification-before-completion` | Bukti/output verifikasi sebelum klaim selesai. |
| `receiving-code-review` | Terima review dengan rigor, verifikasi dulu. |
| `staff-engineer-review` | Deep review level Staff+ atas PR/implementasi. |
| `writing-plans` | Plan dulu sebelum menyentuh kode. |
| `using-git-worktrees` | Workspace terisolasi via worktree. |
| `dispatching-parallel-agents` | Pecah 2+ tugas independen ke agent paralel. |
| `ask-questions-if-underspecified` | Klarifikasi requirement sebelum implementasi. |
| `preflight-resource-check` | Cek baterai/storage/RAM sebelum tugas panjang. |
| `no-ai-slop` | Rapikan draft agar tidak berbau AI tanpa hilangkan suara penulis. |
| `humanink` | Deteksi 35 pola tulisan AI, skor 0–100, rewrite. |

### 3. Dokumen, diagram, pengetahuan

| Skill | Deskripsi |
|-------|-----------|
| `plantuml-skill` | Diagram PlantUML → PNG/SVG via Kroki (atau jar lokal). |
| `graphify` | Ubah kode/dokumen/gambar/video jadi knowledge graph. |
| `init-work` | Buat/update `.work/` (PRD, Architecture, Design, Schema, Rules, INDEX). |
| `docx` / `pdf` / `pptx` / `xlsx` | Baca, tulis, edit dokumen Office & PDF. |
| `doc-coauthoring` | Workflow co-authoring dokumen terstruktur. |
| `changelog-generator` | Changelog user-facing dari git history. |
| `internal-comms` | Status report, newsletter, incident report. |
| `meeting-insights-analyzer` | Insight perilaku dari transkrip meeting. |
| `content-research-writer` | Riset + tulis konten dengan sitasi. |
| `great-writer` | 9 mode tulis + 9 modul inti (EN/ZH). |
| `brand` / `brand-guidelines` | Voice, identitas visual, konsistensi brand. |
| `design-system` | Token 3 lapis + spesifikasi komponen + slide. |

### 4. Design & UI

| Skill | Deskripsi |
|-------|-----------|
| `ui-styling` | shadcn/ui + Tailwind, komponen aksesibel, dark mode. |
| `ui-ux-pro-max` | Database UI/UX: font, palet, gaya, tipografi, stack. |
| `frontend-design` | Arah visual yang tidak template-default. |
| `perfect-ui` | Pipeline 8 fase landing/portfolio/umum. |
| `slides` | Presentasi HTML strategis + Chart.js. |
| `theme-factory` | 10 tema siap pakai untuk artifact. |
| `banner-design` | Banner sosial/ads/hero/print. |
| `design` | Identitas brand, logo (55 gaya), CIP, ikon, social photo. |
| `canvas-design` | Poster/artwork PNG & PDF. |
| `algorithmic-art` | Seni generatif p5.js dengan seed. |
| `web-artifacts-builder` | Artifact HTML kompleks (React + shadcn). |
| `motion` | Video programatik Remotion → mp4. |
| `figcraft` | Bangun/edit dokumen FigCraft (frame, komponen, autolayout). |
| `figcraft-to-code` | Konversi desain FigCraft ke Tailwind/Bootstrap/React/HTML. |
| `screenshot` / `navigate` / `debug` | Kontrol browser: screenshot, navigasi, debug halaman. |

### 5. Browser, testing, keamanan, tooling

| Skill | Deskripsi |
|-------|-----------|
| `agent-browser` | Otomasi browser CLI untuk agent (termasuk Electron). |
| `browser-automation` | E2E test, isi form, ekstraksi konten. |
| `playwright-cli` | Interaksi & test dengan Playwright. |
| `webapp-testing` | Test app web lokal via Playwright + screenshot/log. |
| `web-performance` | Profil Firefox: cari penyebab lambat. |
| `web-design-guidelines` | Audit UI terhadap Web Interface Guidelines. |
| `security-test` | Pentest defensif app web sendiri (nama skill: `web-security-testing`). |
| `code-security-auditor` | Audit statis codebase tak tepercaya sebelum dijalankan. |
| `diagnose` | Diagnosa setup Firefox DevTools MCP. |
| `mcp-builder` | Bangun MCP server (Python FastMCP / TS SDK). |
| `skill-creator` | Buat/ubah/ukur performa skill. |
| `find-skills` | Cari & install skill tambahan. |
| `git-release` | Commit, tag, push, GitHub Release + upload aset. |
| `deploy-to-vercel` | Deploy app/situs ke Vercel. |

### 6. Framework & library

| Skill | Deskripsi |
|-------|-----------|
| `vercel-react-best-practices` | Optimasi performa React/Next.js. |
| `vercel-composition-patterns` | Pola komposisi React yang scalable. |
| `vercel-react-native-skills` | Best practice React Native/Expo. |
| `claude-api` | Referensi Claude API: model, harga, streaming, tools, caching. |

### 7. Spesifik project / perangkat

| Skill | Deskripsi |
|-------|-----------|
| `whatsvault` | Pipeline rilis modul Xposed WhatsVault (versi WA baru, build, release). |
| `mediatek-recovery` | Pemulihan HP MediaTek via BROM/test point (mtkclient). |
| `piper-tts` | TTS offline via Piper. |
| `slack-gif-creator` | GIF animasi teroptimasi untuk Slack. |
| `template-skill` | Kerangka skill kosong. |

> `security-test/` nama foldernya `security-test`, tapi `name` di frontmatter `web-security-testing`. Disengaja.

## Scripts

| Script | Fungsi |
|--------|--------|
| `scripts/work-file` | Buat artifact `.work/<TYPE>-<slug>-<timestamp>.<ext>` dari stdin. Contoh: `work-file PLAN "patch login" <<'EOF' … EOF` |

## MCP servers

Katalog lengkap + cara registrasi: **[mcp/README.md](./mcp/README.md)**.

| Server | Berkas | Fungsi |
|--------|--------|--------|
| `whatsvault-release` | `mcp/whatsvault-release/server.py` | Rilis WhatsVault: preflight, changelog, GitHub Release 4 APK, kirim Telegram. |
| `figcraft` | `mcp/figcraft/run.sh` | Bridge stdio ke jendela FigCraft via control channel (port 7979); edit agent tampil live. |
| `gemini-notebook-api` | `mcp/gemini-notebook-api/notebook-mcp-proxy` | Proxy HTTP lokal yang mem-mint ulang bearer token ADC untuk `notebook.googleapis.com/mcp`. |

### `whatsvault-release` (`mcp/whatsvault-release/server.py`)

MCP server untuk rilis WhatsVault: cek repo, preflight, draf changelog, buat GitHub Release dari 4 APK, kirim ke channel Telegram.

- Butuh `mcp[cli]` (FastMCP) dan `gh` CLI yang sudah login.
- Token Telegram **tidak** ikut repo. Salin `telegram.token.example` → `telegram.token`, atau set env `TELEGRAM_BOT_TOKEN_WHATSVAULT`.
- Env opsional: `WV_REPO`, `WV_TELEGRAM_CHANNEL` (default `@whatsvault_ch`), `WV_TELEGRAM_TOKEN_FILE`.

Registrasi di `~/.config/opencode/opencode.json`:

```jsonc
{
  "mcp": {
    "servers": {
      "whatsvault-release": {
        "type": "local",
        "command": ["python3", "/path/to/opencode-nyong/mcp/whatsvault-release/server.py"]
      }
    }
  }
}
```

## Instalasi

Lihat **[INSTALL.md](./INSTALL.md)** — langkah yang bisa dieksekusi langsung oleh agent setelah repo di-clone.

## Lisensi

Skill bersumber dari berbagai pihak (bawaan opencode, paket komunitas, dan tulisan sendiri). Perhatikan lisensi masing-masing skill bila didistribusikan ulang. `plantuml-skill` dan sebagian skill lain menyertakan `LICENSE` di foldernya.
