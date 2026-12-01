"""Native hint requests with suggestions that never overwrite typed text."""

import tkinter as tk
from tkinter import font, ttk

from NetUtils import HintStatus

from .theme import ACCENT, MESSAGE_COLORS, PANEL, SUBTLE, SURFACE, TEXT
from .widgets import Tooltip


class HintTable(ttk.Frame):
    """Wrapped, per-cell colors using portable Tk drawing rather than native tree rows."""
    columns = (("Receiving Player", 160), ("Item", 230), ("Finding Player", 160),
               ("Location", 230), ("Status", 120))

    def __init__(self, parent):
        super().__init__(parent)
        self.rows = []
        self.selected = None
        self.text_font = font.nametofont("TkDefaultFont")
        self.header = tk.Canvas(self, background=PANEL, highlightthickness=0,
                                height=self.text_font.metrics("linespace") + 20)
        self.header.grid(row=0, column=0, sticky="ew")
        self.canvas = tk.Canvas(self, background=SURFACE, highlightthickness=0, takefocus=True,
                                yscrollincrement=24)
        self.canvas.grid(row=1, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(self, command=self.canvas.yview)
        scrollbar.grid(row=0, column=1, rowspan=2, sticky="ns")
        self.canvas.configure(yscrollcommand=scrollbar.set)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        self.canvas.bind("<Configure>", lambda _: self.redraw())
        self.canvas.bind("<Button-1>", self.select_row)
        self.canvas.bind("<MouseWheel>", self.wheel)
        self.canvas.bind("<Button-4>", lambda _: self.scroll(-3))
        self.canvas.bind("<Button-5>", lambda _: self.scroll(3))
        for key, amount, units in (("Up", -1, "units"), ("Down", 1, "units"),
                                   ("Prior", -1, "pages"), ("Next", 1, "pages")):
            self.canvas.bind(f"<{key}>", lambda _, n=amount, u=units: self.scroll(n, u))

    def scroll(self, amount, units="units"):
        self.canvas.yview_scroll(amount, units)
        return "break"

    def wheel(self, event):
        return self.scroll(-max(1, abs(event.delta) // 120) * (1 if event.delta > 0 else -1))

    def set_rows(self, rows):
        if rows != self.rows:
            self.rows = rows
            self.selected = None
            self.redraw()

    def redraw(self):
        width = self.canvas.winfo_width()
        if width <= 1:
            return
        position = self.canvas.yview()[0]
        self.header.delete("all")
        self.canvas.delete("all")
        total = sum(weight for _, weight in self.columns)
        widths = [width * weight / total for _, weight in self.columns]
        x = 0
        for (label, _), column_width in zip(self.columns, widths):
            self.header.create_text(x + column_width / 2, self.header.winfo_reqheight() / 2,
                                    text=label, fill=ACCENT, font=self.text_font)
            x += column_width
        y = 0
        for index, (values, colors) in enumerate(self.rows):
            background = self.canvas.create_rectangle(0, y, width, y, outline="",
                          fill=SUBTLE if self.selected == index else PANEL if index % 2 else SURFACE,
                          tags=(f"row_{index}", f"background_{index}"))
            x, bottom = 0, y + self.text_font.metrics("linespace") + 16
            for value, color, column_width in zip(values, colors, widths):
                cell = self.canvas.create_text(x + 8, y + 8, anchor="nw", text=value,
                       fill=MESSAGE_COLORS[color], font=self.text_font, width=max(1, column_width - 16),
                       tags=(f"row_{index}",))
                bottom = max(bottom, self.canvas.bbox(cell)[3] + 8)
                x += column_width
            self.canvas.coords(background, 0, y, width, bottom)
            y = bottom
        self.canvas.configure(scrollregion=(0, 0, width, y))
        self.canvas.yview_moveto(position)

    def select_row(self, event):
        self.canvas.focus_set()
        hits = self.canvas.find_overlapping(event.x, self.canvas.canvasy(event.y),
                                            event.x, self.canvas.canvasy(event.y))
        for hit in reversed(hits):
            tag = next((tag for tag in self.canvas.gettags(hit) if tag.startswith("row_")), None)
            if tag:
                if self.selected is not None:
                    self.canvas.itemconfigure(f"background_{self.selected}", fill=PANEL if self.selected % 2 else SURFACE)
                self.selected = int(tag[4:])
                self.canvas.itemconfigure(f"background_{self.selected}", fill=SUBTLE)
                break


class HintsView:
    def __init__(self, app, parent):
        self.app, self.parent = app, parent
        row = ttk.Frame(parent)
        row.pack(fill="x")
        ttk.Label(row, text="New Hint:").pack(side="left")
        self.query = tk.StringVar()
        self.entry = ttk.Entry(row, textvariable=self.query)
        self.entry.pack(side="left", fill="x", expand=True)
        self.entry.bind("<Return>", self.submit)
        self.entry.bind("<Down>", self.focus_matches)
        self.entry.bind("<Escape>", self.dismiss)
        self.entry.bind("<FocusOut>", self.defer_dismiss)
        Tooltip(self.entry, "Type at least 3 characters to find an item. Choose a match or press Enter to request a hint.")
        ttk.Button(row, text="Hint", style="Primary.TButton", command=self.submit).pack(side="right", padx=(0, 4))
        self.table = HintTable(parent)
        self.table.pack(fill="both", expand=True)
        self.popup = ttk.Frame(parent)
        self.matches = tk.Listbox(self.popup, background=PANEL, foreground=TEXT, selectbackground=SUBTLE,
                                  selectforeground=TEXT, font="TkDefaultFont", borderwidth=0,
                                  highlightthickness=1, highlightbackground=SUBTLE, exportselection=False)
        match_scroll = ttk.Scrollbar(self.popup, command=self.matches.yview)
        self.matches.configure(yscrollcommand=match_scroll.set)
        match_scroll.pack(side="right", fill="y")
        self.matches.pack(fill="both", expand=True)
        self.matches.bind("<ButtonRelease-1>", self.choose)
        self.matches.bind("<Return>", self.choose)
        self.matches.bind("<Escape>", self.dismiss)
        self.matches.bind("<FocusOut>", self.defer_dismiss)
        parent.bind("<Unmap>", self.dismiss, add="+")
        parent.bind("<Configure>", self.dismiss, add="+")
        self.query.trace_add("write", self.suggest)

    def refresh(self, hints):
        ctx = self.app.ctx
        status_names = {HintStatus.HINT_FOUND: "Found", HintStatus.HINT_UNSPECIFIED: "Unspecified",
                        HintStatus.HINT_NO_PRIORITY: "No Priority", HintStatus.HINT_AVOID: "Avoid",
                        HintStatus.HINT_PRIORITY: "Priority"}
        status_colors = {HintStatus.HINT_FOUND: "green", HintStatus.HINT_UNSPECIFIED: "white",
                         HintStatus.HINT_NO_PRIORITY: "cyan", HintStatus.HINT_AVOID: "salmon",
                         HintStatus.HINT_PRIORITY: "plum"}
        rows = []
        for hint in hints:
            status = hint.get("status") or (HintStatus.HINT_FOUND if hint["found"] else HintStatus.HINT_UNSPECIFIED)
            values = (
                ctx.player_names.get(hint["receiving_player"], "?"),
                ctx.item_names.lookup_in_slot(hint["item"], hint["receiving_player"]),
                ctx.player_names.get(hint["finding_player"], "?"),
                ctx.location_names.lookup_in_slot(hint["location"], hint["finding_player"]),
                status_names.get(status, "Unknown"),
            )
            flags = hint.get("item_flags", 0)
            colors = (
                "magenta" if ctx.slot_concerns_self(hint["receiving_player"]) else "yellow",
                "plum" if flags & 1 else "slateblue" if flags & 2 else "salmon" if flags & 4 else "cyan",
                "magenta" if ctx.slot_concerns_self(hint["finding_player"]) else "yellow",
                "green", status_colors.get(status, "red"),
            )
            rows.append((values, colors))
        self.table.set_rows(rows)

    def suggest(self, *_):
        query = self.query.get().strip().casefold()
        self.matches.delete(0, "end")
        if len(query) < 3 or not self.app.ctx.game or not self.entry.winfo_ismapped():
            self.dismiss()
            return
        names = self.app.ctx.item_names[self.app.ctx.game].values()
        matches = sorted({name for name in names if query in name.casefold()}, key=str.casefold)
        if not matches:
            self.dismiss()
            return
        self.matches.insert("end", *matches)
        self.matches.configure(height=min(8, len(matches)))
        self.popup.place(x=self.entry.winfo_x(), y=self.entry.winfo_height(), width=self.entry.winfo_width())
        self.popup.lift()

    def focus_matches(self, *_):
        if self.matches.size() and self.popup.winfo_ismapped():
            self.matches.focus_set()
            self.matches.selection_set(0)
            self.matches.activate(0)
            return "break"

    def choose(self, *_):
        selected = self.matches.curselection()
        if selected:
            self.query.set(self.matches.get(selected[0]))
            self.dismiss()
            self.entry.focus_set()
            self.entry.icursor("end")
        return "break"

    def dismiss(self, *_):
        self.popup.place_forget()
        return "break"

    def defer_dismiss(self, *_):
        def check():
            if self.parent.winfo_exists() and self.parent.focus_get() not in (self.entry, self.matches):
                self.dismiss()
        self.parent.after_idle(check)

    def submit(self, *_):
        query = self.query.get().strip()
        self.dismiss()
        if query:
            command = "!hint " + query
            self.app.ctx.on_ui_command(command)
            self.app.commandprocessor(command)
        return "break"
