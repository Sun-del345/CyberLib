import argparse
import asyncio
import json
import os
import re
import sqlite3
import subprocess
from collections import Counter
from datetime import date
from pathlib import Path

from rich.text import Text
from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Input, OptionList, Select, Static
from yangila import groups, identify
from study import Study, rank, levels

ROOT = Path(__file__).resolve().parent
EN = dict(zip(groups, [
    "Files and directories", "Text and shell", "Linux administration", "Network and VPN",
    "Remote access", "HTTP and downloads", "Development and Git", "Containers and VMs",
    "Android", "Network and OSINT", "Web security", "Windows and AD", "Passwords and crypto",
    "File and binary analysis", "Databases and NFS", "Security labs"
], strict=True))
WORDS = {}
for line in (ROOT / "lugat.txt").read_text().splitlines():
    names, uz, en = line.split("|")
    for name in names.split():
        WORDS[name] = uz, en

ACTIONS = dict(x.split(":") for x in (
    "clone:Nusxalash install:O‘rnatish i:O‘rnatish update:Yangilash link:Interfeyslar "
    "compose:Konteynerlar run:Ishga_tushirish enable:Avtoyuklash status:Holat start:Boshlash "
    "route:Marshrutlar rm:O‘chirish stop:To‘xtatish log:Tarix restart:Qayta_boshlash "
    "remote:Masofaviy_manzillar images:Tasvirlar a:Manzillar addr:Manzillar"
).split())
FIELDS = ("uz", "en", "syntax", "examples", "tags", "notes")
EXAMPLES = {"find": ("find [path] [expression]", 'find . -name "*.txt"; find . -type d'),
            "ls": ("ls [options] [path]", "ls -la"), "pwd": ("pwd", "pwd"),
            "mkdir": ("mkdir [directory]", "mkdir demo"), "git status": ("git status", "git status -s")}

def norm(text):
    return re.sub(r"['‘’ʻʼ`]", "", text.casefold())

SENSITIVE = re.compile(
    r"(?i:password|passwd|passphrase|secret|token|api[_-]?key|authorization|cookie|"
    r"bearer\s|://[^/\s]+@|--(?:user|pass|auth|header|data)|(?:ghp_|github_pat_|sk-|AKIA)\w+)"
    r"|(?:^|\s)-(?:p|P|u|H|b|d|W|A|U)\S*")

# Short options are command-specific. Never apply these exceptions to a
# second command in a pipeline, a substitution or an embedded script.
PUBLIC_FLAGS = {
    "mkdir": {"-p"}, "ls": {"-d", "-h", "-A", "-U", "-p"},
    "find": {"-path", "-print", "-print0", "-depth", "-delete", "-perm", "-user", "-type", "-H", "-P"},
    "grep": {"-A", "-H", "-b"}, "cat": {"-b"}, "cp": {"-p", "-u", "-P"},
    "mv": {"-u"}, "rm": {"-d"}, "du": {"-d", "-b"}, "df": {"-P"},
    "file": {"-b", "-p"}, "strings": {"-d"}, "objdump": {"-d"},
    "base64": {"-d"}, "ps": {"-p", "-u", "-U", "-A"}, "pgrep": {"-u", "-P"},
    "date": {"-d", "-u"}, "unzip": {"-d", "-p"}, "ntpdate": {"-u"},
    "docker compose": {"-d", "-p"}, "docker-compose": {"-d", "-p"},
    "ssh": {"-p"}, "python3": {"-u", "-b"}, "python": {"-u", "-b"},
}
PRIVATE_VALUE = re.compile(
    r"""(?i)(?<!\S)(--(?:password|passwd|token|api-key|secret|passphrase)(?:=|\s+))"""
    r"""(?:'[^']*'|"(?:\\.|[^"\\])*"|[^\s'"\\]+)(?=\s|$)""")

def display_line(name, line):
    if not SENSITIVE.search(line):
        return line
    if name == "cd" and not re.search(r"[`$<>=]|://", line):
        path, separator, rest = re.match(r"([^;&|]*)([;&|]*)(.*)", line).groups()
        return path + separator + " •••" if separator and SENSITIVE.search(rest) else line
    if re.search(r"[;&|`$<>]", line) or re.search(r"\s(?:-exec\w*|-ok\w*|-c|exec|run)\s", line):
        return name + "  •••"
    allowed = PUBLIC_FLAGS.get(name, set())
    # Check all remaining text after removing recognized options, including
    # possible secret markers inside a longer argument.
    shown = PRIVATE_VALUE.sub(r"\1•••", line)
    check = PRIVATE_VALUE.sub("", shown)
    check = " ".join(word for word in check.split() if word not in allowed)
    if SENSITIVE.search(check):
        return name + "  •••"
    return shown

def entries(data):
    custom = {n:r["cat"] for n,r in data["items"].items() if r["mine"]}
    for file in (".bash_history", ".zsh_history"):
        try:
            text = (Path.home() / file).read_text(errors="replace")
        except OSError:
            continue
        stamp = None
        for line in text.replace("\\\n", " ").splitlines():
            line = line.strip()
            if file == ".bash_history" and re.fullmatch(r"#\d{10}", line):
                stamp = int(line[1:])
                continue
            match = re.match(r"^: (\d{1,11}):\d+;", line)
            if match:
                stamp = int(match[1])
                line = line[match.end():].strip()
            day = date.fromtimestamp(stamp) if stamp else None
            stamp = None
            key = identify(line)
            if key:
                yield key, line, day
            elif custom:
                command = re.sub(r"^sudo\s+", "", line)
                for name, cat in custom.items():
                    if command == name or command.startswith(name + " "):
                        yield (name, cat), line, day
                        break

def usage(data, name):
    lines = []
    for (command, _), line, _day in entries(data):
        if command != name:
            continue
        line = display_line(name, line)
        lines.append("".join(c if c.isprintable() else " " for c in line))
    return lines[::-1]

def sync(data):
    counts = Counter()
    days = Counter()
    recent = {}
    for (name, cat), _, day in entries(data):
        if name in data["hidden"] and name not in data["items"]:
            continue
        if day:
            days[day] += 1
        counts[name] += 1
        recent.pop(name, None)
        recent[name] = None
        if name in data["items"] or name in data["hidden"]:
            continue
        base, _, action = name.partition(" ")
        uz, en = WORDS[base]
        if action:
            uz += " · " + ACTIONS.get(action, action).replace("_", " ")
            en += " · " + action
        syntax, examples = EXAMPLES.get(name, ("", ""))
        data["items"][name] = dict(cat=cat, uz=uz, en=en, syntax=syntax, examples=examples,
                                   tags="", notes="", fav=False, mine=False)
    return counts, list(reversed(recent)), days

def validate(data):
    def string(s):
        return isinstance(s, str) and (not s or s.isprintable())
    assert data["lang"] in ("uz", "en")
    for key in ("cats", "hidden"):
        assert isinstance(data[key], list) and all(string(x) and x.strip() for x in data[key])
    assert not set(data["cats"]).intersection(groups)
    for name, row in data["items"].items():
        assert string(name) and name.strip()
        assert row["cat"] in [*groups, *data["cats"]]
        assert all(string(row[k]) for k in FIELDS)
        assert all(isinstance(row[k], bool) for k in ("fav", "mine"))
        assert row.get("level", 0) in (0, 1, 2)
        assert isinstance(row.get("retry", False), bool)
        assert isinstance(row.get("lessons", []), list)
        assert all(string(x) and x.strip() and "," not in x for x in row.get("lessons", []))

# Only use --help for known system programs. Custom names are documentation
# lookups, never executable paths or shell commands.
HELP_PROGRAMS = frozenset("""
ls mkdir cp mv rm pwd touch find locate file chmod chown cat grep sort head tail
sed awk less du df date ps pgrep pstree id who whoami hostname tty watch seq
base64 strings objdump tar gzip git python3 apt dpkg ip ss curl wget nmap
docker systemctl openssl nano bash man which make adb tree
""".split())
BUILTINS = frozenset("cd source export exit history echo pwd".split())

def local_manual(name, width):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.+-]*(?: [A-Za-z0-9][A-Za-z0-9_.+-]*)*", name):
        return None
    base = name.split()[0]
    candidates = []
    if name in BUILTINS:
        candidates.append(("help " + name, ["/bin/bash", "--noprofile", "--norc", "-c", 'help "$1"', "bash", name]))
    if name in HELP_PROGRAMS:
        candidates.append((name + " --help", ["/usr/bin/" + name, "--help"]))
    for page in dict.fromkeys([name.replace(" ", "-"), base]):
        candidates.append(("man " + page, ["/usr/bin/man", "-P", "cat", "--", page]))
    if name != base and base in HELP_PROGRAMS:
        candidates.append((base + " --help", ["/usr/bin/" + base, "--help"]))
    env = {"PATH":"/usr/bin:/bin", "LANG":"C.UTF-8", "TERM":"dumb",
           "MANWIDTH":str(max(40, min(width, 120))), "NO_COLOR":"1"}
    for source, args in candidates:
        try:
            proc = subprocess.run(args, cwd="/", env=env, timeout=4, stdin=subprocess.DEVNULL,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        except (OSError, subprocess.TimeoutExpired):
            continue
        if proc.returncode or not proc.stdout.strip():
            continue
        body = proc.stdout.decode(errors="replace")
        body = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]|.\x08", "", body)
        return source, "".join(c for c in body.expandtabs() if c == "\n" or c.isprintable())
    return None


class Manual(ModalScreen):
    BINDINGS = [("escape", "dismiss"), ("q", "dismiss")]

    def __init__(self, command):
        super().__init__()
        self.command = command

    def compose(self):
        with Vertical(id="manual-panel"):
            yield Static(Text(self.command, style="bold cyan"), id="manual-title")
            with VerticalScroll(id="manual-scroll"):
                yield Static(self.app.t("Yuklanmoqda…","Loading…"), id="manual-text", markup=False)
            yield Static(self.app.t("↑↓  PgUp/PgDn  Ko‘rish    Esc  Orqaga",
                                    "↑↓  PgUp/PgDn  Scroll    Esc  Back"))

    def on_mount(self):
        self.query_one("#manual-scroll").focus()
        self.run_worker(self.load_manual())

    async def load_manual(self):
        result = await asyncio.to_thread(local_manual, self.command, self.app.size.width - 12)
        if result:
            source, body = result
            self.query_one("#manual-title", Static).update(Text(source, style="bold cyan"))
        else:
            body = self.app.t("Bu buyruq uchun lokal qo‘llanma topilmadi.",
                              "No local manual found for this command.")
        self.query_one("#manual-text", Static).update(Text(body))


class Popup(ModalScreen):
    BINDINGS = [("escape", "cancel"), ("ctrl+s", "save"), ("ctrl+g", "group")]

    def __init__(self, mode, name=""):
        super().__init__(name=name)
        self.mode = mode

    def action_cancel(self):
        self.dismiss()

    def compose(self) -> ComposeResult:
        a = self.app
        t = a.t
        row = a.data["items"].get(self.name, {})
        with VerticalScroll(id="box"):
            if self.mode == "delete":
                yield Static(Text(t("O‘chirilsinmi? ", "Delete? ") + self.name))
                yield Static(t("Y  Ha     Esc  Yo‘q", "Y  Yes     Esc  No"))
                return
            if self.mode == "lessons":
                yield Static(Text(t("Darslar · ", "Collections · ") + self.name, style="bold cyan"))
                yield Static(t("Nomlarni vergul bilan ajrating. Olib tashlash uchun nomni o‘chiring.",
                               "Separate names with commas. Remove a name to leave a collection."))
                yield Input(", ".join(row.get("lessons", [])), id="title", select_on_focus=False,
                            placeholder=t("Linux, 1-dars", "Linux, Lesson 1"))
                yield Static(Text(t("Mavjud: ", "Existing: ") + (", ".join(a.lessons) or "—")))
                yield Static(t("Ctrl+S  Saqlash    Esc  Orqaga", "Ctrl+S  Save    Esc  Back"))
                return
            if self.mode == "history":
                self.lines = usage(a.data, self.name)
                self.grouped = False
                yield Static(Text(self.name, style="bold cyan"))
                yield Static(t("Ctrl+G  Takrorlarni birlashtirish    Tab  Ro‘yxat    Esc ↩",
                               "Ctrl+G  Group duplicates    Tab  List    Esc ↩"))
                yield Static(t("Qatorni bosing yoki C / Enter bilan nusxalang",
                               "Click a row or press C / Enter to copy"))
                yield Input(id="filter", placeholder=t("Tarixdan qidirish…", "Search history…"))
                yield OptionList(id="history-list")
                return
            if self.mode == "info":
                self.lines = usage(a.data, self.name)
                self.grouped = False
                yield Static(Text(self.name, style="bold cyan"))
                yield Button("Manual  M", id="info-manual", compact=True)
                yield Static(Text(a.cat(row["cat"]) + "  ·  ×" + str(len(self.lines))))
                yield Static(t("H  Tarixdan qidirish    Tab  Ro‘yxat    Esc  Orqaga", "H  Search history    Tab  List    Esc  Back"))
                if row.get("lessons"):
                    yield Static(Text(t("Darslar: ", "Collections: ") + ", ".join(row["lessons"])))
                for key, label in zip(FIELDS, a.labels()):
                    if row[key]:
                        yield Static(Text(label, style="bold magenta"))
                        yield Static(Text(row[key]))
                yield Static(Text(t("Ishlatish tarixi · oxirgisidan", "Usage history · latest first"), style="bold cyan"))
                yield Static(t("Qatorni bosing yoki C / Enter bilan nusxalang",
                               "Click a row or press C / Enter to copy"))
                yield OptionList(id="history-list")
                return
            yield Static(t("Ctrl+S  Saqlash   Esc  Bekor qilish", "Ctrl+S  Save   Esc  Cancel"))
            if self.mode == "category":
                yield Input(placeholder=t("Yangi kategoriya", "New category"), id="title")
                return
            yield Static(t("Buyruq *", "Command *"))
            yield Input(self.name, id="title")
            yield Static(t("Kategoriya *", "Category *"))
            yield Select([(a.cat(g), g) for g in a.cats], value=row.get("cat", a.active or a.cats[0]),
                         allow_blank=False, id="category")
            for key, label in zip(FIELDS, a.labels()):
                yield Static(label)
                yield Input(row.get(key, ""), id=key)

    def on_mount(self):
        if self.mode == "note":
            self.query_one("#notes").focus()
        elif self.mode in ("edit", "category", "lessons"):
            self.query_one("#title").focus()
        elif self.mode in ("info", "history"):
            if self.mode == "history":
                self.query_one("#filter").focus()
            self.filter_lines()

    def filter_lines(self):
        query = self.query_one("#filter", Input).value.casefold().strip() if self.mode == "history" else ""
        found = [line for line in self.lines if query in line.casefold()]
        counts = Counter(found)
        options = self.query_one("#history-list", OptionList)
        t = self.app.t
        options.border_title = f"{len(found)} / {len(self.lines)} · {len(counts)} " + t("xil", "unique")
        options.border_subtitle = t("Guruhlangan", "Grouped") if self.grouped else t("Oxirgisidan","Newest first")
        self.rows = list(counts) if self.grouped else found
        options.clear_options().add_options([
            Text.assemble((f"×{counts[line]}  " if self.grouped else f"{i}  ", "#af9de5"), (line,"#6df6c7"))
            for i,line in enumerate(self.rows,1)])
        options.highlighted = 0 if self.rows else None

    def copy_row(self, index):
        if index is not None and 0 <= index < len(self.rows):
            self.app.copy_name(self.rows[index])

    def on_option_list_option_selected(self, event):
        if event.option_list.id == "history-list":
            event.stop()
            self.copy_row(event.option_index)

    def on_input_changed(self, event):
        if self.mode == "history":
            self.filter_lines()

    def on_input_submitted(self, event):
        if self.mode == "history":
            self.query_one("#history-list").focus()

    def action_group(self):
        if self.mode == "history":
            self.grouped = not self.grouped
            self.filter_lines()

    def on_button_pressed(self, event):
        if event.button.id == "info-manual":
            event.stop()
            self.app.push_screen(Manual(self.name))

    def on_key(self, event):
        if self.mode == "delete" and event.key == "y":
            self.dismiss(("delete", self.name))
        elif self.mode in ("info", "history") and event.key == "c":
            if self.mode == "info" or not self.query_one("#filter").has_focus:
                self.copy_row(self.query_one("#history-list", OptionList).highlighted)
        elif self.mode == "info" and event.key == "h":
            self.app.push_screen(Popup("history", self.name))
        elif self.mode == "info" and event.key == "m":
            self.app.push_screen(Manual(self.name))

    def action_save(self):
        if self.mode in ("info", "history", "delete"):
            return
        a = self.app
        title = self.query_one("#title", Input).value.strip()
        if self.mode == "lessons":
            known = {name.casefold():name for name in a.lessons}
            names = [s.strip() for s in title.split(",") if s.strip()]
            self.dismiss(("lessons", self.name, list(dict.fromkeys(known.setdefault(s.casefold(),s) for s in names))))
            return
        category = self.mode == "category"
        existing = [*a.cats, *EN.values()] if category else a.data["items"]
        if not title or (title != self.name and title in existing):
            self.notify(a.t("Nom bo‘sh yoki takrorlangan", "Empty or duplicate name"))
            return
        if category:
            self.dismiss(("category", title))
            return
        row = {k:self.query_one("#"+k, Input).value.strip() for k in FIELDS}
        old = a.data["items"].get(self.name, {})
        row.update(lessons=old.get("lessons", []), retry=old.get("retry", False))
        row.update(cat=self.query_one(Select).value, fav=old.get("fav", False), level=old.get("level",0),
                   mine=old.get("mine", True) or title != self.name)
        self.dismiss(("edit", self.name, title, row))

class Columns(Horizontal):
    def on_resize(self):
        if hasattr(self.app, "summary"):
            self.app.fit_panels()
            self.app.update_panels()


class CyberLib(App):
    CSS = """
    Screen {background:#0c111c;color:#dfe9ff}
    #banner {height:1;background:#201d39;padding:0 1;color:#c6afff;text-style:bold}
    #search {margin:0 1;border:tall #394462;background:#141c2c}
    #search:focus {border:tall #62eac6}
    Horizontal {height:1fr}
    OptionList {border:round #333e55;background:#111929;padding:0 1}
    OptionList:focus {border:round #a889ff}
    OptionList > .option-list--option-highlighted {background:#353055;color:white}
    #left {width:32%;min-width:19}
    #right {width:1fr}
    #manual-bar {height:1;background:#201d39;padding:0 1}
    #current-name {width:auto;max-width:60%;margin-right:2;height:1}
    #manual, #info-manual {min-width:13;height:1;background:#43396b;color:#ede6ff}
    #manual:hover, #info-manual:hover {background:#63519c}
    Manual {align:center middle;background:#000000 65%}
    #manual-panel {width:96%;height:94%;border:round #ae91ff;padding:0 1;background:#111929}
    #manual-scroll {height:1fr;margin:1 0}
    #manual-text {height:auto}
    #cats, #results {width:100%;height:1fr}
    #summary, #preview {width:100%;border:round #43516c;background:#111929;
                        padding:0 2;border-title-color:#c6afff}
    #help {height:auto;background:#201d39;color:#d0c4ff;padding:0 1}
    Popup, Study {align:center middle;background:#000000 65%}
    #box {width:74;max-width:96%;height:auto;max-height:94%;padding:1 2;
          background:#161d30;border:round #ae91ff}
    #box Static {height:auto}
    #history-list {height:50vh;min-height:5}
    """
    def __init__(self, db, data):
        super().__init__()
        self.db, self.data = db, data
        self.counts, self.recent, self.days = sync(data)
        self.matches = []
        self.save()

    def save(self):
        with self.db:
            self.db.execute("REPLACE INTO library VALUES(1,?)", (json.dumps(self.data),))

    def t(self, uz, en):
        return uz if self.data["lang"] == "uz" else en

    def labels(self):
        return ["Tavsif · UZ", "Description · EN", self.t("Sintaksis", "Syntax"),
                self.t("Misollar (;)", "Examples (;)"), self.t("Teglar", "Tags"), self.t("Izoh", "Notes")]

    def cat(self, key):
        return self.t(key, EN.get(key, key))

    @property
    def cats(self):
        return [*groups, *self.data["cats"]]

    @property
    def lessons(self):
        return sorted({s for row in self.data["items"].values() for s in row.get("lessons", [])}, key=str.casefold)

    @property
    def lesson(self):
        i = (self.sidebar.highlighted or 0) - 4 - len(self.cats)
        names = self.lessons
        return names[i] if 0 <= i < len(names) else None

    @property
    def active(self):
        i = self.sidebar.highlighted or 0
        return self.cats[i-4] if 4 <= i < len(self.cats)+4 else None

    def compose(self):
        yield Static(id="banner")
        yield Input(id="search")
        with Columns():
            with Vertical(id="left"):
                yield OptionList(id="cats")
                yield Static(id="summary")
            with Vertical(id="right"):
                with Horizontal(id="manual-bar"):
                    yield Static(id="current-name")
                    yield Button("Manual  M", id="manual", compact=True)
                yield OptionList(id="results")
                yield Static(id="preview")
        yield Static(id="help")

    def on_mount(self):
        self.sidebar = self.query_one("#cats", OptionList)
        self.results = self.query_one("#results", OptionList)
        self.summary = self.query_one("#summary", Static)
        self.preview = self.query_one("#preview", Static)
        self.manual_button = self.query_one("#manual", Button)
        self.current_name = self.query_one("#current-name", Static)
        self.search = self.query_one(Input)
        self.fit_panels()
        self.layout_labels()
        self.results.focus()

    def fit_panels(self):
        w, h = self.size
        self.full_stats = w >= 150 and h >= 48
        self.summary.display = w >= 86 and h >= 31
        self.summary.styles.height = min(22, h - 30) if self.full_stats else 9
        self.preview.display = w >= 72 and h >= 29
        self.preview.styles.height = 8 if h >= 40 else 6

    def update_panels(self):
        t = self.t
        items = self.data["items"]
        counts = Counter({n:self.counts[n] for n in items if self.counts[n]})
        learned = Counter(r.get("level",0) for r in items.values())
        favorites = sum(r["fav"] for r in items.values())
        self.summary.border_title = t("Statistika", "Statistics")
        self.summary.border_subtitle = t("S  Batafsil", "S  Details")
        stats = Text(no_wrap=True, overflow="ellipsis")
        for label, total in [(t("Yozuvlar","History"), counts.total()), (t("Buyruqlar","Commands"),len(items)),
                             (t("Kategoriyalar","Categories"),len(self.cats)), (t("Sevimlilar","Favorites"),favorites)]:
            stats.append(f"{label:<15}", style="#bac7df")
            stats.append(f"{total:>5}\n", style="bold #6df6c7")
        if self.full_stats:
            stats.append("\n"+t("Eng ko‘p ishlatilgan","Most used")+"\n", style="bold #c6afff")
            peak = max(counts.values(),default=1)
            for name, count in counts.most_common(5):
                stats.append(f"{name[:13]:<14}", style="#dfe9ff")
                stats.append("█" * max(1, round(14*count/peak)), style="#6df6c7")
                stats.append(f"  {count}\n", style="#c6afff")
            stats.append("\n")
        ratio = learned[2] / max(1,len(items))
        filled = round(14*ratio)
        stats.append(t("O‘zlashtirish","Mastery")+"\n", style="bold #c6afff")
        stats.append("█"*filled+"░"*(14-filled)+f" {ratio:4.0%}", style="#6df6c7")
        if self.full_stats:
            for i, label in enumerate(levels(t)):
                stats.append(f"\n{label:<17}{learned[i]:>4}", style=["#bac7df","#ffd56a","#6df6c7"][i])
        self.summary.update(stats)
        self.update_preview()

    def update_preview(self):
        t = self.t
        self.preview.border_title = t("Tanlangan buyruq", "Selected command")
        idx = self.results.highlighted
        if idx is None or idx >= len(self.matches):
            self.manual_button.disabled = True
            self.current_name.update("—")
            self.preview.update(t("Buyruq tanlang", "Select a command"))
            self.preview.border_subtitle = ""
            return
        name = self.matches[idx]
        self.manual_button.disabled = False
        self.current_name.update(Text(name, style="bold #6df6c7", no_wrap=True, overflow="ellipsis"))
        row = self.data["items"][name]
        text = Text(no_wrap=True, overflow="ellipsis")
        text.append(("★ " if row["fav"] else "") + name, style="bold #6df6c7")
        text.append(f"    {self.cat(row['cat'])}    ×{self.counts[name]}", style="#c6afff")
        text.append("    ◇ " + levels(t)[row.get("level",0)], style="#ffd56a")
        for lang in (self.data["lang"], self.t("en","uz")):
            if row[lang]:
                text.append("\n"+lang.upper()+"   ", style="#af9de5")
                text.append(row[lang], style="#dfe9ff")
        if row["notes"]:
            text.append("\n"+t("Izoh: ","Note: ")+row["notes"], style="#ffd56a")
        if self.size.height >= 40:
            for label, value in [(t("Sintaksis","Syntax"),row["syntax"]), (t("Darslar","Collections"),", ".join(row.get("lessons",[]))),
                                 (t("Teglar","Tags"),row["tags"])]:
                if value:
                    text.append(f"\n{label}: {value}", style="#bac7df")
            if not any((row["notes"],row["syntax"],row.get("lessons"),row["tags"])):
                text.append("\n\n"+t("N  Izoh qo‘shish    B  Darsga qo‘shish    P  Daraja",
                                    "N  Add note    B  Add to collection    P  Set level"), style="#bac7df")
        self.preview.border_subtitle = t("Enter  Tafsilot   H  Tarix", "Enter  Details   H  History")
        self.preview.update(text)

    def layout_labels(self, index=0):
        t = self.t
        self.search.placeholder = t(" /  Buyruq yoki vazifasini qidiring…", " /  Search command or description…")
        labels = [t("≡ Barchasi","≡ All"), t("★ Sevimlilar","★ Favorites"),
                  t("◷ Oxirgi","◷ Recent"), t("+ Men qo‘shganlar","+ My commands")]
        labels += [self.cat(g) for g in self.cats] + ["◆ " + s for s in self.lessons] + [t("+ Kategoriya","+ Category")]
        self.sidebar.clear_options().add_options([Text(x) for x in labels])
        self.sidebar.highlighted = index
        self.query_one("#help").update(t(
            "/ Qidirish  Tab Panel  Enter Tafsilot  + Qo‘shish  E Tahrir  D O‘chirish\nF Sevimli  C Nusxa  N Izoh  L Til  R Yangilash  Esc Tozalash  Q Chiqish",
            "/ Search  Tab Panel  Enter Details  + Add  E Edit  D Delete\nF Favorite  C Copy  N Notes  L Language  R Sync  Esc Clear  Q Quit") + t("  H Tarix", "  H History")
            + t("\nS Statistika  X Izoh  T Test  P Daraja  B Darslar  W Xatolar",
                "\nS Stats  X Explain  T Quiz  P Progress  B Collections  W Review"))
        self.rebuild()

    def rebuild(self, select=None):
        i = self.sidebar.highlighted or 0
        items = self.data["items"]
        keys = self.recent if i == 2 else sorted(items, key=lambda n:(-self.counts[n], n.lower()))
        query = norm(self.search.value).strip()
        ranked = []
        lesson = self.lesson
        self.matches = []
        options = []
        for name in keys:
            row = items.get(name)
            if not row or (i == 1 and not row["fav"]) or (i == 3 and not row["mine"]):
                continue
            if self.active and self.active != row["cat"]:
                continue
            if lesson and lesson not in row.get("lessons", []):
                continue
            hay = norm(" ".join([name, row["cat"], EN.get(row["cat"], ""), *row.get("lessons",[]), *(row[k] for k in FIELDS)]))
            score = rank(query, norm(name), hay)
            if score is not None:
                ranked.append((score, name))
        for _, name in sorted(ranked, key=lambda pair:pair[0]):
            row = items[name]
            self.matches.append(name)
            text = Text("★ " if row["fav"] else "  ", style="#ffd56a")
            text.append(name, style="bold #6df6c7")
            text.append(["", "  ◐", "  ✓"][row.get("level",0)], style="#ffd56a")
            text.append(f"   ×{self.counts[name]}\n  ", style="#af9de5")
            text.append(row[self.data["lang"]] or row["uz"] or row["en"] or self.cat(row["cat"]), style="#bac7df")
            options.append(text)
        self.results.clear_options().add_options(options)
        self.results.highlighted = self.matches.index(select) if select in self.matches else (0 if options else None)
        self.results.border_title = self.t("Buyruqlar","Commands") if options else self.t("Topilmadi","No results")
        self.sidebar.border_title = self.t("Kategoriyalar","Categories")
        self.query_one("#banner").update(f"◈ CYBERLIB    {self.data['lang'].upper()}  ·  OFFLINE    {len(options)} / {len(items)}")
        self.update_panels()

    def on_input_changed(self, event):
        if event.input is self.search:
            self.rebuild()

    def on_input_submitted(self):
        self.results.focus()

    def on_option_list_option_highlighted(self, event):
        if event.option_list is self.sidebar:
            self.rebuild()
        elif event.option_list is self.results:
            self.update_preview()

    def on_option_list_option_selected(self, event):
        if event.option_list is self.sidebar:
            if event.option_index == len(self.cats)+len(self.lessons)+4:
                self.push_screen(Popup("category"), self.finished)
            else:
                self.results.focus()
        elif self.matches:
            self.push_screen(Popup("info", self.matches[event.option_index]))

    def finished(self, result):
        if not result:
            return
        mode, name, *args = result
        items = self.data["items"]
        if mode == "lessons":
            items[name]["lessons"] = args[0]
            self.search.value = ""
            self.layout_labels()
            self.call_after_refresh(self.rebuild, name)
            self.results.focus()
        elif mode == "category":
            self.data["cats"].append(name)
            self.layout_labels(len(self.cats)+3)
        elif mode == "delete":
            del items[name]
            self.data["hidden"].append(name)
            self.counts, self.recent, self.days = sync(self.data)
            self.layout_labels()
        else:
            title, row = args
            if name and name != title:
                del items[name]
                self.data["hidden"].append(name)
            items[title] = row
            self.counts, self.recent, self.days = sync(self.data)
            self.search.value = ""
            self.sidebar.highlighted = self.cats.index(row["cat"])+4
            self.call_after_refresh(self.rebuild, title)
            self.results.focus()
        self.save()

    def on_button_pressed(self, event):
        if event.button is self.manual_button:
            idx = self.results.highlighted
            if idx is not None and idx < len(self.matches):
                self.results.focus()
                self.push_screen(Manual(self.matches[idx]))

    def copy_name(self, name):
        cmd = ["wl-copy"] if os.getenv("WAYLAND_DISPLAY") else ["xclip", "-selection", "clipboard"]
        try:
            subprocess.run(cmd, input=name.encode(), check=True, timeout=2,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.notify(self.t("Nusxalandi", "Copied"))
        except (OSError, subprocess.SubprocessError):
            self.notify(self.t("Buferga yozilmadi", "Clipboard unavailable"))

    def on_key(self, event):
        if isinstance(self.screen, ModalScreen):
            return
        key = event.character or event.key
        if event.key == "tab":
            event.prevent_default()
            (self.sidebar if self.results.has_focus else self.results).focus()
            return
        if event.key == "escape":
            self.search.value = ""
            self.results.focus()
            return
        if self.search.has_focus:
            return
        idx = self.results.highlighted
        name = self.matches[idx] if idx is not None and idx < len(self.matches) else None
        if key == "/":
            self.search.focus()
        elif key == "q":
            self.exit()
        elif key == "l":
            self.data["lang"] = self.t("en", "uz")
            self.layout_labels(self.sidebar.highlighted or 0)
            self.save()
        elif key == "s":
            self.push_screen(Study("stats"))
        elif name and key == "m":
            self.push_screen(Manual(name))
        elif key == "t":
            self.push_screen(Study("quiz"))
        elif key == "w":
            self.push_screen(Study("review"))
        elif name and key == "b":
            self.push_screen(Popup("lessons", name), self.finished)
        elif name and key == "x":
            self.push_screen(Study("explain", name))
        elif name and key == "p":
            def set_level(level):
                if level is not None:
                    self.data["items"][name]["level"] = level
                    self.save()
                    self.rebuild(name)
            self.push_screen(Study("level", name), set_level)
        elif key == "r":
            self.counts, self.recent, self.days = sync(self.data)
            self.rebuild(name)
            self.save()
        elif key == "+":
            self.push_screen(Popup("edit"), self.finished)
        elif name and key == "h":
            self.push_screen(Popup("history", name))
        elif name and key in ("e","n","d"):
            self.push_screen(Popup({"e":"edit","n":"note","d":"delete"}[key], name), self.finished)
        elif name and key == "f":
            row = self.data["items"][name]
            row["fav"] = not row["fav"]
            self.rebuild(name)
            self.save()
        elif name and key == "c":
            self.copy_name(name)

def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description="CyberLib • UZ / EN")
    flags = parser.add_mutually_exclusive_group()
    flags.add_argument("--export", type=Path, metavar="FILE")
    flags.add_argument("--import", dest="restore", type=Path, metavar="FILE")
    args = parser.parse_args()
    store = Path.home() / ".local/share/cyberlib"
    store.mkdir(parents=True, exist_ok=True, mode=0o700)
    db = sqlite3.connect(store / "library.sqlite")
    db.execute("CREATE TABLE IF NOT EXISTS library(id INTEGER PRIMARY KEY, state TEXT)")
    saved = db.execute("SELECT state FROM library WHERE id=1").fetchone()
    data = json.loads(saved[0]) if saved else dict(items={}, cats=[], hidden=[], lang="uz")
    if args.restore:
        try:
            incoming = json.loads(args.restore.read_text())
            validate(incoming)
        except (OSError, ValueError, AssertionError, KeyError, TypeError, AttributeError):
            parser.error("Invalid CyberLib file / Fayl yaroqsiz")
        for cat in incoming["cats"]:
            if cat not in data["cats"]:
                data["cats"].append(cat)
        for name, row in incoming["items"].items():
            data["items"].setdefault(name, row)
    app = CyberLib(db, data)
    if args.export:
        with args.export.open("x") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    elif not args.restore:
        app.run()

if __name__ == "__main__":
    main()
