# Rules.A.md — Peta 15 `AGENTS.md` di SNXX

Dokumen ini menjelaskan fungsi 15 file `AGENTS.md` yang ada di repo `/home/nhsec/snxx`.

File ini **bukan pengganti** `AGENTS.md`, bukan persona, dan tidak mengubah perilaku runtime. Ini hanya peta referensi untuk memahami kontrak kerja per area.

---

## 1. Cara kerja 15 file ini

Ke-15 file tersebut adalah satu pohon konteks:

```text
AGENTS.md                         ← konstitusi repo + peta
├── agent/AGENTS.md               ← kontrak core agent
├── apps/desktop/AGENTS.md        ← kontrak desktop
│   └── apps/desktop/src/AGENTS.md
├── cron/AGENTS.md                ← cron + kanban
├── gateway/AGENTS.md             ← messaging gateway
├── plugins/AGENTS.md             ← plugin system
├── pm/AGENTS.md                  ← dependency/environment
├── skills/AGENTS.md              ← skill authoring + curator
├── snxx_cli/AGENTS.md            ← CLI, config, update, profiles
├── snxx_platform/AGENTS.md       ← machine facts
├── tests/AGENTS.md               ← aturan test
├── tools/AGENTS.md               ← tool registry/toolsets
├── tui_gateway/AGENTS.md         ← TUI + JSON-RPC backend
└── web/AGENTS.md                 ← dashboard
```

### Kapan aktif

- **Root `AGENTS.md`** selalu relevan.
- **File area** relevan saat pekerjaan masuk ke area tersebut.
- Contoh chain:

```text
cwd = /home/nhsec/snxx
  → AGENTS.md

cwd = /home/nhsec/snxx/gateway
  → AGENTS.md + gateway/AGENTS.md

cwd = /home/nhsec/snxx/apps/desktop/src
  → AGENTS.md + apps/desktop/AGENTS.md + apps/desktop/src/AGENTS.md
```

Jadi tidak semua 15 file dimuat sekaligus. Yang dimuat adalah **root + area yang sedang dipakai**.

### Kenapa dipecah

Root `AGENTS.md` dibatasi **12k karakter**, dan satu chain root-to-area dibatasi **30k karakter**. Tujuannya:

- aturan global tetap terbaca;
- detail tiap area tetap panjang dan spesifik;
- context tidak membengkak;
- aturan area tidak saling bertabrakan.

---

## 2. Penjelasan per file

### 1. `AGENTS.md` — konstitusi repo

**Mengatur:** semua area.

**Isi utama:**

- Apa itu SNXX: satu agent core yang dipakai CLI, gateway, TUI, dan desktop.
- Dua invariant terbesar:
  - **prompt caching tidak boleh rusak**;
  - **core tetap narrow waist, capability lewat plugin/skill**.
- Contribution rubric: perubahan seperti apa yang diterima/ditolak.
- Struktur repo dan pola facade + sibling.
- Aturan global:
  - jangan hardcode `~/.snxx`;
  - profile scope;
  - dependency pinning;
  - commit/PR;
  - test.
- Routing table ke 14 area.

**Aktif saat:** selalu, saat bekerja di repo ini.

**Kalau diabaikan:** perubahan bisa merusak cache, menambah tool core tanpa alasan, atau membuat kode bocor antar-profile.

---

### 2. `agent/AGENTS.md` — kontrak core agent

**Mengatur:** `run_agent.py`, `agent/`.

**Isi utama:**

- `AIAgent` sebagai facade.
- Turn loop: `conversation_loop.py` + `turn_*.py`.
- Message-flow invariant:
  - system prompt harus byte-stable;
  - role harus bergantian;
  - skill slash command masuk sebagai user message;
  - subdirectory `AGENTS.md` masuk sebagai hint di tool result.
- Compression: satu-satunya cache break yang sah.
- Resolusi model/provider.
- i18n.
- Memory, context engine, curator.
- Test agent.

**Aktif saat:** bekerja di `agent/`, turn loop, prompt builder, compression, model routing, atau memory.

**Kalau diabaikan:** prompt cache rusak, role alternation kacau, compression salah, atau memory flush masuk ke profile yang salah.

> Catatan: penjelasan ini memakai versi `HEAD`. Di working tree saat dokumen ini dibuat, `agent/AGENTS.md` sudah berubah menjadi `Assistant Operating Specification`, bukan kontrak agent. Itu perlu di-restore kalau tidak sengaja.

---

### 3. `apps/desktop/AGENTS.md` — kontrak desktop

**Mengatur:** Electron desktop.

**Isi utama:**

- Tiga pihak dengan authority berbeda:
  - Electron menguasai mesin;
  - renderer menguasai tampilan;
  - backend menguasai session, tool, model.
- State harus disimpan di pemiliknya.
- Identity session/profile tidak boleh tercampur.
- Server truth itu cache, bukan milik renderer.
- Pindah profile/connection itu “re-home”, bukan restart.
- Guest content tidak boleh membuka browser/OS sendiri.
- Compatibility dengan backend lama.
- Performance dan fokus user.

**Aktif saat:** mengubah aplikasi desktop, state renderer, lifecycle Electron, atau integrasi backend.

**Kalau diabaikan:** profile bleed, state kacau, fokus user diambil background event, atau celah keamanan di preview/iframe.

---

### 4. `apps/desktop/src/AGENTS.md` — kontrak backend desktop

**Mengatur:** `apps/desktop/src/`.

**Isi utama:**

- Desktop local execution harus lewat gateway kanonik.
- Satu gateway multiplexing owner per home.
- Ticket/auth WebSocket.
- Slash palette:
  - command desktop diambil dari registry Python;
  - extension/skill tidak boleh disembunyikan.
- Bot Mode:
  - satu bot = satu canonical “Bot Chat”;
  - identitas berdasarkan `(profile, title)`, bukan session-id pointer.
- Free-tier surfaces.

**Aktif saat:** mengubah frontend desktop, slash palette, Bot Mode, atau integrasi gateway lokal.

**Kalau diabaikan:** desktop bisa membuat gateway duplikat, Bot Chat pecah, atau skill hilang dari palette.

---

### 5. `cron/AGENTS.md` — cron + kanban

**Mengatur:** `cron/`, `snxx_cli/kanban*.py`, `tools/kanban*`.

**Isi utama:**

- Cron:
  - job store + scheduler;
  - format schedule;
  - watchdog;
  - catch-up window;
  - tick lock;
  - headless tick tidak boleh spawn gateway;
  - ticker harus bind profile scope;
  - ownership per home, bukan per proses.
- Kanban:
  - board = hard isolation;
  - tenant = soft namespace;
  - dispatcher;
  - worker liveness berdasarkan `(pid, start_time)`;
  - notifikasi lewat profile pemilik task.

**Aktif saat:** mengubah scheduled jobs, dispatcher, kanban, atau worker multi-agent.

**Kalau diabaikan:** job dobel/miss, profile lain ketiban state, worker hantu, atau notifikasi dikirim lewat bot yang salah.

---

### 6. `gateway/AGENTS.md` — messaging gateway

**Mengatur:** `gateway/`, adapter Telegram/Discord/Slack/etc.

**Isi utama:**

- Facade `run.py` + fase `run_*.py` + session + slash mixin + adapter.
- Dua message guard:
  - base adapter;
  - runner.
- Streaming contract:
  - frame harus prefix-stable;
  - final ditentukan consumer;
  - interim send harus ditandai;
  - reconcile dengan edit, bukan send baru.
- Background process notification.
- Gateway lifecycle vs desktop.
- Profile scope:
  - identitas inbound event;
  - intake adapter vs delivery adapter;
  - token lock;
  - scoped env harus fail closed;
  - scope di-bind per aktivitas, bukan hanya per turn.

**Aktif saat:** mengubah adapter, delivery, message guard, streaming, atau perilaku multi-profile.

**Kalau diabaikan:** pesan dobel, stream freeze, allowlist bocor antar-profile, bot salah membalas, atau memory masuk ke profile default.

---

### 7. `plugins/AGENTS.md` — plugin system

**Mengatur:** `plugins/`, plugin catalog.

**Isi utama:**

- Plugin tidak boleh mengubah core.
- Jenis plugin: general, memory, model provider, context engine, image-gen, platform adapter.
- Plugin catalog: YAML + SHA pin.
- `plugins.isolation: host` untuk menjalankan plugin user di proses terpisah.
- Native compatibility contract: additive, bukan version literal.
- Internal import path bukan API publik.

**Aktif saat:** membuat/mengubah plugin, catalog entry, atau host boundary.

**Kalau diabaikan:** core jadi penuh hardcode plugin, supply-chain tidak terkontrol, atau plugin lama patah tanpa migrasi.

---

### 8. `pm/AGENTS.md` — dependency dan environment

**Mengatur:** `pm/`, `pyproject.toml`, environment.

**Isi utama:**

- Semua dependency punya upper bound.
- Git URL pakai commit SHA.
- GitHub Actions pakai SHA + komentar versi.
- Setelah ubah `pyproject.toml`: `snxx pm lock`, commit `uv.lock`.
- Jangan pakai raw `pip`/`uv` untuk environment SNXX.
- PM yang membangun/memperbaiki environment.
- Release-age check hanya untuk dependency SNXX saat lock.

**Aktif saat:** mengubah dependency, lockfile, build environment, atau packaging.

**Kalau diabaikan:** supply-chain compromise, lock tidak sinkron, environment rusak, atau build tidak reproducible.

---

### 9. `skills/AGENTS.md` — skill authoring

**Mengatur:** `skills/`, `optional-skills/`, curator.

**Isi utama:**

- Dua surface:
  - `skills/` = built-in, aktif default;
  - `optional-skills/` = berat/niche, install manual.
- Frontmatter: `name`, `description`, `platforms`, `metadata.snxx.*`.
- Authoring standards:
  - description ≤ 60 karakter;
  - pakai nama tool native SNXX;
  - platform gating sesuai script;
  - author manusia dulu;
  - urutan section standar;
  - script/reference/template;
  - test di `tests/skills/`.
- Curator: archive skill agent yang stale, tidak pernah delete.

**Aktif saat:** membuat, mengubah, meng-install, atau mereview skill.

**Kalau diabaikan:** daftar skill membengkak, skill Linux jalan di Windows, atau skill dibuat tapi tidak pernah teruji.

---

### 10. `snxx_cli/AGENTS.md` — CLI, config, update, profile

**Mengatur:** `cli.py`, `snxx_cli/`.

**Isi utama:**

- Arsitektur CLI: `SnxxCLI` + mixin + sibling.
- Slash command registry:
  - `COMMAND_REGISTRY` sumber tunggal;
  - tidak ada `elif` ladder.
- Config:
  - `DEFAULT_CONFIG`;
  - `.env` hanya secrets;
  - satu writer `atomic_config_write`;
  - tiga loader berbeda.
- Skin engine: data-only.
- Update pipeline: snapshot → apply → restart → verify.
- Profiles:
  - island terpisah;
  - clone;
  - multiplex;
  - profile scope;
  - service install per platform.

**Aktif saat:** mengubah CLI, slash command, config, skin, updater, atau profil.

**Kalau diabaikan:** command tidak konsisten antar-surface, config korup, update setengah jalan, atau profile saling bocor.

---

### 11. `snxx_platform/AGENTS.md` — machine facts

**Mengatur:** `snxx_platform/`.

**Isi utama:**

- Satu sumber untuk:
  - OS family;
  - arsitektur;
  - CPU;
  - WSL/container/Termux.
- Fakta di-cache per proses dan **tidak membaca env**.
- Bedakan:
  - control host;
  - terminal execution target;
  - desktop client.
- Resolver executable ada di `snxx_platform/resolver/`.
- Lookup tidak boleh install/download/start apa pun.

**Aktif saat:** menambah deteksi host, resolver binary, atau resource lookup.

**Kalau diabaikan:** deteksi host salah di ARM/WSL, path binary salah, atau test platform gagal.

---

### 12. `tests/AGENTS.md` — aturan test

**Mengatur:** semua test.

**Isi utama:**

- Selalu `scripts/run_tests.sh`, bukan `pytest` langsung.
- Test environment terisolasi.
- Flake policy.
- Placement test mengikuti source tree.
- Test tidak boleh menulis ke `~/.snxx/`.
- Jangan fake OS; pakai `@pytest.mark.platforms(...)`.
- Jangan bikin change-detector test.
- Jangan membaca source code di test; test behaviour.

**Aktif saat:** menambah atau mengubah test.

**Kalau diabaikan:** test hijau lokal tapi merah di CI, test rapuh saat refactor, atau platform tidak teruji.

---

### 13. `tools/AGENTS.md` — tool model

**Mengatur:** `tools/`, `toolsets.py`, `model_tools.py`.

**Isi utama:**

- Registry dan discovery.
- Menambah core tool hanya kalau benar-benar perlu.
- Toolset adalah gate exposure.
- Schema tidak boleh menyebut tool dari toolset lain.
- `check_fn` hanya untuk reachability/opt-in, bukan surface.
- Path pakai `get_snxx_home()` / `display_snxx_home()`.
- Backend tool: terminal, browser, MCP, TTS.
- Spawn env harus lewat satu builder.
- Delegation: leaf/orchestrator, background, stop fan-out.
- Surface capability milik session, bukan process env.

**Aktif saat:** menambah/mengubah tool, toolset, backend, atau delegation.

**Kalau diabaikan:** tool bloat, model hallucinate tool yang tidak ada, credential profile bocor, atau child process jadi orphan.

---

### 14. `tui_gateway/AGENTS.md` — TUI + backend JSON-RPC

**Mengatur:** `tui_gateway/`, `ui-tui/`, dan backend Desktop/dashboard.

**Isi utama:**

- Process model: Node/Ink ↔ stdio JSON-RPC ↔ Python.
- Transport:
  - method call;
  - server request;
  - event.
- Contract Python → TypeScript digenerate; jangan drift.
- Profile scope di RPC:
  - satu proses bisa melayani banyak profile;
  - method harus `_profile_scoped`.
- Subagent snapshot.
- Slash flow.
- Canonical projection.

**Aktif saat:** mengubah TUI, JSON-RPC, event, atau backend yang dipakai Desktop/dashboard.

**Kalau diabaikan:** Desktop/TUI/dashboard patah, contract tidak sinkron, profile salah, atau server request menggantung.

---

### 15. `web/AGENTS.md` — dashboard

**Mengatur:** `web/`, `snxx_cli/web_routers/`.

**Isi utama:**

- Dashboard meng-embed **TUI asli** lewat PTY.
- Jangan menulis ulang chat/composer di React.
- `dashboard` vs `serve` adalah surface berbeda.
- Auth REST dan WebSocket pakai token yang sama.
- Router satu file per surface.
- Test Python vs vitest dipisah.

**Aktif saat:** mengubah dashboard, web router, PTY bridge, atau frontend web.

**Kalau diabaikan:** muncul dua implementasi chat, auth tidak konsisten, atau dashboard dan desktop saling rusak.

---

## 3. Ringkasan pembagian

| Lapisan | File | Fungsi |
|---|---|---|
| Global | `AGENTS.md` | konstitusi, invariant, routing |
| Core runtime | `agent/`, `tools/`, `gateway/`, `cron/`, `plugins/` | loop, tool, messaging, job, plugin |
| Surface | `cli.py`/`snxx_cli/`, `tui_gateway/`, `web/`, `apps/desktop/` | cara agent dipakai |
| Platform | `pm/`, `snxx_platform/` | dependency dan fakta mesin |
| Capability | `skills/` | authoring dan lifecycle skill |
| Verification | `tests/` | cara membuktikan perilaku |

---

## 4. Contoh rantai baca

### Menambah tool core

```text
AGENTS.md
  → tools/AGENTS.md
  → tests/AGENTS.md
  → snxx_cli/AGENTS.md   (setup/config, kalau perlu)
  → agent/AGENTS.md      (kalau menyentuh loop)
```

### Memperbaiki gateway

```text
AGENTS.md
  → gateway/AGENTS.md
  → tests/AGENTS.md
  → tui_gateway/AGENTS.md   (kalau menyentuh RPC/desktop)
```

### Menambah skill

```text
AGENTS.md
  → skills/AGENTS.md
  → tests/AGENTS.md
```

### Mengubah desktop

```text
AGENTS.md
  → apps/desktop/AGENTS.md
  → apps/desktop/src/AGENTS.md
  → tui_gateway/AGENTS.md
  → tests/AGENTS.md
```

---

## 5. Yang penting dipahami

- `AGENTS.md` adalah **project context**, bukan persona.
- `SOUL.md` adalah identitas agent.
- 15 file ini tidak semuanya dimuat sekaligus.
- Root selalu relevan; file area relevan sesuai pekerjaan.
- Tujuannya bukan mengecilkan aturan, tapi menempatkan aturan di area yang tepat.

---

## 6. Catatan status saat dokumen ini dibuat

- `agent/AGENTS.md` di working tree berisi `Assistant Operating Specification`, bukan kontrak agent yang normal.
- Versi yang dijelaskan di dokumen ini adalah versi `HEAD`.
- Jika perubahan itu tidak sengaja, restore dengan:

```bash
git show HEAD:agent/AGENTS.md > agent/AGENTS.md
```
