import random
import re
import shlex
from collections import Counter
from datetime import date
from difflib import get_close_matches

from rich.text import Text
from textual.containers import VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Input, Static


def rank(query, name, hay):
    """Prefer exact names, then literal matches, then close words."""
    if not query or query == name:
        return 0
    if name.startswith(query):
        return 1
    if query in name:
        return 2
    missing = [term for term in query.split() if term not in hay]
    if not missing:
        return 3
    words = re.findall(r"[\w-]+", hay)
    for term in missing:
        if len(term) < 3 or not get_close_matches(term, words, 1, 0.66 if len(term) == 3 else 0.75):
            return None
    return 4 if get_close_matches(query, [name], 1, 0.66) else 5


def levels(t):
    return [t("Boshlanmagan", "Not started"), t("O‘rganyapman", "Learning"),
            t("O‘zlashtirdim", "Mastered")]


def progress(app):
    items = app.data["items"]
    counts = Counter(row.get("level", 0) for row in items.values())
    ratio = counts[2] / max(1, len(items))
    bar = round(24 * ratio)
    result = Text(app.t("O‘zlashtirish", "Learning progress") + "\n", style="bold cyan")
    result.append("█" * bar + "░" * (24-bar) + f"  {ratio:.0%}\n", style="#6df6c7")
    for i, label in enumerate(levels(app.t)):
        result.append(f"{label}  {counts[i]}    ", style=["#bac7df", "#ffd56a", "#6df6c7"][i])
    return result


def dashboard(app):
    t = app.t
    items = app.data["items"]
    counts = Counter({k:app.counts[k] for k in items if app.counts[k]})
    text = Text(t("Statistika", "Statistics") + "    ·    Esc ↩\n\n", style="bold cyan")
    for label, n in [(t("Yozuvlar", "Entries"), counts.total()), (t("Buyruqlar", "Commands"), len(items)),
                     (t("Kategoriyalar", "Categories"), len(app.cats)), (t("Sevimli", "Favorites"), sum(r["fav"] for r in items.values()))]:
        text.append(f"{label}: {n}   ", style="white")
    text.append("\n\n" + t("Eng ko‘p ishlatilgan", "Most used") + "\n")
    for name, n in counts.most_common(8):
        text.append(f"{name:18} ", style="white")
        text.append("█" * max(1, round(n*22/max(counts.values()))) + f" {n}\n", style="#6df6c7")
    today = date.today()
    if app.days:
        text.append("\n" + t("Sana bilan yozilganlar", "Dated entries") + "\n")
        for period, label in [(1,t("Bugun","Today")), (7,t("7 kun","7 days")), (30,t("30 kun","30 days"))]:
            count = sum(n for d,n in app.days.items() if 0 <= (today-d).days < period)
            text.append(f"{label}: {count}    ", style="white")
    text.append("\n" + t("Sanasi noma’lum: ", "Undated: ") + str(counts.total()-app.days.total()) + "\n\n", style="#bac7df")
    text.append(progress(app))
    text.append("\nW · " + t("Takrorlash kerak: ", "To review: ") + str(sum(r.get("retry",False) for r in items.values())))
    return text


# Short flags may be combined only for tools that use that convention.
FLAGS = {
    "ls": {"-l --format=long":("Batafsil ro‘yxat","Long listing"), "-a --all":("Yashirin fayllar ham","Include hidden files"),
           "-h --human-readable":("Hajmni KB, MB kabi ko‘rsatish","Human-readable sizes"),
           "-t":("Vaqt bo‘yicha saralash","Sort by time"), "-R --recursive":("Ichki papkalarni ham ko‘rish","List recursively")},
    "cd": {"-":("Oldingi papkaga qaytish","Previous directory"), "..":("Bir pog‘ona yuqoriga","Parent directory"),
           "~":("Uy papkasi","Home directory"), "-P":("Haqiqiy yo‘lni ishlatish","Use physical path")},
    "mkdir": {"-p --parents":("Oraliq papkalarni ham yaratish","Create parent directories")},
    "find": {"-name":("Nom bo‘yicha","Match name"), "-iname":("Harf registrisiz nom bo‘yicha","Case-insensitive name"),
             "-type":("Fayl turi","File type"), "-size":("Hajm","Size"), "-maxdepth":("Qidiruv chuqurligi","Maximum depth")},
    "cat": {"-n --number":("Satrlarni raqamlash","Number lines"), "-s":("Bo‘sh satrlarni qisqartirish","Squeeze blank lines")},
    "grep": {"-i":("Harf registrini hisobga olmaslik","Ignore case"), "-n":("Satr raqami","Line numbers"),
             "-r":("Papkalarda ham qidirish","Search recursively"), "-v":("Mos kelmagan satrlar","Invert match")},
    "cp": {"-r -R --recursive":("Ichki papkalar bilan nusxalash","Copy recursively"), "-i":("Almashtirishdan oldin so‘rash","Confirm overwrite")},
    "rm": {"-i":("O‘chirishdan oldin so‘rash","Confirm deletion"), "-r -R":("Ichidagilari bilan o‘chirish","Remove recursively"),
           "-f":("Tasdiq so‘ramaslik","Skip confirmation")},
    "df": {"-h":("O‘qishga qulay hajm","Human-readable sizes"), "-T":("Fayl tizimi turi","Filesystem type")},
    "du": {"-h":("O‘qishga qulay hajm","Human-readable sizes"), "-s":("Jami hajm","Total only")},
    "head": {"-n":("Boshidan satrlar soni","Number of first lines")},
    "tail": {"-n":("Oxiridan satrlar soni","Number of last lines"), "-f":("Yangi satrlarni kuzatish","Follow changes")},
    "tree": {"-L":("Chuqurlik chegarasi","Depth limit"), "-a":("Yashirin fayllar ham","Include hidden files")},
    "git status": {"-s --short":("Qisqa holat","Short status"), "-b --branch":("Tarmoq nomi","Branch name")},
}


def explain(app, value):
    t = app.t
    try:
        args = shlex.split(value)
    except ValueError:
        return Text(t("Qo‘shtirnoqni tekshiring", "Check quoting"))
    if not args:
        return Text("")
    if args[0] == "sudo":
        args.pop(0)
    items = app.data["items"]
    title = next((name for name in sorted(items, key=len, reverse=True)
                  if args[:len(name.split())] == name.split()), None)
    if not title:
        return Text(t("Kutubxonada topilmadi", "Not in library"))
    row = items[title]
    text = Text(title + "  ·  " + description(app, row) + "\n\n", style="bold cyan")
    flags = FLAGS.get(title, {})
    options = {key:meaning for names, meaning in flags.items() for key in names.split()}
    tokens = args[len(title.split()):]
    if not tokens:
        tokens = [names.split()[0] for names in flags]
    if not flags:
        text.append(t("Parametrlar lug‘atda yo‘q.\n","No flag reference available.\n"), style="#ffd56a")
    for token in tokens:
        if token == "--":
            break
        if not token.startswith("-") and token not in options:
            continue
        parts = [token]
        if title in ("ls","grep","cat","cp","rm","du","df","git status") and re.fullmatch("-[a-zA-Z]{2,}",token):
            parts = ["-"+ch for ch in token[1:]]
        for key in parts:
            meaning = options.get(key, ("Izoh yo‘q","Unknown flag"))
            text.append(f"{key.split('=')[0]}   {t(*meaning)}\n", style="white")
    if row["syntax"]:
        text.append("\n"+row["syntax"])
    return text


def description(app, row):
    return row[app.data["lang"]] or row["uz"] or row["en"]


class Study(ModalScreen):
    BINDINGS = [("escape", "dismiss")]

    def __init__(self, mode, command=None):
        super().__init__()
        self.mode = mode
        self.command = command

    def on_mount(self):
        if self.mode == "explain":
            field = self.query_one("#command", Input)
            field.focus()
            field.cursor_position = len(field.value)

    def compose(self):
        a = self.app
        t = a.t
        with VerticalScroll(id="box"):
            if self.mode == "stats":
                yield Static(dashboard(a))
            elif self.mode == "level":
                yield Static(progress(a))
                yield Static(Text("\n"+self.command, style="bold cyan"))
                current = a.data["items"][self.command].get("level", 0)
                for i, label in enumerate(levels(t)):
                    yield Static(Text(f"{i+1}   {label}" + ("  ✓" if current == i else "")))
                yield Static(t("1–3  Tanlash    Esc  Orqaga","1–3  Select    Esc  Back"))
            elif self.mode == "explain":
                yield Static(t("Buyruqni yozing · bajarilmaydi    Esc ↩","Type a command · never executed    Esc ↩"))
                yield Input(self.command, id="command", select_on_focus=False)
                yield Static(explain(a,self.command), id="answer")
            elif self.mode in ("quiz","review"):
                pool = {}
                items = a.data["items"]
                names = a.matches if self.mode == "quiz" else [n for n,r in items.items() if r.get("retry")]
                for name in names:
                    desc = description(a, items[name])
                    if desc:
                        pool.setdefault(desc, name)
                self.questions = random.sample(list(pool.items()), min(10, len(pool)))
                if len(pool) < 4 or self.mode == "review":
                    for name,row in items.items():
                        desc = description(a,row)
                        if desc:
                            pool.setdefault(desc, name)
                self.pool = list(pool.values())
                self.index = self.score = 0
                self.answered = False
                yield Static(self.question(), id="question")

    def on_input_changed(self, event):
        self.query_one("#answer", Static).update(explain(self.app, event.value))

    def question(self):
        t = self.app.t
        if not self.questions:
            if self.mode == "review":
                return Text(t("Takrorlash uchun xato qolmadi. Esc ↩","No mistakes left to review. Esc ↩"))
            return Text(t("Tavsifli buyruq tanlang. Esc ↩","Select a command with a description. Esc ↩"))
        if len(self.pool) < 2:
            return Text(t("Kamida 2 xil tavsif kerak. Esc ↩","Need at least 2 distinct descriptions. Esc ↩"))
        if self.index == len(self.questions):
            pending = sum(r.get("retry",False) for r in self.app.data["items"].values())
            return Text(t("Yakuniy natija","Final score") + f"  {self.score}/{self.index}    Esc ↩\nW · "
                        + t("Takrorlash: ","Review: ") + str(pending),style="bold cyan")
        desc, self.correct = self.questions[self.index]
        self.options = random.sample([n for n in self.pool if n != self.correct], min(3,len(self.pool)-1))
        self.options.append(self.correct)
        random.shuffle(self.options)
        title = t("Xatolar", "Review") if self.mode=="review" else t("Test","Quiz")
        self.prompt_text = Text(f"{title}   {self.index+1}/{len(self.questions)}    ✓ {self.score}    Esc ↩\n\n",style="bold cyan")
        self.prompt_text.append(desc+"\n\n",style="white")
        for i, name in enumerate(self.options,1):
            self.prompt_text.append(f"{i}   {name}\n",style="#6df6c7")
        return self.prompt_text

    def on_key(self, event):
        if self.mode == "level" and event.key in ("1","2","3"):
            self.dismiss(int(event.key)-1)
        elif self.mode in ("quiz","review") and len(self.pool)>1 and self.index<len(self.questions):
            panel = self.query_one("#question", Static)
            if self.answered and event.key == "enter":
                self.index += 1
                self.answered = False
                panel.update(self.question())
            elif not self.answered and event.key in ("1","2","3","4") and int(event.key)<=len(self.options):
                self.answered = True
                ok = self.options[int(event.key)-1] == self.correct
                self.app.data["items"][self.correct]["retry"] = not ok
                self.app.save()
                self.score += int(ok)
                text = self.prompt_text.copy()
                text.append(("\n✓ " if ok else "\n✗ ") + self.correct + "    Enter →", style="green" if ok else "yellow")
                panel.update(text)
