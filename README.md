# CyberLib · UZ / EN

[![Release](https://img.shields.io/github/v/release/Sun-del345/CyberLib?color=7656cf)](https://github.com/Sun-del345/CyberLib/releases/latest)
![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776ab)
![Linux](https://img.shields.io/badge/Linux-Bash%20%7C%20Zsh-16856a)
![Languages](https://img.shields.io/badge/UI-UZ%20%7C%20EN-7656cf)

**Muallif / Author:** [@Sun-del345](https://github.com/Sun-del345) · [Contributors](https://github.com/Sun-del345/CyberLib/graphs/contributors)

CyberLib — terminal tarixingizdan shaxsiy buyruqlar kutubxonasini tuzadigan
ikki tilli dastur. Buyruqlarni nomi yoki vazifasi bo‘yicha qidiring,
darslarga ajrating va testlar yordamida takrorlang.

CyberLib turns your saved shell history into a searchable terminal reference.
Browse commands by category, read local help, organize study collections
and review missed quiz questions in Uzbek or English.

![Command library, usage statistics and bilingual preview with sample data](docs/library.png)

<details>
<summary>Test oynasi / Quiz preview</summary>

![CyberLib quiz in Uzbek with sample data](docs/quiz.png)

</details>

## O‘rnatish / Installation

[ZIP faylni yuklab oling / Download the latest ZIP](https://github.com/Sun-del345/CyberLib/releases/latest/download/CyberLib.zip)

Arxivni ochib, `install.sh`
joylashgan papkada o‘z hisobingizdan bajaring.
Extract the archive and run these commands
in the directory containing `install.sh` as your own user.

```sh
sh install.sh
~/.local/bin/cyberlib
```

`sudo` ishlatmang. O‘rnatish uchun internet va `python3-venv` kerak.
Nusxalash uchun X11 da `xclip`, Wayland da `wl-clipboard` kerak.
`~/.local/bin` PATH ichida bo‘lsa, `cyberlib` deb oching.
Buyruqni tanlab `Manual` yoki `M` ni bosing. Lokal yordam uchun ayrim
dasturlarda `man-db` va tegishli qo‘llanma o‘rnatilgan bo‘lishi kerak.

Do not use `sudo`. Setup needs internet access and Python venv support.
Clipboard support uses `xclip` on X11 or `wl-clipboard` on Wayland.
Run `cyberlib` directly if `~/.local/bin` is on PATH.
Select a command and click `Manual` or press `M` for local help. Some commands
require `man-db` and their installed manual pages. Use `Esc` to return.

## Tugmalar / Keyboard shortcuts

| Key | O‘zbekcha | English |
| --- | --- | --- |
| `/` | Qidirish | Search |
| `Tab` | Panel almashtirish | Switch panes |
| `Enter` | Tafsilotlar | Details |
| `M` | Mahalliy qo‘llanma | Local manual |
| `H` | Tarixdan qidirish | Search history |
| `Ctrl+G` | Tarixdagi takrorlarni guruhlash | Group history duplicates |
| `+` / `E` | Qo‘shish / tahrirlash | Add / edit |
| `Ctrl+S` | Saqlash | Save edits |
| `S` / `P` | Statistika / daraja | Stats / progress |
| `T` / `W` | Test / xatolarni takrorlash | Quiz / review mistakes |
| `B` / `N` | Darslar / izohlar | Collections / notes |
| `L` / `R` | Til / tarixni yangilash | Language / refresh history |
| `Esc` / `Q` | Orqaga / chiqish | Back / quit |

## Ma’lumotlar / Data

Dastur faqat joriy foydalanuvchining `~/.bash_history` va `~/.zsh_history`
fayllaridagi tanilgan buyruqlarni oladi. Tarix bo‘sh bo‘lsa, `+` orqali
buyruq qo‘shing. `R` tarixni yangilaydi, `L` tilni o‘zgartiradi.
Shaxsiy ma’lumotlar `~/.local/share/cyberlib/library.sqlite` ichida saqlanadi.
Tarixni ko‘rsatganda ayrim maxfiy qiymatlar ko‘rinishi mumkin. Faqat asl ZIP faylni ulashing.

The app reads recognized commands from the current user's saved Bash and Zsh histories.
An empty history starts with an empty list. Use `+` to add commands, `R` to refresh
and `L` to change language. Your local database is in `~/.local/share/cyberlib/library.sqlite`.
History views and clipboard content may contain secrets. Share only the original ZIP.
