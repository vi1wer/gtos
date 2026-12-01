<p align="center">
  <img src="website/static/img/gtos-clover.png" alt="GT/OS" width="96" height="96">
</p>

<h1 align="center">GT/OS</h1>

<p align="center">
  <strong>A desktop OS you can actually download and boot</strong><br>
  Own Start menu · Dock · Settings · Store · on Alpine · Qt 6<br>
  by Glukhov Mikhail
</p>

<p align="center">
  <a href="https://github.com/vi1wer/gtos/releases/latest"><img src="https://img.shields.io/github/v/release/vi1wer/gtos?label=latest&color=3be182" alt="Latest release"></a>
  <a href="https://github.com/vi1wer/gtos/releases"><img src="https://img.shields.io/github/downloads/vi1wer/gtos/total?color=1a2a24" alt="Downloads"></a>
  <a href="https://github.com/vi1wer/gtos/stargazers"><img src="https://img.shields.io/github/stars/vi1wer/gtos?style=flat&color=3be182" alt="Stars"></a>
  <img src="https://img.shields.io/badge/boot-BIOS%20%2B%20UEFI-143028" alt="BIOS+UEFI">
  <img src="https://img.shields.io/badge/platform-x86__64-0e1816" alt="x86_64">
  <img src="https://img.shields.io/badge/UI-Qt%206%20%2F%20QML-143028" alt="Qt 6">
</p>

<p align="center">
  <a href="https://vi1wer.github.io/gtos/"><strong>Website</strong></a>
  ·
  <a href="https://github.com/vi1wer/gtos/releases/latest"><strong>Download ISO</strong></a>
  ·
  <a href="https://vi1wer.github.io/gtos/blog/"><strong>Blog</strong></a>
  ·
  <a href="https://github.com/vi1wer/gtos/discussions"><strong>Discussions</strong></a>
</p>

<p align="center">
  <img src="website/static/img/gtos-desktop-shot.jpg" alt="GT/OS desktop" width="920">
</p>

---

## Why GT/OS?

Most “custom desktops” are skins. **GT/OS is the whole system**: Start, dock, Settings, Control Center, Store, Files, updates, installer — shipped as a bootable ISO.

If you like indie OS projects, QEMU demos, or want a Russian-made desktop stack on Alpine + Qt 6 — star the repo and try the live ISO.

| | |
|---|---|
| **Latest** | **1.6.2** |
| **Architecture** | x86_64 |
| **Base** | Linux (Alpine) + custom initrd |
| **Shell** | Qt 6 / QML |
| **Boot** | BIOS + UEFI |
| **Author** | Glukhov Mikhail |

## 60-second try

```bash
# Download latest ISO from Releases, then:
# Windows / Linux host with QEMU:
python run.py
```

Or write the ISO to USB (Ventoy / Rufus) and boot a real PC.

## Features

- **Desktop shell** — Start, dock, virtual desktops, notifications, Alt+Tab, Win+V clipboard
- **Apps** — Files, Browser, Terminal, Gallery, Weather, Media, Store, Document Viewer
- **Daily PC** — displays, printers (CUPS), WireGuard VPN, camera, hibernate
- **Windows apps** — launch `.exe` via Wine (glibc root on the data disk)
- **System** — Settings, Control Center, Updates, Security, Recovery & backups
- **UEFI + BIOS** — official ISO without requiring Ventoy
- **HiDPI** — 100% / 125% / 150% / 200%
- **Verified images** — `.sha256` next to every ISO

## Download

**[→ GT/OS 1.6.2 (latest)](https://github.com/vi1wer/gtos/releases/latest)**

```bash
sha256sum -c GTOS-1.6.2-x86_64.iso.sha256
```

| Release | File |
|---------|------|
| **1.6.2 (current)** | [`GTOS-1.6.2-x86_64.iso`](https://github.com/vi1wer/gtos/releases/tag/v1.6.2) |
| 1.6.1 | [`GTOS-1.6.1-x86_64.iso`](https://github.com/vi1wer/gtos/releases/tag/v1.6.1) |
| Archive | [All releases](https://github.com/vi1wer/gtos/releases) |

## Install

1. Download the ISO and its `.sha256`.
2. Write to USB (Ventoy, Rufus, or balenaEtcher).
3. Boot from USB (**UEFI or Legacy**).
4. Live session → **Start → Install GT/OS**.

## System requirements

| | Minimum | Recommended |
|---|---|---|
| CPU | 64-bit x86 | dual-core+ |
| RAM | 4 GB | 8 GB+ |
| Disk (install) | 16 GB | 32 GB+ |
| Display | 1280×720 | 1920×1080 |
| Firmware | BIOS or UEFI | UEFI |

## Sharing (low effort)

Ready-to-paste posts (RU/EN): [`docs/share-kit.md`](docs/share-kit.md).

When you publish a **GitHub Release**, an Action opens an **Announcements** Discussion automatically — no manual changelog post needed.

## Build from source

```bash
python build.py
python make_iso.py --version 1.6.2
python run.py

# After QML / assets changes
python refresh_ui.py
python run.py

# Local site
python website/app.py   # http://127.0.0.1:5050
```

### Repository layout

```
qml/          Desktop shell (Main.qml)
src/          gt-shell (C++ / Qt bridge)
scripts/      Installer, store, session helpers
website/      Product site
assets/       Wallpapers, fonts, Openbox theme
build.py      Rootfs / initrd builder
make_iso.py   BIOS + UEFI ISO (+ SHA256)
run.py        QEMU launcher
```

## Community

- Site: [vi1wer.github.io/gtos](https://vi1wer.github.io/gtos/)
- Blog & changelog on the site
- [GitHub Discussions](https://github.com/vi1wer/gtos/discussions) — questions, ideas, screenshots
- Issues — bugs and feature requests

**Liked it?** A ⭐ on GitHub helps more people find GT/OS than any ad.

## License

Copyright © 2026 Glukhov Mikhail. All rights reserved.  
See [LICENSE](LICENSE).

---

<p align="center">GT/OS · Glukhov Mikhail · <a href="https://github.com/vi1wer/gtos">Star the repo</a></p>
