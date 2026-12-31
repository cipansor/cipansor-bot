# cipansor-bot — sumber kebenaran armada automation

Repo ini memegang **kode dan prompt** armada automation Yayasan Pesantren
Cipansor. Automation OpenHands mengambil plugin ini **saat run berjalan**
(`plugin-spec`, `entrypoint.runner: "script"`), jadi yang ada di sini adalah
yang benar-benar dijalankan — tidak ada tarball, tidak ada prompt yang disalin
ke tempat lain, dan tidak ada teks yang bisa menyimpang dari repo.

Repo `cipansor/cipansor` memegang **pemicunya** (GitHub Actions: jembatan
triase, `pr-lifecycle`, sapuan) dan **skrip deploy** yang membuat/memperbarui
automation dari repo ini. Pembagian itu keputusan #927.

## Isi

| Berkas | Isi |
|---|---|
| `.plugin/plugin.json` | Manifest plugin-spec: entrypoint, profil agent, skema config |
| `runner/main.py` | Runner: pilih prompt, klaim target dispatch, clone repo, jalankan conversation |
| `runner/dispatch_target.py` | Klaim target dari KV automation (`POST /dispatch` tidak membawa body) |
| `runner/setup.sh` | Pasang SDK OpenHands sebelum entrypoint |
| `prompts/triase.md` | Prompt triase issue |
| `prompts/gerbang.md` | Prompt gerbang tinjau PR |
| `tests/test_prompts.py` | Kontrak prompt: berkas hasil, tanpa token, tanpa tulis langsung |

`prompts/*.md` diturunkan dari blok yang sudah teruji di
`cipansor/cipansor` (`scripts/deploy-sdlc-agents.py`: BODY, ANGGARAN WAKTU,
tail SDLC 15/18), dengan penulis PR = `analisaperlengkapan` dan komunikator =
`cipansor-bot`.

## Kontrak hasil (agen tanpa token)

Kedua prompt dibuka dengan `<!-- sdlc:hasil-json -->`. Penanda itu dibaca runner
di `cipansor/cipansor` (`.github/scripts/sdlc-agent.py`): agen **tidak** diberi
token GitHub, dan hasil kerjanya ditulis ke satu berkas JSON di path `- hasil:`
pada blok `## Dispatch Target`. Runner memvalidasi lalu mengirimkannya dengan
akun `cipansor-bot`:

```json
{
  "reaksi": "eyes",
  "label": {"tambah": ["bug"], "hapus": ["question"]},
  "komentar": {"badan": "…", "penanda": "<!-- sdlc:triase -->"},
  "body": "…",
  "tutup": false,
  "lain": [{"sasaran": "issue", "nomor": 17, "label": {"tambah": ["priority:high"]}}],
  "tinjauan": {"putusan": "APPROVE", "badan": "…"}
}
```

Tanpa penanda itu, runner memakai mode lama (agen memegang token sendiri). Jadi
prompt di sini dan runner di sana bisa merge dalam urutan apa pun: begitu prompt
di `main` membawa penanda, run berikutnya memakai mode hasil.

## Satu run

1. Pemicu: `POST /api/automation/v1/{id}/dispatch` dari GitHub Actions (triase)
   atau tombol/jadwal di OpenHands.
2. Layanan automation mengambil plugin ini pada `ref` yang dipakai saat
   automation dibuat, menjalankan `runner/setup.sh`, lalu `python3 runner/main.py`.
3. Runner membaca `config.task`, memuat `prompts/<task>.md`, dan untuk triase
   mengklaim target yang diantrekan jembatan (`triage-target-*` →
   `triage-run-<run_id>`) lalu menambahkan blok `## Dispatch Target`.
4. Runner memastikan `cipansor/cipansor` ada di sandbox (memakai clone platform
   bila ada, kalau tidak meng-clone sendiri) dan menambahkan blok `## Repositori`.
5. Conversation dijalankan lewat SDK (`OpenHandsCloudWorkspace` +
   `automation_conversation_kwargs`), lalu `__exit__` mengirim callback
   `COMPLETED`. Kegagalan sebelum itu mengirim callback `ERROR`.

Gerbang tidak memakai target dispatch: ia memilih sendiri satu PR yang
`requested_reviewers` memuat `cipansor-bot` dan head-nya belum punya review
berpenanda `<!-- sdlc:gerbang:` (aturan `SASARAN` di prompt-nya).

## Rahasia yang dibutuhkan (akun OpenHands, Settings → Secrets)

| Nama | Dipakai oleh | Isi |
|---|---|---|
| `GITHUB_BOT_TOKEN` | clone repo, komentar, label, review, reaction | PAT akun `cipansor-bot`, scope `repo` |

Ini **secret akun OpenHands** (Settings → Secrets), bukan token yang tertanam
di sandbox percakapan: automation berjalan di sandbox lain dan hanya membaca
secret akun.

Satu akun cukup karena armada **tidak pernah** membuat issue, membuat pull
request, atau push commit — itu pekerjaan manusia pemilik repo. Aturannya
mekanis: GitHub menolak review pada PR yang dibuat akun yang sama, jadi PR
buatan `cipansor-bot` tidak akan pernah bisa ditinjau gerbang. Automation yang
kelak membuat PR (mis. `Tiket jadi PR`) butuh PAT akun penulis tersendiri.

Klaim target dispatch **tidak** butuh kunci akun. Layanan automation menyuntik
`AUTOMATION_KV_TOKEN` (dan `AUTOMATION_API_URL`) ke setiap run, ter-scope ke
automation itu sendiri; runner memakainya untuk membaca `triage-run-<run_id>`
lalu mengklaim `triage-target-<n>`. Tanpa token itu run gagal-tertutup.

## Mengubah perilaku

- **Prompt**: sunting `prompts/<task>.md`, commit, lalu jalankan deploy dengan
  `ref` baru (atau `ref: main` bila automation memakai branch). Automation
  membaca repo saat run, jadi perubahan prompt berlaku pada run berikutnya.
- **Runner**: sunting `runner/`, commit, uji dengan satu dispatch manual pada
  issue/PR percobaan sebelum membiarkan pemicu otomatis menyala.

## Batas

- Tidak ada rahasia di repo ini. Jangan pernah menambahkan token.
- Automation tidak membuat issue, PR, atau commit; kalau sebuah prompt baru
  membutuhkannya, akun penulisnya harus berbeda dari `cipansor-bot`.
- Jangan menaruh logika pemicu di sini: pemicu hidup di `cipansor/cipansor`.
