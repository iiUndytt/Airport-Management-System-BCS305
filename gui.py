# gui.py - a desktop interface for the airport system
# Uses the same models.py and services.py as the console menu, so no logic is duplicated.
#
# Run it with:  python gui.py            (starts with sample data)
#               python gui.py --empty    (starts with nothing in it)
#
# Only needs Python's built-in tkinter, nothing to install.

import sys
import tkinter as tk
from tkinter import ttk
from tkinter import font as tkfont
from datetime import datetime, timedelta

from models import AirportError, ALLOWED_CHANGES
from services import FlightService, BookingService, AirportSettings

# ---------- look and feel (airport wayfinding: deep ink blue + signage yellow) ----------

INK = "#0B1F3A"          # sidebar and headings
INK_SOFT = "#152C4E"     # hover / active on the sidebar
SIGN = "#FFC72C"         # signage yellow, the one accent colour
SIGN_DARK = "#F2B705"
PAPER = "#F3F5F8"        # window background
CARD = "#FFFFFF"
LINE = "#DDE3EA"
TEXT = "#14233B"
MUTED = "#6B7A90"
OK = "#15803D"
BAD = "#B91C1C"

# soft row colours so a status is readable at a glance
ROW_TAGS = {
    "Boarding":   {"background": "#E8F6EC"},
    "Delayed":    {"background": "#FFF5DB"},
    "Cancelled":  {"background": "#FDECEC", "foreground": "#8F1D1D"},
    "Departed":   {"foreground": MUTED},
    "Checked in": {"background": "#E9F1FB"},
    "Boarded":    {"background": "#E8F6EC"},
    "In use":     {"background": "#FFF5DB"},
}

STATUS_DOT = {
    "Scheduled": "●", "Boarding": "●", "Delayed": "●", "Cancelled": "●", "Departed": "●",
}


def pick_font():
    available = set(tkfont.families())
    for name in ("Segoe UI", "SF Pro Text", "Helvetica Neue", "Inter", "Ubuntu", "DejaVu Sans", "Arial"):
        if name in available:
            return name
    return "TkDefaultFont"


# ---------- small reusable widgets ----------

class FlatButton(tk.Label):
    """A label that behaves like a button, so colours look the same on Windows, Mac and Linux."""

    STYLES = {
        "primary":   (SIGN, SIGN_DARK, INK),
        "secondary": ("#E6EBF1", "#D5DCE5", TEXT),
        "danger":    ("#FBE4E4", "#F6CFCF", BAD),
    }

    def __init__(self, parent, text, command, kind="primary", font=None):
        self.normal, self.hover, fg = self.STYLES[kind]
        super().__init__(parent, text=text, bg=self.normal, fg=fg, font=font,
                         padx=16, pady=8, cursor="hand2")
        self.command = command
        self.bind("<Enter>", lambda e: self.config(bg=self.hover))
        self.bind("<Leave>", lambda e: self.config(bg=self.normal))
        self.bind("<Button-1>", lambda e: self.command())


class StatCard(tk.Frame):
    def __init__(self, parent, label, fonts):
        super().__init__(parent, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        self.value = tk.Label(self, text="0", bg=CARD, fg=INK, font=fonts["big"], anchor="w")
        self.value.pack(fill="x", padx=18, pady=(14, 0))
        tk.Label(self, text=label, bg=CARD, fg=MUTED, font=fonts["small"], anchor="w").pack(
            fill="x", padx=18, pady=(0, 14))

    def set(self, value):
        self.value.config(text=str(value))


class FormDialog(tk.Toplevel):
    """A small pop-up form. on_submit(values) may raise AirportError to show a message
    inside the dialog; if it returns normally the dialog closes."""

    def __init__(self, app, title, fields, submit_text, on_submit):
        super().__init__(app, bg=CARD)
        self.title(title)
        self.resizable(False, False)
        self.transient(app)
        self.on_submit = on_submit
        self.widgets = {}
        f = app.fonts

        tk.Frame(self, bg=SIGN, height=4).pack(fill="x")
        tk.Label(self, text=title, bg=CARD, fg=INK, font=f["h2"]).pack(anchor="w", padx=24, pady=(18, 6))

        body = tk.Frame(self, bg=CARD)
        body.pack(fill="x", padx=24)
        first = None
        for field in fields:
            tk.Label(body, text=field["label"], bg=CARD, fg=MUTED, font=f["small"]).pack(
                anchor="w", pady=(10, 3))
            if "choices" in field:
                widget = ttk.Combobox(body, values=field["choices"], state="readonly", width=34)
                widget.set(field.get("default") or (field["choices"][0] if field["choices"] else ""))
            else:
                widget = ttk.Entry(body, width=36)
                widget.insert(0, field.get("default", ""))
            widget.pack(fill="x", ipady=3)
            self.widgets[field["key"]] = widget
            first = first or widget

        self.error = tk.Label(self, text="", bg=CARD, fg=BAD, font=f["small"],
                              wraplength=320, justify="left", anchor="w")
        self.error.pack(fill="x", padx=24, pady=(12, 0))

        buttons = tk.Frame(self, bg=CARD)
        buttons.pack(fill="x", padx=24, pady=(10, 20))
        FlatButton(buttons, submit_text, self.submit, "primary", f["bold"]).pack(side="right")
        FlatButton(buttons, "Cancel", self.destroy, "secondary", f["bold"]).pack(side="right", padx=(0, 8))

        self.bind("<Return>", lambda e: self.submit())
        self.bind("<Escape>", lambda e: self.destroy())

        self.update_idletasks()
        x = app.winfo_rootx() + (app.winfo_width() - self.winfo_width()) // 2
        y = app.winfo_rooty() + (app.winfo_height() - self.winfo_height()) // 3
        self.geometry(f"+{max(x, 0)}+{max(y, 0)}")
        self.grab_set()
        if first:
            first.focus_set()

    def submit(self):
        values = {key: w.get().strip() for key, w in self.widgets.items()}
        try:
            self.on_submit(values)
        except AirportError as error:
            self.error.config(text=str(error))
            return
        self.destroy()


# ---------- pages ----------

class Page(tk.Frame):
    title = ""
    subtitle = ""

    def __init__(self, parent, app):
        super().__init__(parent, bg=PAPER)
        self.app = app
        self.fs = app.flight_service
        self.bs = app.booking_service
        self.tree = None

    def toolbar(self, buttons):
        bar = tk.Frame(self, bg=PAPER)
        bar.pack(fill="x", pady=(0, 14))
        for text, command, kind in buttons:
            FlatButton(bar, text, command, kind, self.app.fonts["bold"]).pack(side="left", padx=(0, 8))
        return bar

    def table(self, columns):
        card = tk.Frame(self, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        card.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(card, columns=[c[0] for c in columns], show="headings",
                                 selectmode="browse")
        for key, heading, width, anchor in columns:
            self.tree.heading(key, text=heading, anchor=anchor)
            self.tree.column(key, width=width, anchor=anchor, stretch=True)
        scroll = ttk.Scrollbar(card, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        for tag, options in ROW_TAGS.items():
            self.tree.tag_configure(tag, **options)
        return self.tree

    def fill(self, rows):
        """rows: list of (iid, values, tag). Keeps the selected row selected."""
        selected = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        for iid, values, tag in rows:
            self.tree.insert("", "end", iid=iid, values=values, tags=(tag,) if tag else ())
        if selected and self.tree.exists(selected[0]):
            self.tree.selection_set(selected[0])

    def selected(self, what):
        chosen = self.tree.selection()
        if not chosen:
            self.app.toast(f"Select a {what} in the table first.", error=True)
            return None
        return chosen[0]

    def refresh(self):
        pass


class FlightsPage(Page):
    title = "Flights"
    subtitle = "Today's departures, gates and seats."

    def __init__(self, parent, app):
        super().__init__(parent, app)
        cards = tk.Frame(self, bg=PAPER)
        cards.pack(fill="x", pady=(0, 16))
        self.stats = {}
        for i, (key, label) in enumerate([("flights", "Flights"), ("boarding", "Boarding now"),
                                          ("problems", "Delayed or cancelled"),
                                          ("seats", "Seats booked")]):
            card = StatCard(cards, label, app.fonts)
            card.grid(row=0, column=i, sticky="ew", padx=(0 if i == 0 else 12, 0))
            cards.columnconfigure(i, weight=1, uniform="stat")
            self.stats[key] = card

        self.toolbar([("Add flight", self.add_flight, "primary"),
                      ("Change status", self.change_status, "secondary"),
                      ("Assign gate", self.assign_gate, "secondary")])
        self.table([("number", "Flight", 90, "w"), ("route", "Route", 120, "w"),
                    ("departure", "Departure", 150, "w"), ("status", "Status", 130, "w"),
                    ("gate", "Gate", 70, "center"), ("seats", "Seats booked", 110, "center")])

    def add_flight(self):
        soon = (datetime.now() + timedelta(hours=4)).replace(minute=0, second=0, microsecond=0)

        def submit(v):
            if not v["number"]:
                raise AirportError("Enter a flight number, for example EK301.")
            try:
                departure = datetime.strptime(v["departure"], "%Y-%m-%d %H:%M")
            except ValueError:
                raise AirportError("Write the departure like this: 2026-12-24 18:30")
            try:
                capacity = int(v["capacity"])
            except ValueError:
                raise AirportError("Seats must be a whole number, for example 180.")
            flight = self.fs.add_flight(v["number"], v["origin"], v["destination"], departure, capacity)
            self.app.done(f"Added flight {flight.number}.")

        FormDialog(self.app, "Add flight", [
            {"label": "Flight number", "key": "number"},
            {"label": "From (airport code)", "key": "origin", "default": "DXB"},
            {"label": "To (airport code)", "key": "destination"},
            {"label": "Departure (YYYY-MM-DD HH:MM)", "key": "departure",
             "default": f"{soon:%Y-%m-%d %H:%M}"},
            {"label": "Number of seats", "key": "capacity", "default": "180"},
        ], "Add flight", submit)

    def change_status(self):
        number = self.selected("flight")
        if not number:
            return
        flight = self.fs.get_flight(number)
        options = ALLOWED_CHANGES[flight.status]
        if not options:
            self.app.toast(f"{number} is {flight.status}, its status can't change any more.", error=True)
            return

        def submit(v):
            self.fs.change_status(number, v["status"])
            self.app.done(f"{number} is now {v['status']}.", log=False)

        FormDialog(self.app, f"Change status of {number}", [
            {"label": f"Currently {flight.status}. Move to", "key": "status", "choices": options},
        ], "Update status", submit)

    def assign_gate(self):
        number = self.selected("flight")
        if not number:
            return
        if not self.fs.gates:
            self.app.toast("There are no gates yet. Add one on the Gates page.", error=True)
            return

        def submit(v):
            self.fs.assign_gate(number, v["gate"])
            self.app.done(f"{number} is now at gate {v['gate']}.")

        current = self.fs.get_flight(number).gate
        FormDialog(self.app, f"Assign gate to {number}", [
            {"label": "Gate", "key": "gate", "choices": sorted(self.fs.gates),
             "default": current.code if current else None},
        ], "Assign gate", submit)

    def refresh(self):
        flights = self.fs.list_flights()
        rows = []
        booked_total = 0
        for f in flights:
            booked = len(self.bs.bookings_for_flight(f.number))
            booked_total += booked
            rows.append((f.number,
                         (f.number, f"{f.origin}  →  {f.destination}", f"{f.departure:%d %b, %H:%M}",
                          f"{STATUS_DOT[f.status]}  {f.status}", f.gate.code if f.gate else "–",
                          f"{booked} / {f.capacity}"),
                         f.status))
        self.fill(rows)
        self.stats["flights"].set(len(flights))
        self.stats["boarding"].set(sum(f.status == "Boarding" for f in flights))
        self.stats["problems"].set(sum(f.status in ("Delayed", "Cancelled") for f in flights))
        self.stats["seats"].set(booked_total)


class GatesPage(Page):
    title = "Gates"
    subtitle = "Which gates are free and which flight is using them."

    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.toolbar([("Add gate", self.add_gate, "primary")])
        self.table([("code", "Gate", 100, "w"), ("state", "Status", 140, "w"), ("flight", "Flight", 140, "w"),
                    ("route", "Route", 200, "w")])

    def add_gate(self):
        def submit(v):
            if not v["code"]:
                raise AirportError("Enter a gate code, for example C4.")
            gate = self.fs.add_gate(v["code"])
            self.app.done(f"Added gate {gate.code}.")

        FormDialog(self.app, "Add gate", [{"label": "Gate code", "key": "code"}], "Add gate", submit)

    def refresh(self):
        rows = []
        for code in sorted(self.fs.gates):
            gate = self.fs.gates[code]
            if gate.flight:
                flight = self.fs.get_flight(gate.flight)
                rows.append((code, (code, "●  In use", flight.number, f"{flight.origin}  →  {flight.destination}"),
                             "In use"))
            else:
                rows.append((code, (code, "●  Free", "–", "–"), None))
        self.fill(rows)


class PassengersPage(Page):
    title = "Passengers"
    subtitle = "Everyone registered with the airport."

    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.toolbar([("Add passenger", self.add_passenger, "primary")])
        self.table([("id", "ID", 90, "w"), ("name", "Name", 220, "w"), ("email", "Email", 260, "w"),
                    ("bookings", "Bookings", 100, "center")])

    def add_passenger(self):
        def submit(v):
            p = self.bs.add_passenger(v["name"], v["email"])
            self.app.done(f"Added {p.name} as {p.id}.")

        FormDialog(self.app, "Add passenger", [
            {"label": "Full name", "key": "name"},
            {"label": "Email (optional)", "key": "email"},
        ], "Add passenger", submit)

    def refresh(self):
        rows = []
        for p in self.bs.passengers.values():
            count = sum(b.passenger is p for b in self.bs.bookings.values())
            rows.append((p.id, (p.id, p.name, p.email or "–", count), None))
        self.fill(rows)


class BookingsPage(Page):
    title = "Bookings"
    subtitle = "Book seats, check passengers in and board them."

    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.toolbar([("New booking", self.new_booking, "primary"),
                      ("Check in", self.check_in, "secondary"),
                      ("Board", self.board, "secondary")])
        self.table([("ref", "Reference", 100, "w"), ("name", "Passenger", 200, "w"),
                    ("flight", "Flight", 90, "w"), ("route", "Route", 130, "w"),
                    ("seat", "Seat", 70, "center"), ("state", "Status", 130, "w")])

    def new_booking(self):
        if not self.bs.passengers:
            self.app.toast("Add a passenger first.", error=True)
            return
        if not self.fs.flights:
            self.app.toast("Add a flight first.", error=True)
            return
        people = [f"{p.id}  {p.name}" for p in self.bs.passengers.values()]
        flights = [f"{f.number}  {f.origin} → {f.destination}  ({self.bs.seats_left(f)} seats left)"
                   for f in self.fs.list_flights()]

        def submit(v):
            booking = self.bs.book(v["passenger"].split()[0], v["flight"].split()[0])
            self.app.done(f"Booked {booking.passenger.name} on {booking.flight.number}, "
                          f"reference {booking.reference}.")

        FormDialog(self.app, "New booking", [
            {"label": "Passenger", "key": "passenger", "choices": people},
            {"label": "Flight", "key": "flight", "choices": flights},
        ], "Book seat", submit)

    def check_in(self):
        ref = self.selected("booking")
        if ref and self.app.attempt(lambda: self.bs.check_in(ref)):
            booking = self.bs.get_booking(ref)
            self.app.done(f"{booking.passenger.name} checked in, seat {booking.seat}.")

    def board(self):
        ref = self.selected("booking")
        if ref and self.app.attempt(lambda: self.bs.board(ref)):
            booking = self.bs.get_booking(ref)
            self.app.done(f"{booking.passenger.name} boarded {booking.flight.number}.")

    def refresh(self):
        rows = []
        for b in self.bs.bookings.values():
            f = b.flight
            state = b.state()
            rows.append((b.reference,
                         (b.reference, b.passenger.name, f.number, f"{f.origin}  →  {f.destination}",
                          b.seat or "–", f"●  {state}"),
                         state if state != "Booked" else None))
        self.fill(rows)


class PassengerPortalPage(Page):
    title = "Passenger Portal"
    subtitle = "Find a flight, register your details and manage your own booking."

    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.current_passenger = None
        self.flight_lookup = {}

        top = tk.Frame(self, bg=PAPER)
        top.pack(fill="both", expand=True, pady=(0, 12))

        # Passenger details and booking actions
        profile = tk.Frame(top, bg=CARD, highlightbackground=LINE, highlightthickness=1, width=310)
        profile.pack(side="left", fill="y", padx=(0, 12))
        profile.pack_propagate(False)
        tk.Label(profile, text="Passenger details", bg=CARD, fg=INK,
                 font=app.fonts["h2"]).pack(anchor="w", padx=18, pady=(16, 3))
        tk.Label(profile, text="New passengers register with their name, email and password. Returning passengers sign in with email and password.",
                 bg=CARD, fg=MUTED, font=app.fonts["small"], wraplength=260,
                 justify="left").pack(anchor="w", padx=18, pady=(0, 10))

        tk.Label(profile, text="Full name", bg=CARD, fg=MUTED,
                 font=app.fonts["small"]).pack(anchor="w", padx=18, pady=(8, 3))
        self.name_entry = ttk.Entry(profile)
        self.name_entry.pack(fill="x", padx=18, ipady=3)

        tk.Label(profile, text="Email address", bg=CARD, fg=MUTED,
                 font=app.fonts["small"]).pack(anchor="w", padx=18, pady=(10, 3))
        self.email_entry = ttk.Entry(profile)
        self.email_entry.pack(fill="x", padx=18, ipady=3)

        tk.Label(profile, text="Password (minimum 8 characters)", bg=CARD, fg=MUTED,
                 font=app.fonts["small"]).pack(anchor="w", padx=18, pady=(10, 3))
        self.password_entry = ttk.Entry(profile, show="*")
        self.password_entry.pack(fill="x", padx=18, ipady=3)

        FlatButton(profile, "Register / Sign in", self.register_passenger,
                   "primary", app.fonts["bold"]).pack(fill="x", padx=18, pady=(14, 8))
        self.profile_status = tk.Label(profile, text="No passenger selected yet.",
                                        bg=CARD, fg=MUTED, font=app.fonts["small"],
                                        wraplength=260, justify="left")
        self.profile_status.pack(anchor="w", padx=18, pady=(2, 8))

        tk.Label(profile, text="Select a flight", bg=CARD, fg=MUTED,
                 font=app.fonts["small"]).pack(anchor="w", padx=18, pady=(8, 3))
        self.flight_choice = ttk.Combobox(profile, state="readonly")
        self.flight_choice.pack(fill="x", padx=18, ipady=3)
        FlatButton(profile, "Book selected flight", self.book_flight,
                   "primary", app.fonts["bold"]).pack(fill="x", padx=18, pady=(12, 8))
        tk.Label(profile, text="Prototype note: passenger profiles and bookings are kept in memory and reset when the app closes.",
                 bg=CARD, fg=MUTED, font=app.fonts["small"], wraplength=260,
                 justify="left").pack(anchor="w", padx=18, pady=(8, 16))

        # Public list of flights that still have seats available
        flights_card = tk.Frame(top, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        flights_card.pack(side="left", fill="both", expand=True)
        tk.Label(flights_card, text="Available flights", bg=CARD, fg=INK,
                 font=app.fonts["h2"]).pack(anchor="w", padx=16, pady=(14, 8))
        self.tree = ttk.Treeview(flights_card,
                                 columns=("number", "route", "departure", "seats", "status"),
                                 show="headings", selectmode="browse", height=7)
        for key, heading, width, anchor in [
            ("number", "Flight", 76, "w"), ("route", "Route", 125, "w"),
            ("departure", "Departure", 145, "w"), ("seats", "Seats left", 78, "center"),
            ("status", "Status", 90, "w"),
        ]:
            self.tree.heading(key, text=heading, anchor=anchor)
            self.tree.column(key, width=width, anchor=anchor, stretch=True)
        scroll = ttk.Scrollbar(flights_card, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True, padx=(12, 0), pady=(0, 12))
        scroll.pack(side="right", fill="y", padx=(0, 10), pady=(0, 12))
        self.tree.bind("<<TreeviewSelect>>", self.choose_flight)

        # Bookings belonging to the passenger selected above
        bookings_card = tk.Frame(self, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        bookings_card.pack(fill="both", expand=True)
        booking_heading = tk.Frame(bookings_card, bg=CARD)
        booking_heading.pack(fill="x", padx=16, pady=(10, 6))
        tk.Label(booking_heading, text="My bookings", bg=CARD, fg=INK,
                 font=app.fonts["h2"]).pack(side="left")
        FlatButton(booking_heading, "Check in", self.check_in,
                   "secondary", app.fonts["bold"]).pack(side="right")
        self.booking_tree = ttk.Treeview(
            bookings_card, columns=("ref", "flight", "route", "departure", "seat", "status"),
            show="headings", selectmode="browse", height=4)
        for key, heading, width, anchor in [
            ("ref", "Reference", 100, "w"), ("flight", "Flight", 75, "w"),
            ("route", "Route", 125, "w"), ("departure", "Departure", 145, "w"),
            ("seat", "Seat", 65, "center"), ("status", "Status", 110, "w"),
        ]:
            self.booking_tree.heading(key, text=heading, anchor=anchor)
            self.booking_tree.column(key, width=width, anchor=anchor, stretch=True)
        booking_scroll = ttk.Scrollbar(bookings_card, orient="vertical",
                                       command=self.booking_tree.yview)
        self.booking_tree.configure(yscrollcommand=booking_scroll.set)
        self.booking_tree.pack(side="left", fill="both", expand=True, padx=(12, 0), pady=(0, 10))
        booking_scroll.pack(side="right", fill="y", padx=(0, 10), pady=(0, 10))

    def register_passenger(self):
        name = self.name_entry.get().strip()
        email = self.email_entry.get().strip().casefold()
        password = self.password_entry.get()

        try:
            existing = self.bs.find_passenger_by_email(email)
            if existing:
                passenger = self.bs.authenticate_passenger(email, password)
                message = f"Signed in as {passenger.name}."
            else:
                passenger = self.bs.register_passenger(name, email, password)
                message = f"Passenger account created for {passenger.name}."
        except AirportError as error:
            self.app.toast(str(error), error=True)
            return

        self.current_passenger = passenger
        self.name_entry.delete(0, "end")
        self.name_entry.insert(0, passenger.name)
        self.password_entry.delete(0, "end")
        self.profile_status.config(text=f"Signed in: {passenger.name} ({passenger.id})",
                                   fg=OK)
        self.app.done(message)

    def choose_flight(self, _event=None):
        selected = self.tree.selection()
        if not selected:
            return
        number = selected[0]
        for display, flight_number in self.flight_lookup.items():
            if flight_number == number:
                self.flight_choice.set(display)
                break

    def book_flight(self):
        if self.current_passenger is None:
            self.app.toast("Register or continue with your email first.", error=True)
            return
        number = self.flight_lookup.get(self.flight_choice.get())
        if not number:
            self.app.toast("Select an available flight first.", error=True)
            return
        try:
            booking = self.bs.book(self.current_passenger.id, number)
        except AirportError as error:
            self.app.toast(str(error), error=True)
            return
        self.app.done(f"Booking confirmed: {booking.reference} on {booking.flight.number}.")

    def check_in(self):
        selected = self.booking_tree.selection()
        if not selected:
            self.app.toast("Select one of your bookings first.", error=True)
            return
        reference = selected[0]
        try:
            booking = self.bs.check_in(reference)
        except AirportError as error:
            self.app.toast(str(error), error=True)
            return
        self.app.done(f"Checked in for {booking.flight.number}. Your seat is {booking.seat}.")

    def refresh(self):
        if not hasattr(self, "tree"):
            return

        previous = self.flight_choice.get()
        self.flight_lookup = {}
        flight_rows = []
        for flight in self.fs.list_flights():
            seats_left = self.bs.seats_left(flight)
            if not flight.is_open() or seats_left < 1:
                continue
            display = (f"{flight.number}  |  {flight.origin} → {flight.destination}  "
                       f"|  {seats_left} seats left")
            self.flight_lookup[display] = flight.number
            flight_rows.append((
                flight.number,
                (flight.number, f"{flight.origin} → {flight.destination}",
                 f"{flight.departure:%d %b, %H:%M}", seats_left, flight.status),
                flight.status
            ))
        self.fill(flight_rows)
        choices = list(self.flight_lookup)
        self.flight_choice.configure(values=choices)
        if previous in choices:
            self.flight_choice.set(previous)
        elif choices:
            self.flight_choice.set(choices[0])
        else:
            self.flight_choice.set("")

        self.booking_tree.delete(*self.booking_tree.get_children())
        if self.current_passenger is not None:
            for booking in self.bs.bookings.values():
                if booking.passenger is not self.current_passenger:
                    continue
                flight = booking.flight
                state = booking.state()
                self.booking_tree.insert(
                    "", "end", iid=booking.reference,
                    values=(booking.reference, flight.number,
                            f"{flight.origin} → {flight.destination}",
                            f"{flight.departure:%d %b, %H:%M}",
                            booking.seat or "–", state),
                    tags=(state,) if state in ROW_TAGS else ()
                )


class AdministrationPage(Page):
    title = "Administration"
    subtitle = "Airport-wide operating settings and a quick system overview."

    def __init__(self, parent, app):
        super().__init__(parent, app)

        settings_card = tk.Frame(self, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        settings_card.pack(fill="x", pady=(0, 14))
        tk.Label(settings_card, text="Operating settings", bg=CARD, fg=INK,
                 font=app.fonts["h2"]).pack(anchor="w", padx=20, pady=(16, 4))
        tk.Label(settings_card,
                 text="Set how long before departure passenger check-in closes. The same setting is used by both staff and the Passenger Portal.",
                 bg=CARD, fg=MUTED, font=app.fonts["small"], wraplength=720,
                 justify="left").pack(anchor="w", padx=20, pady=(0, 14))

        setting_row = tk.Frame(settings_card, bg=CARD)
        setting_row.pack(fill="x", padx=20, pady=(0, 18))
        tk.Label(setting_row, text="Check-in closes (minutes before departure)",
                 bg=CARD, fg=TEXT, font=app.fonts["body"]).pack(side="left")
        self.cutoff_entry = ttk.Entry(setting_row, width=8)
        self.cutoff_entry.pack(side="left", padx=(12, 8), ipady=3)
        FlatButton(setting_row, "Save setting", self.save_settings,
                   "primary", app.fonts["bold"]).pack(side="left")

        tk.Label(self, text="System overview", bg=PAPER, fg=INK,
                 font=app.fonts["h2"]).pack(anchor="w", pady=(2, 10))
        cards = tk.Frame(self, bg=PAPER)
        cards.pack(fill="x")
        self.stats = {}
        for i, (key, label) in enumerate([
            ("flights", "Flights"), ("passengers", "Registered passengers"),
            ("bookings", "Bookings"),
        ]):
            card = StatCard(cards, label, app.fonts)
            card.grid(row=0, column=i, sticky="ew", padx=(0 if i == 0 else 12, 0))
            cards.columnconfigure(i, weight=1, uniform="admin_stat")
            self.stats[key] = card

        tk.Label(self,
                 text="Administrator workspace: changes here apply to the shared airport services.",
                 bg=PAPER, fg=MUTED, font=app.fonts["small"]).pack(anchor="w", pady=(14, 0))

    def save_settings(self):
        try:
            minutes = int(self.cutoff_entry.get().strip())
            AirportSettings().set_checkin_closes_minutes(minutes)
        except (ValueError, AirportError) as error:
            self.app.toast(str(error) if isinstance(error, AirportError)
                           else "Enter a whole number of minutes.", error=True)
            return
        self.app.done(f"Check-in now closes {minutes} minutes before departure.")

    def refresh(self):
        if not hasattr(self, "cutoff_entry"):
            return
        settings = AirportSettings()
        self.cutoff_entry.delete(0, "end")
        self.cutoff_entry.insert(0, str(settings.checkin_closes_minutes))
        self.stats["flights"].set(len(self.fs.flights))
        self.stats["passengers"].set(len(self.bs.passengers))
        self.stats["bookings"].set(len(self.bs.bookings))


class ActivityPage(Page):
    title = "Activity"
    subtitle = "A running log of everything that has happened, including departure board updates."

    def __init__(self, parent, app):
        super().__init__(parent, app)
        card = tk.Frame(self, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        card.pack(fill="both", expand=True)
        self.text = tk.Text(card, bg=CARD, fg=TEXT, font=app.fonts["body"], relief="flat", wrap="word",
                            padx=18, pady=14, spacing3=8, state="disabled", cursor="arrow")
        scroll = ttk.Scrollbar(card, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=scroll.set)
        self.text.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.text.tag_configure("time", foreground=MUTED)
        self.text.tag_configure("board", foreground=INK, font=app.fonts["bold"])

    def add(self, message, board=False):
        self.text.config(state="normal")
        self.text.insert("end", f"{datetime.now():%H:%M:%S}   ", "time")
        self.text.insert("end", message + "\n", "board" if board else "")
        self.text.see("end")
        self.text.config(state="disabled")


# ---------- the application window ----------

class App(tk.Tk):
    def __init__(self, with_sample_data=True):
        super().__init__()
        self.title("Airport Management System")
        self.geometry("1180x740")
        self.minsize(1020, 640)
        self.configure(bg=PAPER)

        family = pick_font()
        self.fonts = {
            "body": (family, 10), "small": (family, 9), "bold": (family, 10, "bold"),
            "h1": (family, 20, "bold"), "h2": (family, 14, "bold"), "big": (family, 24, "bold"),
            "nav": (family, 11), "nav_on": (family, 11, "bold"), "brand": (family, 15, "bold"),
        }

        self.flight_service = FlightService()
        self.booking_service = BookingService(self.flight_service)
        self.toast_job = None

        self.style_widgets(family)
        self.build_layout()
        if with_sample_data:
            self.load_sample_data()
        # the departure board is an Observer: the service tells us whenever a status changes
        self.flight_service.add_listener(self.departure_board)
        self.refresh_all()
        self.show("Flights")
        self.tick()

    # ----- styling -----

    def style_widgets(self, family):
        s = ttk.Style(self)
        s.theme_use("clam")
        s.configure("Treeview", background=CARD, fieldbackground=CARD, foreground=TEXT,
                    rowheight=40, borderwidth=0, font=(family, 10))
        s.configure("Treeview.Heading", background="#F7F9FB", foreground=MUTED, relief="flat",
                    font=(family, 9, "bold"), padding=(10, 10))
        s.map("Treeview.Heading", background=[("active", "#F7F9FB")])
        s.map("Treeview", background=[("selected", "#FFE9A6")], foreground=[("selected", INK)])
        s.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
        s.configure("TCombobox", padding=6, fieldbackground=CARD, background=CARD)
        s.configure("TEntry", padding=6)
        s.configure("Vertical.TScrollbar", background="#E3E8EE", troughcolor=CARD, bordercolor=CARD,
                    arrowcolor=MUTED, relief="flat")
        self.option_add("*TCombobox*Listbox.font", (family, 10))

    # ----- layout -----

    def build_layout(self):
        sidebar = tk.Frame(self, bg=INK, width=230)
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)

        brand = tk.Frame(sidebar, bg=INK)
        brand.pack(fill="x", padx=22, pady=(28, 30))
        tk.Label(brand, text="✈", bg=INK, fg=SIGN, font=(self.fonts["brand"][0], 20)).pack(side="left")
        names = tk.Frame(brand, bg=INK)
        names.pack(side="left", padx=(10, 0))
        tk.Label(names, text="Airport Control", bg=INK, fg="white", font=self.fonts["brand"]).pack(anchor="w")
        tk.Label(names, text="Management System", bg=INK, fg="#8EA2BF", font=self.fonts["small"]).pack(anchor="w")

        self.nav = {}
        for name in ("Flights", "Gates", "Passengers", "Bookings", "Passenger Portal", "Administration", "Activity"):
            row = tk.Frame(sidebar, bg=INK, cursor="hand2")
            row.pack(fill="x", pady=1)
            bar = tk.Frame(row, bg=INK, width=4)
            bar.pack(side="left", fill="y")
            label = tk.Label(row, text=name, bg=INK, fg="#C5D0E0", font=self.fonts["nav"],
                             anchor="w", padx=22, pady=11, cursor="hand2")
            label.pack(side="left", fill="x", expand=True)
            for widget in (row, label, bar):
                widget.bind("<Button-1>", lambda e, n=name: self.show(n))
            self.nav[name] = (row, bar, label)

        self.clock = tk.Label(sidebar, bg=INK, fg="#8EA2BF", font=self.fonts["small"], justify="left")
        self.clock.pack(side="bottom", anchor="w", padx=24, pady=22)

        main = tk.Frame(self, bg=PAPER)
        main.pack(side="left", fill="both", expand=True)

        self.heading = tk.Label(main, bg=PAPER, fg=INK, font=self.fonts["h1"], anchor="w")
        self.heading.pack(fill="x", padx=34, pady=(28, 0))
        self.sub = tk.Label(main, bg=PAPER, fg=MUTED, font=self.fonts["body"], anchor="w")
        self.sub.pack(fill="x", padx=34, pady=(2, 18))

        # message bar at the bottom: green for success, red for a rule being broken
        self.message = tk.Label(main, text="", bg=PAPER, fg=OK, font=self.fonts["bold"], anchor="w",
                                padx=34, pady=12)
        self.message.pack(side="bottom", fill="x")

        holder = tk.Frame(main, bg=PAPER)
        holder.pack(fill="both", expand=True, padx=34)

        self.pages = {}
        for page_class in (FlightsPage, GatesPage, PassengersPage, BookingsPage, PassengerPortalPage, AdministrationPage, ActivityPage):
            page = page_class(holder, self)
            self.pages[page_class.title] = page

    # ----- behaviour -----

    def show(self, name):
        for key, page in self.pages.items():
            page.pack_forget()
            row, bar, label = self.nav[key]
            on = key == name
            colour = INK_SOFT if on else INK
            for widget in (row, label):
                widget.config(bg=colour)
            bar.config(bg=SIGN if on else colour)
            label.config(fg="white" if on else "#C5D0E0",
                         font=self.fonts["nav_on"] if on else self.fonts["nav"])
        page = self.pages[name]
        self.heading.config(text=page.title)
        self.sub.config(text=page.subtitle)
        page.pack(fill="both", expand=True)

    def refresh_all(self):
        for page in self.pages.values():
            page.refresh()

    def toast(self, message, error=False):
        self.message.config(text=("✕  " if error else "✓  ") + message, fg=BAD if error else OK)
        if self.toast_job:
            self.after_cancel(self.toast_job)
        self.toast_job = self.after(6000, lambda: self.message.config(text=""))

    def log(self, message, board=False):
        self.pages["Activity"].add(message, board)

    def done(self, message, log=True):
        """Called after something worked: refresh the tables and tell the person."""
        self.refresh_all()
        self.toast(message)
        if log:
            self.log(message)

    def attempt(self, action):
        """Runs an action and shows the airport's own error message if a rule says no."""
        try:
            action()
            return True
        except AirportError as error:
            self.toast(str(error), error=True)
            return False

    def departure_board(self, flight, old_status):
        self.log(f"Departure board: {flight.number} to {flight.destination} went "
                 f"{old_status} → {flight.status}", board=True)

    def tick(self):
        now = datetime.now()
        self.clock.config(text=f"{now:%A}\n{now:%d %B %Y}\n{now:%H:%M:%S}")
        self.after(1000, self.tick)

    def load_sample_data(self):
        fs, bs = self.flight_service, self.booking_service
        start = datetime.now().replace(minute=0, second=0, microsecond=0)
        for code in ("A1", "A2", "B1", "B2"):
            fs.add_gate(code)
        fs.add_flight("EK201", "DXB", "LHR", start + timedelta(hours=5), 4)
        fs.add_flight("EK202", "DXB", "JFK", start + timedelta(hours=7), 300)
        fs.add_flight("EK203", "DXB", "LHR", start + timedelta(hours=9), 300)
        fs.add_flight("EK415", "DXB", "SYD", start + timedelta(hours=6), 350)
        fs.add_flight("EK507", "DXB", "SIN", start + timedelta(hours=11), 280)
        # These are staff-created sample passenger records, not portal accounts.
        people = [bs.add_passenger(n)
                  for n in ("Amina Khan", "Omar Saeed", "Layla Hassan", "Yusuf Ali", "Sara Noor")]
        for person in people[:3]:
            bs.book(person.id, "EK201")
        for person in people[3:]:
            bs.book(person.id, "EK202")
        bs.check_in("BK001")
        fs.assign_gate("EK201", "A1")
        fs.assign_gate("EK202", "B1")
        fs.change_status("EK415", "Delayed")
        self.log("Sample data loaded.")


if __name__ == "__main__":
    App(with_sample_data="--empty" not in sys.argv).mainloop()
