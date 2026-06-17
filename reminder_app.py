from __future__ import annotations

import calendar
import json
import os
import re
import sys
import uuid
import winsound
from dataclasses import asdict, dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
import tkinter as tk
from tkinter import BOTH, END, LEFT, RIGHT, X, Y, BooleanVar, StringVar, Tk, Toplevel, messagebox
from tkinter import ttk


APP_TITLE = "FocusBell"
DATA_DIR = Path(__file__).resolve().parent / "data"
DATA_FILE = DATA_DIR / "reminders.json"
DATE_FORMAT = "%Y-%m-%d"
TIME_FORMAT = "%H:%M"
DATETIME_FORMAT = "%Y-%m-%d %H:%M"

PRIORITY_LABELS = {
    1: "紧急",
    2: "高",
    3: "普通",
    4: "低",
}
PRIORITY_COLORS = {
    1: "#52B380",
    2: "#52B380",
    3: "#1A1A1A",
    4: "#1A1A1A",
}
BRAND_PRIMARY = "#52B380"
BRAND_LIGHT = "#D7DB2A"
BRAND_WHITE = "#FFFFFF"
BRAND_BLACK = "#1A1A1A"
BRAND_GRAY = "#EDEDED"
BRAND_SOFT_GREEN = "#EEF8F2"
BRAND_DARK_GRAY = "#4A4A4A"
BRAND_DANGER = "#C75A5A"
BRAND_WARNING = "#C97932"
BRAND_SHADOW = "#F6F6F6"
REPEAT_LABELS = {
    "none": "不重复",
    "daily": "每天",
    "weekly": "每周",
    "monthly": "每月",
}
DEFAULT_LISTS = ["个人", "工作", "家庭", "学习"]


@dataclass
class Task:
    id: str
    title: str
    notes: str = ""
    due_at: str = ""
    list_name: str = "个人"
    priority: int = 3
    repeat: str = "none"
    persistent: bool = False
    completed: bool = False
    notified_key: str = ""
    created_at: str = ""
    updated_at: str = ""
    snooze_count: int = 0

    @property
    def due_datetime(self) -> datetime | None:
        if not self.due_at:
            return None
        return datetime.fromisoformat(self.due_at)

    @property
    def due_key(self) -> str:
        due = self.due_datetime
        return due.strftime("%Y%m%d%H%M") if due else ""

    def touch(self) -> None:
        self.updated_at = datetime.now().isoformat(timespec="seconds")


class TaskStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.tasks: list[Task] = []
        self.load()

    def load(self) -> None:
        if not self.path.exists():
            self.tasks = []
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            self.tasks = [self._from_payload(item) for item in raw]
        except Exception:
            backup = self.path.with_suffix(f".broken-{datetime.now():%Y%m%d%H%M%S}.json")
            self.path.replace(backup)
            self.tasks = []

    def _from_payload(self, payload: dict) -> Task:
        if "done" in payload and "completed" not in payload:
            payload = {
                "id": payload.get("id", str(uuid.uuid4())),
                "title": payload.get("title", ""),
                "notes": payload.get("note", ""),
                "due_at": payload.get("due_at", ""),
                "list_name": "个人",
                "priority": 3,
                "repeat": payload.get("repeat", "none"),
                "persistent": False,
                "completed": bool(payload.get("done", False)),
                "notified_key": payload.get("notified_key", ""),
                "created_at": payload.get("created_at", ""),
                "updated_at": datetime.now().isoformat(timespec="seconds"),
                "snooze_count": 0,
            }

        valid = {field.name for field in Task.__dataclass_fields__.values()}
        normalized = {key: payload.get(key) for key in valid if key in payload}
        task = Task(**normalized)
        if not task.id:
            task.id = str(uuid.uuid4())
        if not task.created_at:
            task.created_at = datetime.now().isoformat(timespec="seconds")
        if not task.updated_at:
            task.updated_at = task.created_at
        return task

    def save(self) -> None:
        DATA_DIR.mkdir(exist_ok=True)
        payload = [asdict(task) for task in self.tasks]
        self.path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    def add(self, task: Task) -> Task:
        self.tasks.append(task)
        self.save()
        return task

    def get(self, task_id: str | None) -> Task | None:
        if not task_id:
            return None
        return next((task for task in self.tasks if task.id == task_id), None)

    def delete(self, task_id: str) -> None:
        self.tasks = [task for task in self.tasks if task.id != task_id]
        self.save()

    def list_names(self) -> list[str]:
        names = set(DEFAULT_LISTS)
        names.update(task.list_name for task in self.tasks if task.list_name)
        return sorted(names)


class QuickParser:
    priority_words = {
        "紧急": 1,
        "最高": 1,
        "高": 2,
        "重要": 2,
        "普通": 3,
        "低": 4,
    }
    weekdays = {
        "一": 0,
        "二": 1,
        "三": 2,
        "四": 3,
        "五": 4,
        "六": 5,
        "日": 6,
        "天": 6,
        "1": 0,
        "2": 1,
        "3": 2,
        "4": 3,
        "5": 4,
        "6": 5,
        "7": 6,
    }

    @classmethod
    def parse(cls, text: str) -> dict:
        original = text.strip()
        list_name = "个人"
        priority = 3
        repeat = "none"

        for tag in re.findall(r"#([\w\u4e00-\u9fff-]+)", original):
            list_name = tag
        for mark in re.findall(r"!([\w\u4e00-\u9fff]+)", original):
            priority = cls.priority_words.get(mark, priority)

        if "每天" in original or "每日" in original:
            repeat = "daily"
        elif "每周" in original or "每星期" in original:
            repeat = "weekly"
        elif "每月" in original:
            repeat = "monthly"

        cleaned = re.sub(r"#[\w\u4e00-\u9fff-]+", "", original)
        cleaned = re.sub(r"![\w\u4e00-\u9fff]+", "", cleaned)

        due_at = cls._parse_due(original)
        title = cls._strip_time_words(cleaned).strip(" ，,。")
        if not title:
            title = original

        return {
            "title": title,
            "due_at": due_at,
            "list_name": list_name,
            "priority": priority,
            "repeat": repeat,
        }

    @classmethod
    def _parse_due(cls, text: str) -> datetime | None:
        now = datetime.now()
        target_day = now.date()

        explicit_date = re.search(r"(20\d{2})[-/.年](\d{1,2})[-/.月](\d{1,2})日?", text)
        if explicit_date:
            y, m, d = map(int, explicit_date.groups())
            target_day = date(y, m, d)
        elif weekday_match := re.search(r"(?:每)?(?:周|星期)([一二三四五六日天1-7])", text):
            weekday = cls.weekdays[weekday_match.group(1)]
            days_ahead = (weekday - now.weekday()) % 7
            if days_ahead == 0:
                days_ahead = 7 if "每" in weekday_match.group(0) else 0
            target_day = now.date() + timedelta(days=days_ahead)
        elif "后天" in text:
            target_day = now.date() + timedelta(days=2)
        elif "明天" in text or "明日" in text:
            target_day = now.date() + timedelta(days=1)
        elif "今天" in text or "今日" in text:
            target_day = now.date()

        time_match = re.search(r"(\d{1,2})[:：](\d{2})", text)
        if time_match:
            hour, minute = map(int, time_match.groups())
            return datetime.combine(target_day, time(hour, minute))

        zh_time = re.search(r"(上午|早上|中午|下午|晚上|今晚)?\s*(\d{1,2})点(?:半|(\d{1,2})分?)?", text)
        if zh_time:
            period, hour_raw, minute_raw = zh_time.groups()
            hour = int(hour_raw)
            minute = 30 if "半" in zh_time.group(0) else int(minute_raw or 0)
            if period in ("下午", "晚上", "今晚") and hour < 12:
                hour += 12
            if period == "中午" and hour < 11:
                hour += 12
            return datetime.combine(target_day, time(hour, minute))

        relative = re.search(r"(\d+)\s*(分钟|分|小时|时|天)后", text)
        if relative:
            amount = int(relative.group(1))
            unit = relative.group(2)
            if unit in ("分钟", "分"):
                return now + timedelta(minutes=amount)
            if unit in ("小时", "时"):
                return now + timedelta(hours=amount)
            return now + timedelta(days=amount)

        if "今晚" in text:
            return datetime.combine(now.date(), time(20, 0))
        if "明早" in text or "明天早上" in text:
            return datetime.combine(now.date() + timedelta(days=1), time(9, 0))
        return None

    @staticmethod
    def _strip_time_words(text: str) -> str:
        patterns = [
            r"20\d{2}[-/.年]\d{1,2}[-/.月]\d{1,2}日?",
            r"(?:每)?(?:周|星期)[一二三四五六日天1-7]",
            r"(今天|今日|明天|明日|后天|今晚|明早|明天早上)",
            r"(上午|早上|中午|下午|晚上|今晚)?\s*\d{1,2}点(?:半|\d{1,2}分?)?",
            r"\d{1,2}[:：]\d{2}",
            r"\d+\s*(分钟|分|小时|时|天)后",
            r"(每天|每日|每周|每星期|每月)",
        ]
        for pattern in patterns:
            text = re.sub(pattern, "", text)
        return " ".join(text.split())


def draw_round_rect(canvas: tk.Canvas, x1: int, y1: int, x2: int, y2: int, radius: int, **kwargs) -> int:
    points = [
        x1 + radius, y1,
        x2 - radius, y1,
        x2, y1,
        x2, y1 + radius,
        x2, y2 - radius,
        x2, y2,
        x2 - radius, y2,
        x1 + radius, y2,
        x1, y2,
        x1, y2 - radius,
        x1, y1 + radius,
        x1, y1,
    ]
    return canvas.create_polygon(points, smooth=True, splinesteps=16, **kwargs)


class RoundedButton(tk.Canvas):
    def __init__(
        self,
        parent: tk.Misc,
        text: str,
        command,
        *,
        bg: str,
        fg: str,
        hover_bg: str,
        outside_bg: str,
        radius: int = 10,
        height: int = 36,
        min_width: int = 76,
        align: str = "center",
        font: tuple = ("Microsoft YaHei UI", 10, "normal"),
    ) -> None:
        super().__init__(
            parent,
            height=height,
            width=max(min_width, len(text) * 14 + 32),
            bg=outside_bg,
            bd=0,
            highlightthickness=0,
            cursor="hand2",
        )
        self.text = text
        self.command = command
        self.fill = bg
        self.normal_bg = bg
        self.hover_bg = hover_bg
        self.fg = fg
        self.radius = radius
        self.align = align
        self.font = font
        self.bind("<Configure>", lambda _event: self.redraw())
        self.bind("<Enter>", self.on_enter)
        self.bind("<Leave>", self.on_leave)
        self.bind("<Button-1>", lambda _event: self.command())

    def set_style(self, *, bg: str, fg: str, hover_bg: str | None = None, font: tuple | None = None) -> None:
        self.normal_bg = bg
        self.fill = bg
        self.fg = fg
        if hover_bg:
            self.hover_bg = hover_bg
        if font:
            self.font = font
        self.redraw()

    def on_enter(self, _event: object | None = None) -> None:
        self.fill = self.hover_bg
        self.redraw()

    def on_leave(self, _event: object | None = None) -> None:
        self.fill = self.normal_bg
        self.redraw()

    def redraw(self) -> None:
        self.delete("all")
        width = max(1, self.winfo_width())
        height = max(1, self.winfo_height())
        draw_round_rect(self, 1, 1, width - 1, height - 1, self.radius, fill=self.fill, outline=self.fill)
        if self.align == "left":
            x = 16
            anchor = "w"
        else:
            x = width // 2
            anchor = "center"
        self.create_text(x, height // 2, text=self.text, fill=self.fg, font=self.font, anchor=anchor)


class ReminderToast(Toplevel):
    def __init__(self, app: "FocusBellApp", task: Task) -> None:
        super().__init__(app.root)
        self.app = app
        self.task = task
        self.configure(bg=BRAND_WHITE)
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.attributes("-alpha", 0.98)

        frame = ttk.Frame(self, style="Toast.TFrame", padding=(24, 16, 24, 16))
        frame.pack(fill=BOTH, expand=True)

        top = ttk.Frame(frame, style="Toast.TFrame")
        top.pack(fill=X)
        ttk.Label(top, text="FocusBell", style="ToastBrand.TLabel").pack(side=LEFT)
        due = task.due_datetime
        ttk.Label(top, text=due.strftime("%H:%M") if due else "现在", style="ToastTime.TLabel").pack(side=RIGHT)

        ttk.Label(frame, text=task.title, style="ToastTitle.TLabel", wraplength=330).pack(anchor="w", pady=(10, 5))
        meta = f"{task.list_name} · {PRIORITY_LABELS.get(task.priority, '普通')}"
        ttk.Label(frame, text=meta, style="ToastMeta.TLabel").pack(anchor="w")

        if task.notes:
            ttk.Label(frame, text=task.notes, style="ToastBody.TLabel", wraplength=330).pack(anchor="w", pady=(8, 12))
        else:
            ttk.Label(frame, text="到时间了。", style="ToastBody.TLabel").pack(anchor="w", pady=(8, 12))

        actions = ttk.Frame(frame, style="Toast.TFrame")
        actions.pack(fill=X)
        top_actions = ttk.Frame(actions, style="Toast.TFrame")
        top_actions.pack(fill=X)
        app.make_button(top_actions, "完成", self.complete, "primary").pack(side=LEFT, fill=X, expand=True)
        app.make_button(top_actions, "关闭", self.dismiss).pack(side=LEFT, fill=X, expand=True, padx=(8, 0))
        snooze_actions = ttk.Frame(actions, style="Toast.TFrame")
        snooze_actions.pack(fill=X, pady=(8, 0))
        app.make_button(snooze_actions, "5 分钟后", lambda: self.snooze(5)).pack(side=LEFT, fill=X, expand=True)
        app.make_button(snooze_actions, "15 分钟后", lambda: self.snooze(15)).pack(side=LEFT, fill=X, expand=True, padx=(8, 0))

        self.update_idletasks()
        width = 360
        height = self.winfo_reqheight()
        x = self.winfo_screenwidth() - width - 22
        y = 24 + len(app.active_toasts) * (height + 12)
        self.geometry(f"{width}x{height}+{x}+{y}")
        self.lift()

        delay = 90_000 if task.persistent else 35_000
        self.after(delay, self.auto_action)

    def auto_action(self) -> None:
        if self.task.persistent and not self.task.completed:
            self.app.snooze_task(self.task.id, 2, quiet=True)
        self.dismiss()

    def complete(self) -> None:
        self.app.complete_task(self.task.id)
        self.destroy()

    def snooze(self, minutes: int) -> None:
        self.app.snooze_task(self.task.id, minutes)
        self.destroy()

    def dismiss(self) -> None:
        self.destroy()
        self.app.refresh()


class FocusBellApp:
    def __init__(self) -> None:
        self.root = Tk()
        self.root.title(f"{APP_TITLE} - 定时提醒")
        self.root.geometry("920x660")
        self.root.minsize(720, 560)
        self.root.configure(bg=BRAND_WHITE)

        self.store = TaskStore(DATA_FILE)
        self.current_view = StringVar(value="today")
        self.selected_id: str | None = None
        self.active_toasts: list[ReminderToast] = []

        self.quick_var = StringVar()
        self.search_var = StringVar()
        self.status_var = StringVar(value="准备好了")
        self.summary_var = StringVar(value="")
        quick_due = datetime.now() + timedelta(minutes=30)
        self.quick_date_var = StringVar(value=quick_due.strftime(DATE_FORMAT))
        self.quick_time_var = StringVar(value=quick_due.strftime(TIME_FORMAT))
        self.date_var = StringVar(value=datetime.now().strftime(DATE_FORMAT))
        self.time_var = StringVar(value=(datetime.now() + timedelta(minutes=30)).strftime(TIME_FORMAT))
        self.title_var = StringVar()
        self.notes_var = StringVar()
        self.list_var = StringVar(value="个人")
        self.priority_var = StringVar(value="普通")
        self.repeat_var = StringVar(value="不重复")
        self.persistent_var = BooleanVar(value=False)
        self.show_done_var = BooleanVar(value=False)
        self.topmost_var = BooleanVar(value=False)
        self.nav_buttons: dict[str, RoundedButton] = {}
        self.summary_labels: dict[str, tk.Label] = {}

        self.configure_styles()
        self.build_ui()
        self.refresh()
        self.root.after(700, self.check_due_tasks)
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def configure_styles(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except Exception:
            pass

        style.configure(".", font=("Microsoft YaHei UI", 10))
        style.configure("Root.TFrame", background=BRAND_WHITE)
        style.configure("Sidebar.TFrame", background=BRAND_GRAY)
        style.configure("Surface.TFrame", background=BRAND_WHITE)
        style.configure("Soft.TFrame", background=BRAND_WHITE)
        style.configure("AppTitle.TLabel", background=BRAND_GRAY, foreground=BRAND_BLACK, font=("Segoe UI", 19, "bold"))
        style.configure("SidebarHint.TLabel", background=BRAND_GRAY, foreground=BRAND_DARK_GRAY, font=("Microsoft YaHei UI", 9))
        style.configure("Title.TLabel", background=BRAND_WHITE, foreground=BRAND_BLACK, font=("Microsoft YaHei UI", 14, "bold"))
        style.configure("PageTitle.TLabel", background=BRAND_WHITE, foreground=BRAND_BLACK, font=("Microsoft YaHei UI", 18, "bold"))
        style.configure("Muted.TLabel", background=BRAND_WHITE, foreground=BRAND_DARK_GRAY)
        style.configure("MutedRoot.TLabel", background=BRAND_WHITE, foreground=BRAND_DARK_GRAY)
        style.configure("Summary.TLabel", background=BRAND_WHITE, foreground=BRAND_BLACK, font=("Microsoft YaHei UI", 10))
        style.configure("Primary.TButton", foreground=BRAND_WHITE, background=BRAND_PRIMARY, borderwidth=0, padding=(16, 8), font=("Microsoft YaHei UI", 10, "bold"))
        style.map("Primary.TButton", background=[("active", BRAND_PRIMARY), ("pressed", BRAND_PRIMARY)])
        style.configure("TButton", background=BRAND_GRAY, foreground=BRAND_BLACK, borderwidth=0, padding=(12, 8))
        style.map("TButton", background=[("active", BRAND_GRAY), ("pressed", BRAND_GRAY)])
        style.configure("TEntry", fieldbackground=BRAND_GRAY, foreground=BRAND_BLACK, bordercolor=BRAND_GRAY, lightcolor=BRAND_GRAY, darkcolor=BRAND_GRAY, padding=(8, 8))
        style.configure("TCombobox", fieldbackground=BRAND_GRAY, foreground=BRAND_BLACK, bordercolor=BRAND_GRAY, lightcolor=BRAND_GRAY, darkcolor=BRAND_GRAY, padding=(8, 8))
        style.configure("Sidebar.TCheckbutton", background=BRAND_GRAY, foreground=BRAND_BLACK)
        style.map("Sidebar.TCheckbutton", background=[("active", BRAND_GRAY)])
        style.configure("TNotebook", background=BRAND_WHITE, borderwidth=0)
        style.configure("TNotebook.Tab", padding=(24, 8), background=BRAND_GRAY, foreground=BRAND_BLACK)
        style.map("TNotebook.Tab", background=[("selected", BRAND_WHITE)], foreground=[("selected", BRAND_PRIMARY)])
        style.configure("Treeview", rowheight=40, borderwidth=0, relief="flat", background=BRAND_WHITE, fieldbackground=BRAND_WHITE, foreground=BRAND_BLACK)
        style.configure("Treeview.Heading", background=BRAND_WHITE, foreground=BRAND_BLACK, borderwidth=0, relief="flat", font=("Microsoft YaHei UI", 10, "bold"))
        style.map("Treeview", background=[("selected", BRAND_SOFT_GREEN)], foreground=[("selected", BRAND_BLACK)])

        style.configure("Toast.TFrame", background=BRAND_WHITE)
        style.configure("ToastBrand.TLabel", background=BRAND_WHITE, foreground=BRAND_PRIMARY, font=("Microsoft YaHei UI", 10, "bold"))
        style.configure("ToastTime.TLabel", background=BRAND_WHITE, foreground=BRAND_BLACK)
        style.configure("ToastTitle.TLabel", background=BRAND_WHITE, foreground=BRAND_BLACK, font=("Microsoft YaHei UI", 15, "bold"))
        style.configure("ToastMeta.TLabel", background=BRAND_WHITE, foreground=BRAND_PRIMARY)
        style.configure("ToastBody.TLabel", background=BRAND_WHITE, foreground=BRAND_BLACK)

    def build_logo(self, parent: ttk.Frame) -> None:
        logo = tk.Canvas(parent, width=152, height=38, bg=BRAND_GRAY, bd=0, highlightthickness=0)
        logo.pack(anchor="w")
        font = ("Arial Rounded MT Bold", 22, "bold")
        logo.create_text(3, 20, text="FocusBell", fill="#FFFFFF", font=font, anchor="w")
        logo.create_text(2, 19, text="FocusBell", fill=BRAND_PRIMARY, font=font, anchor="w")
        logo.create_oval(135, 24, 147, 36, fill=BRAND_LIGHT, outline=BRAND_LIGHT)

    def create_nav_button(self, parent: ttk.Frame, key: str, label: str) -> RoundedButton:
        button = RoundedButton(
            parent,
            text=label,
            bg=BRAND_GRAY,
            fg=BRAND_BLACK,
            hover_bg=BRAND_WHITE,
            outside_bg=BRAND_GRAY,
            radius=8,
            height=36,
            align="left",
            font=("Microsoft YaHei UI", 10, "normal"),
            command=lambda view=key: self.set_view(view),
        )
        self.nav_buttons[key] = button
        self.style_nav_button(key)
        return button

    def style_nav_button(self, key: str) -> None:
        button = self.nav_buttons.get(key)
        if not button:
            return
        selected = key == self.current_view.get()
        button.set_style(
            bg=BRAND_PRIMARY if selected else BRAND_GRAY,
            fg=BRAND_WHITE if selected else BRAND_BLACK,
            hover_bg=BRAND_PRIMARY if selected else BRAND_WHITE,
            font=("Microsoft YaHei UI", 10, "bold" if selected else "normal"),
        )

    def set_view(self, view: str) -> None:
        self.current_view.set(view)
        self.refresh()

    def refresh_nav(self) -> None:
        for key in self.nav_buttons:
            self.style_nav_button(key)

    def make_button(self, parent: tk.Misc, text: str, command, variant: str = "secondary") -> RoundedButton:
        if variant == "primary":
            bg, fg, hover = BRAND_PRIMARY, BRAND_WHITE, "#49A977"
        elif variant == "danger":
            bg, fg, hover = BRAND_WHITE, BRAND_DANGER, "#FFF6F6"
        else:
            bg, fg, hover = BRAND_GRAY, BRAND_BLACK, "#F6F6F6"
        return RoundedButton(
            parent,
            text=text,
            command=command,
            bg=bg,
            fg=fg,
            hover_bg=hover,
            outside_bg=BRAND_WHITE,
            radius=10,
            height=36,
            font=("Microsoft YaHei UI", 10, "bold" if variant == "primary" else "normal"),
        )

    def build_summary(self, parent: ttk.Frame) -> None:
        items = [
            ("today", "今天", BRAND_LIGHT),
            ("overdue", "逾期", BRAND_DANGER),
            ("upcoming", "未来七天", BRAND_PRIMARY),
            ("done", "已完成", BRAND_PRIMARY),
        ]
        parent.grid_columnconfigure(0, weight=1)
        parent.grid_columnconfigure(1, weight=1)
        for index, (key, label, color) in enumerate(items):
            item = tk.Frame(parent, bg=BRAND_WHITE, bd=0, highlightthickness=0)
            item.grid(row=index // 2, column=index % 2, sticky="w", padx=(0, 24), pady=(0 if index < 2 else 8, 0))
            dot = tk.Canvas(item, width=12, height=12, bg=BRAND_WHITE, bd=0, highlightthickness=0)
            dot.create_oval(2, 2, 10, 10, fill=color, outline=color)
            dot.pack(side=LEFT, padx=(0, 8), pady=(2, 0))
            tk.Label(item, text=label, bg=BRAND_WHITE, fg=BRAND_DARK_GRAY, font=("Microsoft YaHei UI", 10)).pack(side=LEFT)
            value = tk.Label(item, text="0", bg=BRAND_WHITE, fg=BRAND_BLACK, font=("Segoe UI", 12, "bold"))
            value.pack(side=LEFT, padx=(8, 0))
            self.summary_labels[key] = value

    def build_ui(self) -> None:
        root = ttk.Frame(self.root, style="Root.TFrame")
        root.pack(fill=BOTH, expand=True)

        sidebar = ttk.Frame(root, style="Sidebar.TFrame", padding=(16, 24))
        sidebar.pack(side=LEFT, fill=Y)
        sidebar.configure(width=168)
        sidebar.pack_propagate(False)

        self.build_logo(sidebar)
        ttk.Label(sidebar, text="今天先收口", style="SidebarHint.TLabel").pack(anchor="w", pady=(8, 24))

        for key, label in [
            ("today", "今天"),
            ("upcoming", "未来"),
            ("inbox", "收件箱"),
            ("overdue", "已逾期"),
            ("all", "全部"),
            ("done", "已完成"),
        ]:
            self.create_nav_button(sidebar, key, label).pack(fill=X, pady=(0, 8))

        ttk.Separator(sidebar).pack(fill=X, pady=16)
        ttk.Checkbutton(sidebar, text="显示已完成", variable=self.show_done_var, command=self.refresh, style="Sidebar.TCheckbutton").pack(anchor="w")
        ttk.Checkbutton(sidebar, text="窗口置顶", variable=self.topmost_var, command=self.toggle_topmost, style="Sidebar.TCheckbutton").pack(anchor="w", pady=(8, 0))
        ttk.Label(sidebar, textvariable=self.status_var, style="SidebarHint.TLabel", wraplength=145).pack(side="bottom", fill=X)

        main = ttk.Frame(root, style="Root.TFrame", padding=(16, 16, 16, 16))
        main.pack(side=LEFT, fill=BOTH, expand=True)

        command_shadow = tk.Frame(main, bg=BRAND_SHADOW, bd=0, highlightthickness=0)
        command_shadow.pack(fill=X)
        command = tk.Frame(
            command_shadow,
            bg=BRAND_WHITE,
            bd=0,
            highlightbackground=BRAND_GRAY,
            highlightthickness=1,
            padx=24,
            pady=16,
        )
        command.pack(fill=X, expand=True, padx=(0, 2), pady=(0, 2))
        ttk.Label(command, text="快速添加", style="Title.TLabel").pack(anchor="w")
        self.quick_entry = ttk.Entry(command, textvariable=self.quick_var)
        self.quick_entry.pack(fill=X, pady=(8, 8))
        self.quick_entry.bind("<Return>", lambda _event: self.add_quick_task())

        custom_time = tk.Frame(command, bg=BRAND_WHITE, bd=0, highlightthickness=0)
        custom_time.pack(fill=X, pady=(0, 8))
        tk.Label(custom_time, text="自定义提醒时间", bg=BRAND_WHITE, fg=BRAND_DARK_GRAY, font=("Microsoft YaHei UI", 10)).pack(anchor="w")
        time_fields = tk.Frame(custom_time, bg=BRAND_WHITE, bd=0, highlightthickness=0)
        time_fields.pack(fill=X, pady=(8, 0))
        tk.Label(time_fields, text="日期", bg=BRAND_WHITE, fg=BRAND_DARK_GRAY, font=("Microsoft YaHei UI", 9)).pack(side=LEFT, padx=(0, 6))
        ttk.Entry(time_fields, textvariable=self.quick_date_var, width=12).pack(side=LEFT, padx=(0, 12))
        tk.Label(time_fields, text="时间", bg=BRAND_WHITE, fg=BRAND_DARK_GRAY, font=("Microsoft YaHei UI", 9)).pack(side=LEFT, padx=(0, 6))
        ttk.Entry(time_fields, textvariable=self.quick_time_var, width=8).pack(side=LEFT)
        self.make_button(custom_time, "按时间添加", self.add_custom_time_task).pack(fill=X, pady=(8, 0))

        command_actions = tk.Frame(command, bg=BRAND_WHITE, bd=0, highlightthickness=0)
        command_actions.pack(fill=X)
        action_row = tk.Frame(command_actions, bg=BRAND_WHITE, bd=0, highlightthickness=0)
        action_row.pack(fill=X)
        self.make_button(action_row, "添加", self.add_quick_task, "primary").pack(side=LEFT, fill=X, expand=True)
        self.make_button(action_row, "清空", lambda: self.quick_var.set(""), "danger").pack(side=LEFT, fill=X, expand=True, padx=(8, 0))
        preset_row = tk.Frame(command_actions, bg=BRAND_WHITE, bd=0, highlightthickness=0)
        preset_row.pack(fill=X, pady=(8, 0))
        self.make_button(preset_row, "10 分钟后", lambda: self.quick_preset(10)).pack(side=LEFT, fill=X, expand=True)
        self.make_button(preset_row, "明早 9 点", self.quick_tomorrow).pack(side=LEFT, fill=X, expand=True, padx=(8, 0))

        summary_shadow = tk.Frame(main, bg=BRAND_SHADOW, bd=0, highlightthickness=0)
        summary_shadow.pack(fill=X, pady=(16, 16))
        summary = tk.Frame(
            summary_shadow,
            bg=BRAND_WHITE,
            bd=0,
            highlightbackground=BRAND_GRAY,
            highlightthickness=1,
            padx=24,
            pady=16,
        )
        summary.pack(fill=X, expand=True, padx=(0, 2), pady=(0, 2))
        self.build_summary(summary)

        self.notebook = ttk.Notebook(main)
        self.notebook.pack(fill=BOTH, expand=True)

        tasks_tab = ttk.Frame(self.notebook, style="Surface.TFrame", padding=(16, 16))
        detail_tab = ttk.Frame(self.notebook, style="Surface.TFrame", padding=(24, 24))
        self.notebook.add(tasks_tab, text="任务")
        self.notebook.add(detail_tab, text="详情")

        toolbar = ttk.Frame(tasks_tab, style="Surface.TFrame")
        toolbar.pack(fill=X, pady=(0, 16))
        self.view_title = ttk.Label(toolbar, text="今天", style="PageTitle.TLabel")
        self.view_title.pack(anchor="w")
        tool_actions = ttk.Frame(toolbar, style="Surface.TFrame")
        tool_actions.pack(fill=X, pady=(8, 0))
        self.make_button(tool_actions, "稍后", lambda: self.snooze_selected(10)).pack(side=LEFT, fill=X, expand=True)
        self.make_button(tool_actions, "删除", self.delete_selected, "danger").pack(side=LEFT, fill=X, expand=True, padx=(8, 0))
        self.make_button(tool_actions, "完成", self.complete_selected).pack(side=LEFT, fill=X, expand=True, padx=(8, 0))
        self.make_button(tool_actions, "详情", self.open_detail_selected).pack(side=LEFT, fill=X, expand=True, padx=(8, 0))

        search_bar = ttk.Frame(tasks_tab, style="Surface.TFrame")
        search_bar.pack(fill=X, pady=(0, 16))
        ttk.Label(search_bar, text="搜索", style="Muted.TLabel").pack(side=LEFT, padx=(0, 8))
        search = ttk.Entry(search_bar, textvariable=self.search_var)
        search.pack(side=LEFT, fill=X, expand=True)
        search.bind("<KeyRelease>", lambda _event: self.refresh())

        table_shadow = tk.Frame(tasks_tab, bg=BRAND_SHADOW, bd=0, highlightthickness=0)
        table_shadow.pack(fill=BOTH, expand=True)
        table_area = tk.Frame(
            table_shadow,
            bg=BRAND_WHITE,
            bd=0,
            highlightbackground=BRAND_GRAY,
            highlightthickness=1,
        )
        table_area.pack(fill=BOTH, expand=True, padx=(0, 2), pady=(0, 2))
        columns = ("priority", "title", "due", "list", "status")
        self.tree = ttk.Treeview(table_area, columns=columns, show="headings", selectmode="browse")
        headings = {
            "priority": "",
            "title": "任务",
            "due": "提醒",
            "list": "列表",
            "status": "状态",
        }
        for key, title in headings.items():
            self.tree.heading(key, text=title)
        self.tree.column("priority", width=32, stretch=False, anchor="center")
        self.tree.column("title", width=170, stretch=True)
        self.tree.column("due", width=98, stretch=False)
        self.tree.column("list", width=58, stretch=False, anchor="center")
        self.tree.column("status", width=72, stretch=False, anchor="center")
        self.tree.pack(side=LEFT, fill=BOTH, expand=True)
        self.tree.bind("<<TreeviewSelect>>", self.on_select)
        self.tree.bind("<Double-1>", lambda _event: self.complete_selected())
        self.tree.tag_configure("p1", foreground=PRIORITY_COLORS[1])
        self.tree.tag_configure("p2", foreground=PRIORITY_COLORS[2])
        self.tree.tag_configure("p3", foreground=BRAND_BLACK)
        self.tree.tag_configure("p4", foreground=PRIORITY_COLORS[4])
        self.tree.tag_configure("done", foreground=BRAND_PRIMARY)
        self.tree.tag_configure("overdue", foreground=BRAND_WARNING)

        scrollbar = ttk.Scrollbar(table_area, orient="vertical", command=self.tree.yview)
        scrollbar.pack(side=RIGHT, fill=Y)
        self.tree.configure(yscrollcommand=scrollbar.set)

        self.build_detail_tab(detail_tab)

    def build_detail_tab(self, detail: ttk.Frame) -> None:
        ttk.Label(detail, text="任务详情", style="PageTitle.TLabel").pack(anchor="w")

        ttk.Label(detail, text="标题", style="Muted.TLabel").pack(anchor="w", pady=(16, 4))
        ttk.Entry(detail, textvariable=self.title_var).pack(fill=X)
        ttk.Label(detail, text="备注", style="Muted.TLabel").pack(anchor="w", pady=(12, 4))
        ttk.Entry(detail, textvariable=self.notes_var).pack(fill=X)

        row = ttk.Frame(detail, style="Surface.TFrame")
        row.pack(fill=X, pady=(12, 0))
        left = ttk.Frame(row, style="Surface.TFrame")
        left.pack(side=LEFT, fill=X, expand=True, padx=(0, 8))
        right = ttk.Frame(row, style="Surface.TFrame")
        right.pack(side=LEFT, fill=X, expand=True)
        ttk.Label(left, text="日期", style="Muted.TLabel").pack(anchor="w", pady=(0, 4))
        ttk.Entry(left, textvariable=self.date_var).pack(fill=X)
        ttk.Label(right, text="时间", style="Muted.TLabel").pack(anchor="w", pady=(0, 4))
        ttk.Entry(right, textvariable=self.time_var).pack(fill=X)

        ttk.Label(detail, text="列表", style="Muted.TLabel").pack(anchor="w", pady=(12, 4))
        self.list_combo = ttk.Combobox(detail, textvariable=self.list_var, values=DEFAULT_LISTS, state="normal")
        self.list_combo.pack(fill=X)

        options = ttk.Frame(detail, style="Surface.TFrame")
        options.pack(fill=X, pady=(12, 0))
        priority_box = ttk.Frame(options, style="Surface.TFrame")
        priority_box.pack(side=LEFT, fill=X, expand=True, padx=(0, 8))
        repeat_box = ttk.Frame(options, style="Surface.TFrame")
        repeat_box.pack(side=LEFT, fill=X, expand=True)
        ttk.Label(priority_box, text="优先级", style="Muted.TLabel").pack(anchor="w", pady=(0, 4))
        ttk.Combobox(priority_box, textvariable=self.priority_var, values=list(PRIORITY_LABELS.values()), state="readonly").pack(fill=X)
        ttk.Label(repeat_box, text="重复", style="Muted.TLabel").pack(anchor="w", pady=(0, 4))
        ttk.Combobox(repeat_box, textvariable=self.repeat_var, values=list(REPEAT_LABELS.values()), state="readonly").pack(fill=X)

        ttk.Checkbutton(detail, text="持续提醒直到处理", variable=self.persistent_var).pack(anchor="w", pady=(14, 0))

        actions = ttk.Frame(detail, style="Surface.TFrame")
        actions.pack(fill=X, pady=(20, 0))
        self.make_button(actions, "保存修改", self.save_detail, "primary").pack(fill=X)
        detail_secondary = ttk.Frame(actions, style="Surface.TFrame")
        detail_secondary.pack(fill=X, pady=(8, 0))
        self.make_button(detail_secondary, "新建为任务", self.add_from_detail).pack(side=LEFT, fill=X, expand=True)
        self.make_button(detail_secondary, "返回任务", lambda: self.notebook.select(0)).pack(side=LEFT, fill=X, expand=True, padx=(8, 0))

    def quick_preset(self, minutes: int) -> None:
        base = self.quick_var.get().strip() or "新提醒"
        due_at = datetime.now() + timedelta(minutes=minutes)
        self.quick_date_var.set(due_at.strftime(DATE_FORMAT))
        self.quick_time_var.set(due_at.strftime(TIME_FORMAT))
        if not self.quick_var.get().strip():
            self.quick_var.set(base)
        self.quick_entry.focus_set()

    def quick_tomorrow(self) -> None:
        base = self.quick_var.get().strip() or "新提醒"
        due_at = datetime.now() + timedelta(days=1)
        self.quick_date_var.set(due_at.strftime(DATE_FORMAT))
        self.quick_time_var.set("09:00")
        if not self.quick_var.get().strip():
            self.quick_var.set(base)
        self.quick_entry.focus_set()

    def add_custom_time_task(self) -> None:
        text = self.quick_var.get().strip()
        if not text:
            messagebox.showwarning(APP_TITLE, "先写下你要提醒的事。")
            return
        try:
            due_at = datetime.strptime(
                f"{self.quick_date_var.get().strip()} {self.quick_time_var.get().strip()}",
                DATETIME_FORMAT,
            )
        except ValueError:
            messagebox.showwarning(APP_TITLE, "自定义提醒时间格式应为日期 2026-06-17，时间 14:30。")
            return

        parsed = QuickParser.parse(text)
        now = datetime.now().isoformat(timespec="seconds")
        task = Task(
            id=str(uuid.uuid4()),
            title=parsed["title"],
            due_at=due_at.isoformat(timespec="minutes"),
            list_name=parsed["list_name"],
            priority=parsed["priority"],
            repeat=parsed["repeat"],
            created_at=now,
            updated_at=now,
        )
        self.store.add(task)
        self.quick_var.set("")
        self.selected_id = task.id
        self.current_view.set("today" if self.is_today(task) else "upcoming")
        self.refresh()
        self.status_var.set(f"已按自定义时间添加：{task.title}")

    def add_quick_task(self) -> None:
        text = self.quick_var.get().strip()
        if not text:
            messagebox.showwarning(APP_TITLE, "先写下你要提醒的事。")
            return
        parsed = QuickParser.parse(text)
        due_at = parsed["due_at"] or (datetime.now() + timedelta(minutes=30))
        now = datetime.now().isoformat(timespec="seconds")
        task = Task(
            id=str(uuid.uuid4()),
            title=parsed["title"],
            due_at=due_at.isoformat(timespec="minutes"),
            list_name=parsed["list_name"],
            priority=parsed["priority"],
            repeat=parsed["repeat"],
            created_at=now,
            updated_at=now,
        )
        self.store.add(task)
        self.quick_var.set("")
        self.selected_id = task.id
        self.current_view.set("today" if self.is_today(task) else "upcoming")
        self.refresh()
        self.status_var.set(f"已添加：{task.title}")

    def add_from_detail(self) -> None:
        task = self.task_from_detail()
        if not task:
            return
        self.store.add(task)
        self.selected_id = task.id
        self.current_view.set("today" if self.is_today(task) else "upcoming")
        self.refresh()
        self.notebook.select(0)
        self.status_var.set(f"已新建：{task.title}")

    def task_from_detail(self, existing: Task | None = None) -> Task | None:
        title = self.title_var.get().strip()
        if not title:
            messagebox.showwarning(APP_TITLE, "标题不能为空。")
            return None
        try:
            due_at = datetime.strptime(f"{self.date_var.get().strip()} {self.time_var.get().strip()}", DATETIME_FORMAT)
        except ValueError:
            messagebox.showwarning(APP_TITLE, "时间格式应为 2026-06-17 和 14:30。")
            return None
        now = datetime.now().isoformat(timespec="seconds")
        task = existing or Task(id=str(uuid.uuid4()), created_at=now)
        task.title = title
        task.notes = self.notes_var.get().strip()
        task.due_at = due_at.isoformat(timespec="minutes")
        task.list_name = self.list_var.get().strip() or "个人"
        task.priority = self.priority_from_label(self.priority_var.get())
        task.repeat = self.repeat_from_label(self.repeat_var.get())
        task.persistent = self.persistent_var.get()
        if not existing:
            task.completed = False
        task.notified_key = ""
        task.updated_at = now
        return task

    def save_detail(self) -> None:
        task = self.store.get(self.selected_id)
        if not task:
            self.add_from_detail()
            return
        if not self.task_from_detail(task):
            return
        self.store.save()
        self.refresh()
        self.status_var.set(f"已保存：{task.title}")

    def open_detail_selected(self) -> None:
        task = self.selected_task(show_message=False)
        if task:
            self.load_detail(task)
        self.notebook.select(1)

    def on_select(self, _event: object | None = None) -> None:
        selection = self.tree.selection()
        self.selected_id = selection[0] if selection else None
        task = self.store.get(self.selected_id)
        if task:
            self.load_detail(task)

    def load_detail(self, task: Task) -> None:
        due = task.due_datetime or datetime.now()
        self.title_var.set(task.title)
        self.notes_var.set(task.notes)
        self.date_var.set(due.strftime(DATE_FORMAT))
        self.time_var.set(due.strftime(TIME_FORMAT))
        self.list_var.set(task.list_name)
        self.priority_var.set(PRIORITY_LABELS.get(task.priority, "普通"))
        self.repeat_var.set(REPEAT_LABELS.get(task.repeat, "不重复"))
        self.persistent_var.set(task.persistent)

    def refresh(self) -> None:
        self.refresh_nav()
        self.update_list_combo()
        self.update_summary()
        self.view_title.configure(text=self.view_label())
        for item in self.tree.get_children():
            self.tree.delete(item)

        for task in self.filtered_tasks():
            due = task.due_datetime
            due_text = due.strftime("%m-%d %H:%M") if due else "未安排"
            status = self.status_for(task)
            if task.completed:
                status = "● 完成"
            elif due and due < datetime.now():
                status = "● 逾期"
            repeat = REPEAT_LABELS.get(task.repeat, "")
            if repeat != "不重复" and not task.completed:
                status = f"{status} · {repeat}"
            values = (
                self.priority_mark(task),
                task.title,
                due_text,
                task.list_name,
                status,
            )
            if task.completed:
                tags = ("done",)
            elif due and due < datetime.now():
                tags = ("overdue",)
            else:
                tags = (f"p{task.priority}",)
            self.tree.insert("", END, iid=task.id, values=values, tags=tags)

        if self.selected_id and self.tree.exists(self.selected_id):
            self.tree.selection_set(self.selected_id)
            self.tree.focus(self.selected_id)
        self.update_status_line()

    def filtered_tasks(self) -> list[Task]:
        query = self.search_var.get().strip().lower()
        view = self.current_view.get()
        tasks = []
        for task in self.store.tasks:
            if task.completed and not (self.show_done_var.get() or view == "done"):
                continue
            if query and query not in f"{task.title} {task.notes} {task.list_name}".lower():
                continue
            if self.belongs_to_view(task, view):
                tasks.append(task)
        return sorted(tasks, key=self.sort_key)

    def belongs_to_view(self, task: Task, view: str) -> bool:
        due = task.due_datetime
        today = datetime.now().date()
        if view == "done":
            return task.completed
        if task.completed:
            return self.show_done_var.get()
        if view == "today":
            return bool(due and due.date() == today)
        if view == "upcoming":
            return bool(due and due.date() >= today)
        if view == "inbox":
            return not due
        if view == "overdue":
            return bool(due and due < datetime.now())
        return True

    def sort_key(self, task: Task) -> tuple:
        due = task.due_datetime or datetime.max
        return (task.completed, due, task.priority, task.created_at)

    def update_summary(self) -> None:
        now = datetime.now()
        today = now.date()
        today_count = sum(1 for task in self.store.tasks if not task.completed and task.due_datetime and task.due_datetime.date() == today)
        overdue_count = sum(1 for task in self.store.tasks if not task.completed and task.due_datetime and task.due_datetime < now)
        upcoming_count = sum(1 for task in self.store.tasks if not task.completed and task.due_datetime and today <= task.due_datetime.date() <= today + timedelta(days=7))
        done_count = sum(1 for task in self.store.tasks if task.completed)
        values = {
            "today": today_count,
            "overdue": overdue_count,
            "upcoming": upcoming_count,
            "done": done_count,
        }
        for key, value in values.items():
            label = self.summary_labels.get(key)
            if label:
                label.configure(text=str(value))

    def update_list_combo(self) -> None:
        self.list_combo.configure(values=self.store.list_names())

    def update_status_line(self) -> None:
        active = [task for task in self.store.tasks if not task.completed and task.due_datetime]
        if not active:
            self.status_var.set("没有待提醒任务")
            return
        next_task = min(active, key=lambda task: task.due_datetime or datetime.max)
        due = next_task.due_datetime
        self.status_var.set(f"下一条：{next_task.title}\n{due.strftime(DATETIME_FORMAT) if due else ''}")

    def view_label(self) -> str:
        return {
            "today": "今天",
            "upcoming": "未来",
            "inbox": "收件箱",
            "overdue": "已逾期",
            "all": "全部",
            "done": "已完成",
        }.get(self.current_view.get(), "任务")

    def status_for(self, task: Task) -> str:
        if task.completed:
            return "完成"
        due = task.due_datetime
        if not due:
            return "待安排"
        seconds = (due - datetime.now()).total_seconds()
        if seconds < 0:
            return "逾期"
        minutes = max(1, int(seconds // 60))
        if minutes < 60:
            return f"{minutes} 分钟"
        hours = minutes // 60
        if hours < 24:
            return f"{hours} 小时"
        return f"{hours // 24} 天"

    def priority_mark(self, task: Task) -> str:
        return {1: "!!!", 2: "!!", 3: "!", 4: "·"}.get(task.priority, "!")

    def complete_selected(self) -> None:
        task = self.selected_task()
        if task:
            self.complete_task(task.id)

    def delete_selected(self) -> None:
        task = self.selected_task()
        if not task:
            return
        if messagebox.askyesno(APP_TITLE, f"删除“{task.title}”？"):
            self.store.delete(task.id)
            self.selected_id = None
            self.refresh()

    def snooze_selected(self, minutes: int) -> None:
        task = self.selected_task()
        if task:
            self.snooze_task(task.id, minutes)

    def selected_task(self, show_message: bool = True) -> Task | None:
        self.on_select()
        task = self.store.get(self.selected_id)
        if not task and show_message:
            messagebox.showinfo(APP_TITLE, "先选中一个任务。")
        return task

    def complete_task(self, task_id: str) -> None:
        task = self.store.get(task_id)
        if not task:
            return
        next_due = self.next_repeat_time(task)
        if next_due:
            task.due_at = next_due.isoformat(timespec="minutes")
            task.notified_key = ""
            task.snooze_count = 0
            task.touch()
            self.status_var.set(f"已完成本次，下一次 {next_due.strftime(DATETIME_FORMAT)}")
        else:
            task.completed = True
            task.touch()
            self.status_var.set(f"已完成：{task.title}")
        self.store.save()
        self.refresh()

    def next_repeat_time(self, task: Task) -> datetime | None:
        due = task.due_datetime
        if not due or task.repeat == "none":
            return None
        if task.repeat == "daily":
            return due + timedelta(days=1)
        if task.repeat == "weekly":
            return due + timedelta(days=7)
        if task.repeat == "monthly":
            year = due.year + (1 if due.month == 12 else 0)
            month = 1 if due.month == 12 else due.month + 1
            day = min(due.day, calendar.monthrange(year, month)[1])
            return due.replace(year=year, month=month, day=day)
        return None

    def snooze_task(self, task_id: str, minutes: int, quiet: bool = False) -> None:
        task = self.store.get(task_id)
        if not task:
            return
        task.due_at = (datetime.now() + timedelta(minutes=minutes)).isoformat(timespec="minutes")
        task.notified_key = ""
        task.completed = False
        task.snooze_count += 1
        task.touch()
        self.store.save()
        if not quiet:
            self.status_var.set(f"已稍后 {minutes} 分钟：{task.title}")
        self.refresh()

    def check_due_tasks(self) -> None:
        now = datetime.now()
        changed = False
        for task in list(self.store.tasks):
            due = task.due_datetime
            if task.completed or not due:
                continue
            if due <= now and task.notified_key != task.due_key:
                task.notified_key = task.due_key
                changed = True
                self.show_toast(task)
        if changed:
            self.store.save()
            self.refresh()
        self.root.after(1000, self.check_due_tasks)

    def show_toast(self, task: Task) -> None:
        try:
            winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
        except Exception:
            pass
        toast = ReminderToast(self, task)
        self.active_toasts.append(toast)

        def cleanup(_event: object | None = None, current: ReminderToast = toast) -> None:
            if current in self.active_toasts:
                self.active_toasts.remove(current)

        toast.bind("<Destroy>", cleanup, add="+")

    def priority_from_label(self, label: str) -> int:
        reverse = {value: key for key, value in PRIORITY_LABELS.items()}
        return reverse.get(label, 3)

    def repeat_from_label(self, label: str) -> str:
        reverse = {value: key for key, value in REPEAT_LABELS.items()}
        return reverse.get(label, "none")

    def is_today(self, task: Task) -> bool:
        due = task.due_datetime
        return bool(due and due.date() == datetime.now().date())

    def toggle_topmost(self) -> None:
        self.root.attributes("-topmost", self.topmost_var.get())

    def on_close(self) -> None:
        answer = messagebox.askyesnocancel(APP_TITLE, "要退出 FocusBell 吗？\n选择“否”会最小化，提醒继续运行。")
        if answer is None:
            return
        if answer is False:
            self.root.iconify()
            return
        self.root.destroy()

    def run(self) -> None:
        self.root.mainloop()


def main() -> None:
    if os.name != "nt":
        print("FocusBell 主要面向 Windows 桌面，会尝试用 Tkinter 启动。", file=sys.stderr)
    app = FocusBellApp()
    app.run()


if __name__ == "__main__":
    main()
