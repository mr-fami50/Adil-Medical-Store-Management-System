import os
import sys
import sqlite3
import subprocess
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime, date, timedelta

import customtkinter as ctk

try:
    from PIL import Image, ImageDraw, ImageFilter
    PIL_AVAILABLE = True
    _RESAMPLING = getattr(Image, "Resampling", Image)
    LANCZOS = _RESAMPLING.LANCZOS
    BICUBIC = _RESAMPLING.BICUBIC
except ImportError:
    PIL_AVAILABLE = False

ctk.set_appearance_mode("light")
ctk.set_default_color_theme("blue")

APP_NAME = "Adil Medical Store Management System"
STORE_NAME = "ADIL MEDICAL STORE"

LOW_STOCK_LIMIT = 10       
EXPIRY_WARNING_DAYS = 15    

if getattr(sys, "frozen", False):
    APP_DIR = os.path.dirname(sys.executable)
else:
    APP_DIR = os.path.dirname(os.path.abspath(__file__))

DB_NAME = os.path.join(APP_DIR, "pharmacy.db")
BILLS_FOLDER = os.path.join(APP_DIR, "bills")

CUSTOM_BG_FILES = ("dashboard_bg.jpg", "dashboard_bg.jpeg", "dashboard_bg.png")

RECEIPT_WIDTH = 44


def today_str():
    return date.today().strftime("%Y-%m-%d")


def _gradient(w, h, c1, c2):
    small = Image.new("RGB", (64, 64))
    px = small.load()
    for y in range(64):
        for x in range(64):
            t = (x / 63) * 0.45 + (y / 63) * 0.55
            px[x, y] = tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3))
    return small.resize((w, h), BICUBIC)


def _paste_center(base, layer, cx, cy):
    base.paste(layer, (int(cx - layer.width / 2), int(cy - layer.height / 2)), layer)


def _shadow_of(layer, blur, opacity=0.35):
    pad = int(blur * 3)
    alpha = Image.new("L", (layer.width + 2 * pad, layer.height + 2 * pad), 0)
    alpha.paste(layer.split()[3], (pad, pad))
    alpha = alpha.point(lambda a: int(a * opacity)).filter(ImageFilter.GaussianBlur(blur))
    shadow = Image.new("RGBA", alpha.size, (15, 60, 80, 0))
    shadow.putalpha(alpha)
    return shadow


def _place_with_shadow(base, layer, cx, cy, u):
    shadow = _shadow_of(layer, blur=max(2.0, 7 * u))
    _paste_center(base, shadow, cx + 9 * u, cy + 13 * u)
    _paste_center(base, layer, cx, cy)


def _capsule_image(length, thick, col_a, col_b, angle):
    ss = 3
    length_px, thick_px = max(4, int(length * ss)), max(4, int(thick * ss))
    mask = Image.new("L", (length_px, thick_px), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, length_px - 1, thick_px - 1), radius=thick_px // 2, fill=255
    )
    body = Image.new("RGBA", (length_px, thick_px), col_b + (255,))
    ImageDraw.Draw(body).rectangle((0, 0, length_px // 2, thick_px), fill=col_a + (255,))
    shade = ImageDraw.Draw(body, "RGBA")
    shade.rectangle((0, int(thick_px * 0.70), length_px, thick_px), fill=(0, 0, 0, 36))
    shade.rectangle((length_px // 2 - ss, 0, length_px // 2 + ss, thick_px), fill=(0, 0, 0, 28))
    shade.rounded_rectangle(
        (thick_px // 3, int(thick_px * 0.14), length_px - thick_px // 3, int(thick_px * 0.30)),
        radius=int(thick_px * 0.08), fill=(255, 255, 255, 115)
    )
    capsule = Image.new("RGBA", (length_px, thick_px), (0, 0, 0, 0))
    capsule.paste(body, (0, 0), mask)
    rotated = capsule.rotate(angle, expand=True, resample=BICUBIC)
    return rotated.resize((max(1, rotated.width // ss), max(1, rotated.height // ss)), LANCZOS)


def _pill_image(radius, color):
    ss = 3
    size = max(6, int(radius * 2 * ss))
    layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer, "RGBA")
    d.ellipse((0, 0, size - 1, size - 1), fill=color + (255,))
    d.ellipse((size * 0.14, size * 0.10, size * 0.62, size * 0.46), fill=(255, 255, 255, 90))
    d.line((size * 0.16, size / 2, size * 0.84, size / 2),
           fill=(0, 0, 0, 50), width=max(2, int(size * 0.04)))
    return layer.resize((size // ss, size // ss), LANCZOS)


def _cross_image(size, color):
    ss = 2
    s = max(6, int(size * ss))
    t = int(s * 0.34)
    r = int(t * 0.30)
    layer = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle(((s - t) // 2, 0, (s + t) // 2, s - 1), radius=r, fill=color)
    d.rounded_rectangle((0, (s - t) // 2, s - 1, (s + t) // 2), radius=r, fill=color)
    return layer.resize((s // ss, s // ss), LANCZOS)


def _ecg_layer(w, band_h, u):
    ss = 2
    layer = Image.new("RGBA", (w * ss, band_h * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    period = 380 * u * ss
    amp = 70 * u * ss
    mid = band_h * ss / 2
    pattern = [(0, 0), (0.28, 0), (0.33, -0.18), (0.39, 0), (0.47, 0), (0.50, 0.22),
               (0.54, -1.0), (0.59, 0.5), (0.63, 0), (0.72, 0), (0.79, -0.32),
               (0.87, 0), (1.0, 0)]
    points = []
    x0 = -0.2 * period
    while x0 < w * ss:
        for fx, fy in pattern:
            points.append((x0 + fx * period, mid + fy * amp))
        x0 += period
    d.line(points, fill=(255, 255, 255, 70), width=max(2, int(16 * u * ss)), joint="curve")
    d.line(points, fill=(255, 255, 255, 215), width=max(2, int(5 * u * ss)), joint="curve")
    return layer.resize((w, band_h), LANCZOS)


def _bokeh_layer(w, h):
    sw, sh = max(1, w // 4), max(1, h // 4)
    layer = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer, "RGBA")
    m = min(sw, sh)
    circles = [(0.15, 0.25, 0.10, 60), (0.55, 0.10, 0.07, 50), (0.80, 0.30, 0.12, 55),
               (0.35, 0.70, 0.09, 50), (0.92, 0.85, 0.10, 60), (0.05, 0.90, 0.08, 50)]
    for fx, fy, fr, alpha in circles:
        cx, cy, r = fx * sw, fy * sh, fr * m
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(255, 255, 255, alpha))
    layer = layer.filter(ImageFilter.GaussianBlur(2))
    return layer.resize((w, h), BICUBIC)


def render_medical_background(w, h):
    """Draws a soft teal background with capsules, tablets, crosses and a heartbeat line."""
    u = min(w, h) / 800.0
    base = _gradient(w, h, (238, 249, 252), (116, 193, 212)).convert("RGBA")

    bokeh = _bokeh_layer(w, h)
    base.paste(bokeh, (0, 0), bokeh)

    crosses = [(0.07, 0.20, 170, 70), (0.93, 0.10, 120, 80),
               (0.60, 0.55, 260, 40), (0.30, 0.04, 90, 60)]
    for fx, fy, size, alpha in crosses:
        _paste_center(base, _cross_image(size * u, (255, 255, 255, alpha)), fx * w, fy * h)

    band = max(20, int(220 * u))
    ecg = _ecg_layer(w, band, u)
    base.paste(ecg, (0, int(0.80 * h - band / 2)), ecg)

    capsules = [
        (0.90, 0.66, 300, 100, 35, (214, 48, 49), (255, 255, 255)),
        (0.10, 0.78, 260, 90, -32, (41, 128, 185), (255, 255, 255)),
        (0.72, 0.90, 220, 78, 12, (22, 160, 133), (241, 196, 15)),
        (0.34, 0.92, 200, 70, 62, (230, 126, 34), (255, 255, 255)),
        (0.97, 0.40, 200, 70, -55, (142, 68, 173), (255, 255, 255)),
        (0.03, 0.40, 190, 66, 50, (231, 76, 60), (250, 219, 216)),
    ]
    for fx, fy, length, thick, angle, col_a, col_b in capsules:
        capsule = _capsule_image(length * u, thick * u, col_a, col_b, angle)
        _place_with_shadow(base, capsule, fx * w, fy * h, u)

    pills = [(0.20, 0.62, 42, (255, 255, 255)), (0.58, 0.82, 34, (255, 214, 102)),
             (0.82, 0.50, 30, (255, 255, 255)), (0.47, 0.94, 38, (255, 150, 150)),
             (0.06, 0.56, 28, (255, 214, 102))]
    for fx, fy, radius, color in pills:
        _place_with_shadow(base, _pill_image(radius * u, color), fx * w, fy * h, u)

    return base.convert("RGB")


def make_logo_image(size=90):
    ss = 4
    s = size * ss
    layer = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.ellipse((0, 0, s - 1, s - 1), fill=(23, 54, 93, 255))
    t, length, c = int(s * 0.20), int(s * 0.58), s // 2
    d.rounded_rectangle((c - t // 2, c - length // 2, c + t // 2, c + length // 2),
                        radius=t // 4, fill=(255, 255, 255, 255))
    d.rounded_rectangle((c - length // 2, c - t // 2, c + length // 2, c + t // 2),
                        radius=t // 4, fill=(255, 255, 255, 255))
    return layer.resize((size, size), LANCZOS)


def _cover(img, w, h):
    """Resize + crop a picture so it fills w x h without stretching."""
    ratio = max(w / img.width, h / img.height)
    new_w, new_h = int(img.width * ratio) + 1, int(img.height * ratio) + 1
    img = img.resize((new_w, new_h), LANCZOS)
    left, top = (new_w - w) // 2, (new_h - h) // 2
    return img.crop((left, top, left + w, top + h))


def load_custom_background():
    if not PIL_AVAILABLE:
        return None
    for filename in CUSTOM_BG_FILES:
        path = os.path.join(APP_DIR, filename)
        if os.path.exists(path):
            try:
                return Image.open(path).convert("RGB")
            except Exception:
                pass
    return None


class BackgroundLabel(ctk.CTkLabel):
    """A label that fills its parent with a medical picture and resizes with the window."""

    MAX_RENDER_WIDTH = 1920

    def __init__(self, master, use_custom=True):
        super().__init__(master, text="", fg_color="transparent")
        self.place(x=0, y=0, relwidth=1, relheight=1)

        self._bg_after_id = None
        self._bg_photo = None
        self._bg_last_size = (0, 0)
        self._bg_custom = load_custom_background() if use_custom else None

        if PIL_AVAILABLE:
            self.bind("<Configure>", self._bg_schedule)

    def _bg_schedule(self, event=None):
        if self._bg_after_id is not None:
            try:
                self.after_cancel(self._bg_after_id)
            except Exception:
                pass
        self._bg_after_id = self.after(200, self._bg_refresh)

    def _bg_refresh(self):
        self._bg_after_id = None

        if not self.winfo_exists():
            return

        width, height = self.winfo_width(), self.winfo_height()

        if width < 50 or height < 50 or (width, height) == self._bg_last_size:
            return

        self._bg_last_size = (width, height)

        # Render at a limited size (fast), the label scales it up if needed
        factor = min(1.0, self.MAX_RENDER_WIDTH / width)
        render_w, render_h = max(1, int(width * factor)), max(1, int(height * factor))

        if self._bg_custom is not None:
            picture = _cover(self._bg_custom, render_w, render_h)
        else:
            picture = render_medical_background(render_w, render_h)

        scaling = 1.0
        try:
            scaling = self._get_widget_scaling()
        except Exception:
            pass

        self._bg_photo = ctk.CTkImage(
            light_image=picture,
            dark_image=picture,
            size=(int(width / scaling), int(height / scaling))
        )
        self.configure(image=self._bg_photo)

    def destroy(self):
        if self._bg_after_id is not None:
            try:
                self.after_cancel(self._bg_after_id)
            except Exception:
                pass
        super().destroy()


def maximize_window(window):
    """Opens the window maximized (works on Windows and most Linux desktops)."""
    def apply():
        try:
            window.state("zoomed")
        except tk.TclError:
            try:
                window.attributes("-zoomed", True)
            except tk.TclError:
                pass

    window.after(50, apply)


def setup_table_style():
    """One clean look for every table (header colour, row height, selection colour)."""
    style = ttk.Style()
    style.theme_use("clam")

    style.configure(
        "Treeview",
        rowheight=32,
        font=("Arial", 11),
        background="white",
        fieldbackground="white",
        foreground="#222222",
        borderwidth=0
    )
    style.configure(
        "Treeview.Heading",
        font=("Arial", 11, "bold"),
        background="#17365d",
        foreground="white",
        relief="flat",
        padding=(6, 8)
    )
    style.map("Treeview.Heading", background=[("active", "#1f4e79")])
    style.map(
        "Treeview",
        background=[("selected", "#2e86c1")],
        foreground=[("selected", "white")]
    )


def create_table(parent, columns, headings, widths, left_columns=(),
                 height=15, padx=15, pady=10):
    """Creates a table whose headings and values share the SAME alignment.

    Columns listed in left_columns (text, like names) are left-aligned;
    all other columns (numbers, dates) are centered under their heading.
    """
    frame = ctk.CTkFrame(parent, fg_color="transparent")
    frame.pack(fill="both", expand=True, padx=padx, pady=pady)

    tree = ttk.Treeview(frame, columns=columns, show="headings", height=height)

    scrollbar = ctk.CTkScrollbar(frame, command=tree.yview)
    tree.configure(yscrollcommand=scrollbar.set)

    scrollbar.pack(side="right", fill="y")
    tree.pack(side="left", fill="both", expand=True)

    for column in columns:
        anchor = "w" if column in left_columns else "center"

        # heading and cell use the same anchor -> values sit under the heading
        tree.heading(column, text=headings[column], anchor=anchor)
        tree.column(column, width=widths[column], minwidth=60,
                    anchor=anchor, stretch=True)

    tree.tag_configure("even", background="white")
    tree.tag_configure("odd", background="#eef4fa")

    return tree



def build_receipt_text(sale, items):
    """Builds the plain-text receipt for one sale."""
    width = RECEIPT_WIDTH
    double_line = "=" * width
    thin_line = "-" * width

    lines = [
        double_line,
        STORE_NAME.center(width),
        "Medicine Sale Receipt".center(width),
        double_line,
        f"Bill No  : {sale['id']}",
        f"Date     : {sale['sale_date']}",
        f"Customer : {sale['customer_name']}",
        thin_line,
        f"{'Item':<20}{'Qty':>5}{'Price':>9}{'Amount':>10}",
        thin_line,
    ]

    total_quantity = 0

    for item in items:
        name = item["medicine_name"]
        if len(name) > 20:
            name = name[:19] + "."

        total_quantity += item["quantity"]

        lines.append(
            f"{name:<20}{item['quantity']:>5}"
            f"{item['price']:>9.2f}{item['subtotal']:>10.2f}"
        )

    lines += [
        thin_line,
        f"{'Total Quantity':<24}{total_quantity:>20}",
        f"{'TOTAL (Rs.)':<24}{sale['total']:>20.2f}",
        double_line,
        "Thank you for your purchase!".center(width),
        "Get well soon.".center(width),
        double_line,
    ]

    return "\n".join(lines)


def save_bill_file(sale_id, text):
    os.makedirs(BILLS_FOLDER, exist_ok=True)
    path = os.path.join(BILLS_FOLDER, f"bill_{sale_id}.txt")

    with open(path, "w", encoding="utf-8") as file:
        file.write(text)

    return path


def send_to_printer(path):
    """Sends the bill file to the default printer."""
    if sys.platform.startswith("win"):
        os.startfile(path, "print")
    else:
        subprocess.run(["lp", path], check=True)


def open_file(path):
    if sys.platform.startswith("win"):
        os.startfile(path)
    elif sys.platform == "darwin":
        subprocess.run(["open", path], check=True)
    else:
        subprocess.run(["xdg-open", path], check=True)


def get_connection():
    connection = sqlite3.connect(DB_NAME)
    connection.row_factory = sqlite3.Row
    return connection


def initialize_database():
    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS medicines (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            price REAL NOT NULL,
            quantity INTEGER NOT NULL,
            expiry_date TEXT NOT NULL
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS sales (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            total REAL NOT NULL,
            sale_date TEXT NOT NULL,
            customer_name TEXT NOT NULL DEFAULT 'Walk-in Customer'
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS sale_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sale_id INTEGER NOT NULL,
            medicine_id INTEGER NOT NULL,
            medicine_name TEXT NOT NULL,
            quantity INTEGER NOT NULL,
            price REAL NOT NULL,
            subtotal REAL NOT NULL,
            FOREIGN KEY (sale_id) REFERENCES sales(id)
        )
    """)

    
    cursor.execute("PRAGMA table_info(sales)")
    sales_columns = [row["name"] for row in cursor.fetchall()]

    if "customer_name" not in sales_columns:
        cursor.execute("""
            ALTER TABLE sales
            ADD COLUMN customer_name TEXT NOT NULL DEFAULT 'Walk-in Customer'
        """)

    cursor.execute("""
        INSERT OR IGNORE INTO users (username, password)
        VALUES (?, ?)
    """, ("admin", "admin123"))

    connection.commit()
    connection.close()


class LoginWindow(ctk.CTk):

    def __init__(self):
        super().__init__()

        self.authenticated = False

        self.title("Adil Medical Store - Login")
        self.geometry("1000x650")
        self.minsize(450, 450)
        self.resizable(True, True)       # window can be resized / maximized
        maximize_window(self)            # and it starts maximized

        self.configure(fg_color="#d9f0f5")

        # Picture fills the whole window (behind the login card)
        BackgroundLabel(self, use_custom=False)

        # Login card stays in the centre at any window size
        card = ctk.CTkFrame(
            self,
            width=430,
            height=520,
            corner_radius=0,
            fg_color="white",
            border_width=1,
            border_color="#cfe3ea"
        )
        card.place(relx=0.5, rely=0.5, anchor="center")
        card.pack_propagate(False)

        if PIL_AVAILABLE:
            logo = make_logo_image(90)
            logo_image = ctk.CTkImage(light_image=logo, dark_image=logo, size=(80, 80))
            ctk.CTkLabel(card, text="", image=logo_image).pack(pady=(30, 5))

        ctk.CTkLabel(
            card,
            text=STORE_NAME,
            font=("Arial", 25, "bold"),
            text_color="#17365d"
        ).pack(pady=(5, 5))

        ctk.CTkLabel(
            card,
            text="Management System Login",
            font=("Arial", 15),
            text_color="#555555"
        ).pack(pady=5)

        self.username_entry = ctk.CTkEntry(
            card,
            placeholder_text="Username",
            width=320,
            height=42
        )
        self.username_entry.pack(pady=(20, 10))

        self.password_entry = ctk.CTkEntry(
            card,
            placeholder_text="Password",
            show="*",
            width=320,
            height=42
        )
        self.password_entry.pack(pady=10)

        ctk.CTkButton(
            card,
            text="LOGIN",
            width=320,
            height=42,
            font=("Arial", 15, "bold"),
            command=self.login
        ).pack(pady=20)

        ctk.CTkLabel(
            card,
            text="Default: admin  |  admin123",
            font=("Arial", 12),
            text_color="gray"
        ).pack(pady=5)

        self.password_entry.bind("<Return>", lambda event: self.login())
        self.username_entry.bind("<Return>", lambda event: self.login())

    def login(self):
        username = self.username_entry.get().strip()
        password = self.password_entry.get().strip()

        if not username or not password:
            messagebox.showwarning(
                "Required",
                "Please enter your username and password."
            )
            return

        connection = get_connection()
        cursor = connection.cursor()

        cursor.execute("""
            SELECT * FROM users
            WHERE username = ? AND password = ?
        """, (username, password))

        user = cursor.fetchone()
        connection.close()

        if user:
            self.authenticated = True
            self.destroy()
        else:
            messagebox.showerror(
                "Login Failed",
                "Invalid username or password."
            )


class MainApplication(ctk.CTk):

    def __init__(self):
        super().__init__()

        self.logged_out = False

        self.title(APP_NAME)
        self.geometry("1200x720")
        self.minsize(1000, 600)

        self.configure(fg_color="#f4f6f9")
        maximize_window(self)

        setup_table_style()

        self.create_header()
        self.create_tabs()

        self.refresh_medicines()
        self.refresh_dashboard()
        self.refresh_sales()
        self.refresh_alerts()
        self.refresh_billing_medicine_list()

        # Show expiry / low stock notification once the window is ready
        self.after(800, self.show_alert_popup)


    def create_header(self):
        header = ctk.CTkFrame(
            self,
            height=75,
            corner_radius=0,
            fg_color="#17365d"
        )
        header.pack(fill="x")
        header.pack_propagate(False)

        ctk.CTkLabel(
            header,
            text=STORE_NAME,
            font=("Arial", 25, "bold"),
            text_color="white"
        ).pack(side="left", padx=25, pady=15)

        ctk.CTkButton(
            header,
            text="Logout",
            width=100,
            fg_color="#c0392b",
            hover_color="#922b21",
            command=self.logout
        ).pack(side="right", padx=25, pady=15)

    def logout(self):
        self.logged_out = True
        self.destroy()

    

    def create_tabs(self):
        names = ["Dashboard", "Medicines", "Billing",
                 "Sales History", "Stock & Expiry Alerts"]

        # Navigation bar
        nav = ctk.CTkFrame(self, height=52, corner_radius=0, fg_color="#dde6ef")
        nav.pack(fill="x")
        nav.pack_propagate(False)

        # Pages fill the whole window under the navigation bar
        container = ctk.CTkFrame(self, corner_radius=0, fg_color="#f4f6f9")
        container.pack(fill="both", expand=True)

        self.pages = {}
        self.nav_buttons = {}

        for name in names:
            self.pages[name] = ctk.CTkFrame(
                container, corner_radius=0, fg_color="#f4f6f9"
            )

            button = ctk.CTkButton(
                nav,
                text=name,
                width=160,
                height=36,
                corner_radius=8,
                font=("Arial", 14, "bold"),
                command=lambda n=name: self.show_page(n)
            )
            button.pack(side="left", padx=(12, 0), pady=8)
            self.nav_buttons[name] = button

        self.dashboard_tab = self.pages["Dashboard"]
        self.medicines_tab = self.pages["Medicines"]
        self.billing_tab = self.pages["Billing"]
        self.sales_tab = self.pages["Sales History"]
        self.alerts_tab = self.pages["Stock & Expiry Alerts"]

        self.create_dashboard()
        self.create_medicines()
        self.create_billing()
        self.create_sales()
        self.create_alerts()

        self.show_page("Dashboard")

    def show_page(self, name):
        for page_name, page in self.pages.items():
            page.pack_forget()

            selected = page_name == name

            self.nav_buttons[page_name].configure(
                fg_color="#17365d" if selected else "transparent",
                text_color="white" if selected else "#17365d",
                hover_color="#1f4e79" if selected else "#c5d3e3"
            )

        self.pages[name].pack(fill="both", expand=True)


    def create_dashboard(self):
        tab = self.dashboard_tab

    
        BackgroundLabel(tab)

        tab.grid_columnconfigure((0, 1, 2), weight=1)

        ctk.CTkLabel(
            tab,
            text="  Dashboard Overview  ",
            font=("Arial", 25, "bold"),
            text_color="#17365d",
            fg_color="white",
            corner_radius=0,
            height=55
        ).grid(row=0, column=0, columnspan=3, pady=20)

        self.total_medicines_label = ctk.CTkLabel(
            tab,
            text="Total Medicines: 0",
            font=("Arial", 20, "bold"),
            fg_color="#d6eaf8",
            corner_radius=0,
            height=100
        )
        self.total_medicines_label.grid(row=1, column=0, sticky="ew", padx=15)

        self.low_stock_label = ctk.CTkLabel(
            tab,
            text="Low Stock: 0",
            font=("Arial", 20, "bold"),
            fg_color="#fcf3cf",
            corner_radius=0,
            height=100
        )
        self.low_stock_label.grid(row=1, column=1, sticky="ew", padx=15)

        self.today_sales_label = ctk.CTkLabel(
            tab,
            text="Today's Sales: Rs. 0",
            font=("Arial", 20, "bold"),
            fg_color="#d5f5e3",
            corner_radius=0,
            height=100
        )
        self.today_sales_label.grid(row=1, column=2, sticky="ew", padx=15)

        self.expired_label = ctk.CTkLabel(
            tab,
            text="Expired Medicines: 0",
            font=("Arial", 18, "bold"),
            text_color="#c0392b",
            fg_color="white",
            corner_radius=0,
            width=320,
            height=48
        )
        self.expired_label.grid(row=2, column=0, columnspan=3, pady=(25, 6))

        self.expiring_soon_label = ctk.CTkLabel(
            tab,
            text=f"Expiring within {EXPIRY_WARNING_DAYS} days: 0",
            font=("Arial", 18, "bold"),
            text_color="#b9770e",
            fg_color="white",
            corner_radius=0,
            width=320,
            height=48
        )
        self.expiring_soon_label.grid(row=3, column=0, columnspan=3, pady=6)

        ctk.CTkButton(
            tab,
            text="Refresh Dashboard",
            corner_radius=0,
            command=self.refresh_dashboard
        ).grid(row=4, column=0, columnspan=3, pady=10)

    def refresh_dashboard(self):
        connection = get_connection()
        cursor = connection.cursor()

        cursor.execute("SELECT COUNT(*) FROM medicines")
        total_medicines = cursor.fetchone()[0]

        cursor.execute(
            "SELECT COUNT(*) FROM medicines WHERE quantity <= ?",
            (LOW_STOCK_LIMIT,)
        )
        low_stock = cursor.fetchone()[0]

        today = today_str()

        cursor.execute("""
            SELECT COALESCE(SUM(total), 0)
            FROM sales
            WHERE sale_date LIKE ?
        """, (today + "%",))
        today_sales = cursor.fetchone()[0]

        cursor.execute(
            "SELECT COUNT(*) FROM medicines WHERE expiry_date < ?",
            (today,)
        )
        expired = cursor.fetchone()[0]

        limit_date = (date.today() + timedelta(days=EXPIRY_WARNING_DAYS)).strftime("%Y-%m-%d")

        cursor.execute("""
            SELECT COUNT(*) FROM medicines
            WHERE expiry_date >= ? AND expiry_date <= ?
        """, (today, limit_date))
        expiring_soon = cursor.fetchone()[0]

        connection.close()

        self.expiring_soon_label.configure(
            text=f"Expiring within {EXPIRY_WARNING_DAYS} days: {expiring_soon}"
        )
        self.total_medicines_label.configure(text=f"Total Medicines: {total_medicines}")
        self.low_stock_label.configure(text=f"Low Stock: {low_stock}")
        self.today_sales_label.configure(text=f"Today's Sales: Rs. {today_sales:.2f}")
        self.expired_label.configure(text=f"Expired Medicines: {expired}")


    def create_medicines(self):
        ctk.CTkLabel(
            self.medicines_tab,
            text="Medicine Inventory",
            font=("Arial", 24, "bold")
        ).pack(pady=10)

        form = ctk.CTkFrame(self.medicines_tab)
        form.pack(fill="x", padx=15, pady=10)

        self.med_name = ctk.CTkEntry(form, placeholder_text="Medicine Name", width=220)
        self.med_name.grid(row=0, column=0, padx=8, pady=10)

        self.med_price = ctk.CTkEntry(form, placeholder_text="Price (Rs.)", width=150)
        self.med_price.grid(row=0, column=1, padx=8, pady=10)

        self.med_quantity = ctk.CTkEntry(form, placeholder_text="Quantity", width=150)
        self.med_quantity.grid(row=0, column=2, padx=8, pady=10)

        self.med_expiry = ctk.CTkEntry(form, placeholder_text="Expiry YYYY-MM-DD", width=180)
        self.med_expiry.grid(row=0, column=3, padx=8, pady=10)

        ctk.CTkButton(
            form, text="Add Medicine", command=self.add_medicine
        ).grid(row=1, column=0, padx=8, pady=10)

        ctk.CTkButton(
            form, text="Update Selected", command=self.update_medicine
        ).grid(row=1, column=1, padx=8, pady=10)

        ctk.CTkButton(
            form,
            text="Delete Selected",
            fg_color="#c0392b",
            hover_color="#922b21",
            command=self.delete_medicine
        ).grid(row=1, column=2, padx=8, pady=10)

        ctk.CTkButton(
            form, text="Clear Form", command=self.clear_medicine_form
        ).grid(row=1, column=3, padx=8, pady=10)

        search_frame = ctk.CTkFrame(self.medicines_tab, fg_color="transparent")
        search_frame.pack(fill="x", padx=15)

        self.medicine_search = ctk.CTkEntry(
            search_frame,
            placeholder_text="Search medicine...",
            width=300
        )
        self.medicine_search.pack(side="left", padx=5, pady=8)
        self.medicine_search.bind("<Return>", lambda event: self.search_medicines())

        ctk.CTkButton(
            search_frame, text="Search", command=self.search_medicines
        ).pack(side="left", padx=5)

        ctk.CTkButton(
            search_frame, text="Show All", command=self.refresh_medicines
        ).pack(side="left", padx=5)

        columns = ("id", "name", "price", "quantity", "expiry")

        headings = {
            "id": "ID",
            "name": "Medicine Name",
            "price": "Price (Rs.)",
            "quantity": "Quantity",
            "expiry": "Expiry Date"
        }

        widths = {"id": 70, "name": 320, "price": 150, "quantity": 130, "expiry": 170}

        self.medicine_tree = create_table(
            self.medicines_tab, columns, headings, widths,
            left_columns=("name",), height=15
        )

        self.medicine_tree.bind("<<TreeviewSelect>>", self.select_medicine)

    def read_medicine_form(self):
        """Validates the form values and returns (name, price, quantity, expiry).
        Raises ValueError with a clear message if any value is invalid."""
        name = self.med_name.get().strip()
        if not name:
            raise ValueError("Medicine name is required.")

        try:
            price = float(self.med_price.get())
        except ValueError:
            raise ValueError("Price must be a number (e.g. 120.50).")

        try:
            quantity = int(self.med_quantity.get())
        except ValueError:
            raise ValueError("Quantity must be a whole number (e.g. 20).")

        if price <= 0:
            raise ValueError("Price must be greater than 0.")

        if quantity < 0:
            raise ValueError("Quantity cannot be negative.")

        expiry = self.med_expiry.get().strip()
        try:
            datetime.strptime(expiry, "%Y-%m-%d")
        except ValueError:
            raise ValueError("Expiry date must be in YYYY-MM-DD format (e.g. 2027-05-30).")

        return name, price, quantity, expiry

    def add_medicine(self):
        try:
            name, price, quantity, expiry = self.read_medicine_form()
        except ValueError as error:
            messagebox.showerror("Invalid Data", str(error))
            return

        connection = get_connection()
        cursor = connection.cursor()

        cursor.execute("""
            INSERT INTO medicines (name, price, quantity, expiry_date)
            VALUES (?, ?, ?, ?)
        """, (name, price, quantity, expiry))

        connection.commit()
        connection.close()

        messagebox.showinfo("Success", "Medicine added successfully.")

        self.clear_medicine_form()
        self.refresh_all()

    def select_medicine(self, event=None):
        selected = self.medicine_tree.selection()

        if not selected:
            return

        values = self.medicine_tree.item(selected[0], "values")

        self.clear_medicine_form()

        self.med_name.insert(0, values[1])
        self.med_price.insert(0, values[2])
        self.med_quantity.insert(0, values[3])
        self.med_expiry.insert(0, values[4])

    def update_medicine(self):
        selected = self.medicine_tree.selection()

        if not selected:
            messagebox.showwarning(
                "Select Medicine",
                "Please select a medicine from the table first."
            )
            return

        medicine_id = self.medicine_tree.item(selected[0], "values")[0]

        try:
            name, price, quantity, expiry = self.read_medicine_form()
        except ValueError as error:
            messagebox.showerror("Invalid Data", str(error))
            return

        connection = get_connection()
        cursor = connection.cursor()

        cursor.execute("""
            UPDATE medicines
            SET name = ?, price = ?, quantity = ?, expiry_date = ?
            WHERE id = ?
        """, (name, price, quantity, expiry, medicine_id))

        connection.commit()
        connection.close()

        messagebox.showinfo("Updated", "Medicine updated successfully.")

        self.clear_medicine_form()
        self.refresh_all()

    def delete_medicine(self):
        selected = self.medicine_tree.selection()

        if not selected:
            messagebox.showwarning(
                "Select Medicine",
                "Please select a medicine to delete."
            )
            return

        medicine_id = self.medicine_tree.item(selected[0], "values")[0]

        confirm = messagebox.askyesno(
            "Confirm Delete",
            "Are you sure you want to delete the selected medicine?"
        )

        if not confirm:
            return

        connection = get_connection()
        cursor = connection.cursor()

        cursor.execute("DELETE FROM medicines WHERE id = ?", (medicine_id,))

        connection.commit()
        connection.close()

        self.clear_medicine_form()
        self.refresh_all()

    def clear_medicine_form(self):
        self.med_name.delete(0, "end")
        self.med_price.delete(0, "end")
        self.med_quantity.delete(0, "end")
        self.med_expiry.delete(0, "end")

    def load_medicines(self, search_text=""):
        """Shows medicines in the table (all of them if search_text is empty)."""
        for item in self.medicine_tree.get_children():
            self.medicine_tree.delete(item)

        connection = get_connection()
        cursor = connection.cursor()

        cursor.execute("""
            SELECT * FROM medicines
            WHERE name LIKE ?
            ORDER BY id
        """, ("%" + search_text + "%",))

        rows = cursor.fetchall()
        connection.close()

        for index, row in enumerate(rows):
            self.medicine_tree.insert(
                "",
                "end",
                tags=("odd" if index % 2 else "even",),
                values=(
                    row["id"],
                    row["name"],
                    f'{row["price"]:.2f}',
                    row["quantity"],
                    row["expiry_date"]
                )
            )

    def refresh_medicines(self):
        self.load_medicines()

    def search_medicines(self):
        self.load_medicines(self.medicine_search.get().strip())


    def create_billing(self):
        self.cart = []   

        ctk.CTkLabel(
            self.billing_tab,
            text="Medicine Billing",
            font=("Arial", 24, "bold")
        ).pack(pady=(10, 5))

        customer_frame = ctk.CTkFrame(self.billing_tab)
        customer_frame.pack(fill="x", padx=20, pady=5)

        ctk.CTkLabel(
            customer_frame,
            text="Customer Name:",
            font=("Arial", 14, "bold")
        ).grid(row=0, column=0, padx=(15, 8), pady=10)

        self.customer_name = ctk.CTkEntry(
            customer_frame,
            placeholder_text="Walk-in Customer",
            width=300
        )
        self.customer_name.grid(row=0, column=1, padx=8, pady=10)

        form = ctk.CTkFrame(self.billing_tab)
        form.pack(fill="x", padx=20, pady=5)

        self.bill_medicine = ctk.CTkComboBox(
            form,
            values=["No medicines"],
            width=350
        )
        self.bill_medicine.grid(row=0, column=0, padx=10, pady=12)

        self.bill_quantity = ctk.CTkEntry(
            form,
            placeholder_text="Quantity",
            width=150
        )
        self.bill_quantity.grid(row=0, column=1, padx=10, pady=12)
        self.bill_quantity.bind("<Return>", lambda event: self.add_to_bill())

        ctk.CTkButton(
            form, text="Add to Bill", command=self.add_to_bill
        ).grid(row=0, column=2, padx=10, pady=12)

        ctk.CTkButton(
            form,
            text="Refresh Medicine List",
            fg_color="gray40",
            hover_color="gray30",
            command=self.refresh_billing_medicine_list
        ).grid(row=0, column=3, padx=10, pady=12)

        columns = ("name", "quantity", "price", "subtotal")

        headings = {
            "name": "Medicine",
            "quantity": "Quantity",
            "price": "Price (Rs.)",
            "subtotal": "Subtotal (Rs.)"
        }

        widths = {"name": 320, "quantity": 120, "price": 150, "subtotal": 170}

        self.cart_tree = create_table(
            self.billing_tab, columns, headings, widths,
            left_columns=("name",), height=8, padx=20, pady=8
        )

        bottom = ctk.CTkFrame(self.billing_tab, fg_color="transparent")
        bottom.pack(fill="x", padx=20, pady=(0, 5))

        self.cart_total_label = ctk.CTkLabel(
            bottom,
            text="Total: Rs. 0.00",
            font=("Arial", 20, "bold"),
            text_color="#17365d"
        )
        self.cart_total_label.pack(side="left", padx=10)

        ctk.CTkButton(
            bottom,
            text="Complete Sale & Show Bill",
            font=("Arial", 14, "bold"),
            fg_color="#1e8449",
            hover_color="#186a3b",
            height=38,
            command=self.complete_sale
        ).pack(side="right", padx=5)

        ctk.CTkButton(
            bottom,
            text="Clear Bill",
            fg_color="gray40",
            hover_color="gray30",
            command=self.clear_cart
        ).pack(side="right", padx=5)

        ctk.CTkButton(
            bottom,
            text="Remove Selected",
            fg_color="#c0392b",
            hover_color="#922b21",
            command=self.remove_from_cart
        ).pack(side="right", padx=5)

        self.billing_info = ctk.CTkLabel(
            self.billing_tab,
            text="Select medicine, enter quantity and click 'Add to Bill'.",
            font=("Arial", 14)
        )
        self.billing_info.pack(pady=(0, 5))

    def refresh_billing_medicine_list(self):
        connection = get_connection()
        cursor = connection.cursor()

        cursor.execute("""
            SELECT DISTINCT name FROM medicines
            WHERE quantity > 0 AND expiry_date >= ?
            ORDER BY name
        """, (today_str(),))

        rows = cursor.fetchall()
        connection.close()

        names = [row["name"] for row in rows]

        if names:
            self.bill_medicine.configure(values=names)
            self.bill_medicine.set(names[0])
        else:
            self.bill_medicine.configure(values=["No medicines available"])
            self.bill_medicine.set("No medicines available")

    def refresh_cart_view(self):
        for item in self.cart_tree.get_children():
            self.cart_tree.delete(item)

        total = 0

        for index, line in enumerate(self.cart):
            total += line["subtotal"]

            self.cart_tree.insert(
                "",
                "end",
                iid=str(index),
                tags=("odd" if index % 2 else "even",),
                values=(
                    line["name"],
                    line["quantity"],
                    f'{line["price"]:.2f}',
                    f'{line["subtotal"]:.2f}'
                )
            )

        self.cart_total_label.configure(text=f"Total: Rs. {total:.2f}")

    def add_to_bill(self):
        medicine_name = self.bill_medicine.get().strip()

        try:
            quantity = int(self.bill_quantity.get())

            if quantity <= 0:
                raise ValueError

        except ValueError:
            messagebox.showerror(
                "Invalid Quantity",
                "Quantity must be a positive whole number."
            )
            return

        connection = get_connection()
        cursor = connection.cursor()

        cursor.execute("""
            SELECT * FROM medicines
            WHERE name = ?
            ORDER BY expiry_date
        """, (medicine_name,))

        batches = cursor.fetchall()
        connection.close()

        if not batches:
            messagebox.showerror(
                "Not Found",
                "Medicine not found in the database."
            )
            return

        today = today_str()
        valid_batches = [b for b in batches if b["expiry_date"] >= today]

        if not valid_batches:
            messagebox.showerror(
                "Expired Medicine",
                "Expired medicine cannot be sold."
            )
            return

        # Stock already added to this bill must not be sold twice
        reserved = {}
        for line in self.cart:
            reserved[line["medicine_id"]] = line["quantity"]

        remaining = quantity
        allocations = []

        # Earliest expiry first; spills into the next batch if needed
        for batch in valid_batches:
            free = batch["quantity"] - reserved.get(batch["id"], 0)

            if free <= 0:
                continue

            take = min(free, remaining)
            allocations.append((batch, take))
            remaining -= take

            if remaining == 0:
                break

        if remaining > 0:
            messagebox.showerror(
                "Insufficient Stock",
                f"Available stock: {quantity - remaining}"
            )
            return

        for batch, take in allocations:
            existing = next(
                (l for l in self.cart if l["medicine_id"] == batch["id"]),
                None
            )

            if existing:
                existing["quantity"] += take
                existing["subtotal"] = existing["quantity"] * existing["price"]
            else:
                self.cart.append({
                    "medicine_id": batch["id"],
                    "name": batch["name"],
                    "price": batch["price"],
                    "quantity": take,
                    "subtotal": batch["price"] * take
                })

        self.bill_quantity.delete(0, "end")
        self.refresh_cart_view()

        self.billing_info.configure(
            text=f"Added {quantity} x {medicine_name} to the bill."
        )

    def remove_from_cart(self):
        selected = self.cart_tree.selection()

        if not selected:
            messagebox.showwarning(
                "Select Item",
                "Please select an item from the bill to remove."
            )
            return

        del self.cart[int(selected[0])]
        self.refresh_cart_view()

    def clear_cart(self):
        self.cart.clear()
        self.refresh_cart_view()
        self.billing_info.configure(
            text="Select medicine, enter quantity and click 'Add to Bill'."
        )

    def complete_sale(self):
        if not self.cart:
            messagebox.showwarning(
                "Empty Bill",
                "Please add at least one medicine to the bill."
            )
            return

        customer = self.customer_name.get().strip() or "Walk-in Customer"
        today = today_str()

        connection = get_connection()
        cursor = connection.cursor()

        try:
            # Check stock again, in case something changed meanwhile
            for line in self.cart:
                cursor.execute("""
                    SELECT quantity, expiry_date FROM medicines
                    WHERE id = ?
                """, (line["medicine_id"],))

                row = cursor.fetchone()

                if (row is None
                        or row["quantity"] < line["quantity"]
                        or row["expiry_date"] < today):
                    raise ValueError(
                        f'"{line["name"]}" is no longer available in the '
                        f'requested quantity. Please clear the bill and try again.'
                    )

            total = sum(line["subtotal"] for line in self.cart)
            sale_date = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            cursor.execute("""
                INSERT INTO sales (total, sale_date, customer_name)
                VALUES (?, ?, ?)
            """, (total, sale_date, customer))

            sale_id = cursor.lastrowid

            for line in self.cart:
                cursor.execute("""
                    INSERT INTO sale_items
                    (sale_id, medicine_id, medicine_name,
                     quantity, price, subtotal)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (
                    sale_id,
                    line["medicine_id"],
                    line["name"],
                    line["quantity"],
                    line["price"],
                    line["subtotal"]
                ))

                cursor.execute("""
                    UPDATE medicines
                    SET quantity = quantity - ?
                    WHERE id = ?
                """, (line["quantity"], line["medicine_id"]))

            connection.commit()

        except ValueError as error:
            connection.rollback()
            connection.close()
            messagebox.showerror("Cannot Complete Sale", str(error))
            return

        except sqlite3.Error as error:
            connection.rollback()
            connection.close()
            messagebox.showerror("Database Error", str(error))
            return

        connection.close()

        sold_ids = [line["medicine_id"] for line in self.cart]

        self.cart.clear()
        self.refresh_cart_view()
        self.customer_name.delete(0, "end")

        self.billing_info.configure(
            text=f"Sale #{sale_id} completed! Total: Rs. {total:.2f}"
        )

        self.refresh_all()
        self.show_bill_window(sale_id)
        self.after(700, lambda: self.notify_low_stock(sold_ids))

    def load_receipt(self, sale_id):
        connection = get_connection()
        cursor = connection.cursor()

        cursor.execute("SELECT * FROM sales WHERE id = ?", (sale_id,))
        sale = cursor.fetchone()

        cursor.execute("""
            SELECT * FROM sale_items
            WHERE sale_id = ?
            ORDER BY id
        """, (sale_id,))
        items = cursor.fetchall()

        connection.close()

        if sale is None:
            return None

        return build_receipt_text(sale, items)

    def show_bill_window(self, sale_id):
        receipt = self.load_receipt(sale_id)

        if receipt is None:
            messagebox.showerror("Not Found", "This bill was not found.")
            return

        window = ctk.CTkToplevel(self)
        window.title(f"Customer Bill - #{sale_id}")
        window.geometry("600x700")
        window.minsize(560, 500)

        textbox = ctk.CTkTextbox(
            window,
            font=("Courier New", 14),
            wrap="none"
        )
        textbox.pack(fill="both", expand=True, padx=15, pady=(15, 8))
        textbox.insert("1.0", receipt)
        textbox.configure(state="disabled")

        buttons = ctk.CTkFrame(window, fg_color="transparent")
        buttons.pack(fill="x", padx=15, pady=(0, 15))

        ctk.CTkButton(
            buttons,
            text="Print Bill",
            font=("Arial", 14, "bold"),
            height=38,
            command=lambda: self.print_bill(sale_id, receipt)
        ).pack(side="left", padx=5)

        ctk.CTkButton(
            buttons,
            text="Open Bill File",
            height=38,
            fg_color="gray40",
            hover_color="gray30",
            command=lambda: self.open_bill_file(sale_id, receipt)
        ).pack(side="left", padx=5)

        ctk.CTkButton(
            buttons,
            text="Close",
            height=38,
            fg_color="#c0392b",
            hover_color="#922b21",
            command=window.destroy
        ).pack(side="right", padx=5)

        # Bring the bill window to the front
        window.lift()
        window.attributes("-topmost", True)

        def release_topmost():
            try:
                window.attributes("-topmost", False)
            except tk.TclError:
                pass

        window.after(400, release_topmost)

    def print_bill(self, sale_id, receipt):
        path = save_bill_file(sale_id, receipt)

        try:
            send_to_printer(path)
            messagebox.showinfo(
                "Print",
                "The bill was sent to your default printer.\n\n"
                f"A copy is saved at:\n{path}"
            )
        except Exception as error:
            messagebox.showerror(
                "Print Error",
                "Could not send the bill to a printer.\n"
                "Check that a default printer is installed.\n\n"
                f"Details: {error}\n\n"
                f"The bill is saved at:\n{path}"
            )

    def open_bill_file(self, sale_id, receipt):
        path = save_bill_file(sale_id, receipt)

        try:
            open_file(path)
        except Exception as error:
            messagebox.showerror(
                "Open Error",
                f"Could not open the file.\n\nIt is saved at:\n{path}\n\n{error}"
            )



    def create_sales(self):
        ctk.CTkLabel(
            self.sales_tab,
            text="Sales History",
            font=("Arial", 24, "bold")
        ).pack(pady=15)

        buttons = ctk.CTkFrame(self.sales_tab, fg_color="transparent")
        buttons.pack(pady=5)

        ctk.CTkButton(
            buttons,
            text="Refresh Sales",
            command=self.refresh_sales
        ).pack(side="left", padx=5)

        ctk.CTkButton(
            buttons,
            text="View / Print Selected Bill",
            command=self.open_selected_bill
        ).pack(side="left", padx=5)

        columns = ("id", "customer", "total", "date")

        headings = {
            "id": "Bill No",
            "customer": "Customer",
            "total": "Total (Rs.)",
            "date": "Date & Time"
        }

        widths = {"id": 100, "customer": 250, "total": 180, "date": 280}

        self.sales_tree = create_table(
            self.sales_tab, columns, headings, widths,
            left_columns=("customer",), height=20, padx=20, pady=15
        )

        self.sales_tree.bind("<Double-1>", lambda event: self.open_selected_bill())

    def open_selected_bill(self):
        selected = self.sales_tree.selection()

        if not selected:
            messagebox.showwarning(
                "Select Sale",
                "Please select a sale from the table first."
            )
            return

        sale_id = self.sales_tree.item(selected[0], "values")[0]
        self.show_bill_window(int(sale_id))

    def refresh_sales(self):
        for item in self.sales_tree.get_children():
            self.sales_tree.delete(item)

        connection = get_connection()
        cursor = connection.cursor()

        cursor.execute("SELECT * FROM sales ORDER BY id DESC")

        rows = cursor.fetchall()
        connection.close()

        for index, row in enumerate(rows):
            self.sales_tree.insert(
                "",
                "end",
                tags=("odd" if index % 2 else "even",),
                values=(
                    row["id"],
                    row["customer_name"],
                    f'{row["total"]:.2f}',
                    row["sale_date"]
                )
            )

  

    def create_alerts(self):
        ctk.CTkLabel(
            self.alerts_tab,
            text="Stock & Expiry Alerts",
            font=("Arial", 24, "bold")
        ).pack(pady=15)

        ctk.CTkButton(
            self.alerts_tab,
            text="Refresh Alerts",
            command=self.refresh_alerts
        ).pack(pady=5)

        ctk.CTkLabel(
            self.alerts_tab,
            text=(f"Shows medicines with {LOW_STOCK_LIMIT} or fewer in stock, "
                  f"and medicines expired or expiring within {EXPIRY_WARNING_DAYS} days."),
            font=("Arial", 13),
            text_color="#555555"
        ).pack()

        columns = ("name", "quantity", "expiry", "status")

        headings = {
            "name": "Medicine",
            "quantity": "Quantity",
            "expiry": "Expiry Date",
            "status": "Alert"
        }

        widths = {"name": 250, "quantity": 120, "expiry": 180, "status": 250}

        self.alerts_tree = create_table(
            self.alerts_tab, columns, headings, widths,
            left_columns=("name",), height=20, padx=20, pady=15
        )

        # Row colours: red = expired, orange = expiring soon, yellow = low stock
        self.alerts_tree.tag_configure("expired", background="#fadbd8")
        self.alerts_tree.tag_configure("soon", background="#fdebd0")
        self.alerts_tree.tag_configure("low", background="#fcf3cf")

    def collect_alerts(self):
        """Returns a list of (row, labels, kind) for every medicine needing attention.
        kind is 'expired', 'soon' or 'low' (the most serious problem of that medicine)."""
        today = date.today()
        limit_date = (today + timedelta(days=EXPIRY_WARNING_DAYS)).strftime("%Y-%m-%d")

        connection = get_connection()
        cursor = connection.cursor()

        cursor.execute("""
            SELECT * FROM medicines
            WHERE quantity <= ?
               OR expiry_date <= ?
            ORDER BY name
        """, (LOW_STOCK_LIMIT, limit_date))

        rows = cursor.fetchall()
        connection.close()

        results = []

        for row in rows:
            labels = []
            kind = None

            try:
                expiry = datetime.strptime(row["expiry_date"], "%Y-%m-%d").date()
                days_left = (expiry - today).days
            except ValueError:
                days_left = None

            if days_left is not None:
                if days_left < 0:
                    labels.append("Expired")
                    kind = "expired"
                elif days_left == 0:
                    labels.append("Expires Today")
                    kind = "expired"
                elif days_left <= EXPIRY_WARNING_DAYS:
                    unit = "day" if days_left == 1 else "days"
                    labels.append(f"Expires in {days_left} {unit}")
                    kind = "soon"

            if row["quantity"] <= LOW_STOCK_LIMIT:
                labels.append("Low Stock")
                kind = kind or "low"

            if labels:
                results.append((row, labels, kind))

        return results

    def refresh_alerts(self):
        for item in self.alerts_tree.get_children():
            self.alerts_tree.delete(item)

        alerts = self.collect_alerts()

        for row, labels, kind in alerts:
            self.alerts_tree.insert(
                "",
                "end",
                tags=(kind,),
                values=(
                    row["name"],
                    row["quantity"],
                    row["expiry_date"],
                    ", ".join(labels)
                )
            )

       
        text = "Stock & Expiry Alerts"
        if alerts:
            text += f" ({len(alerts)})"

        self.nav_buttons["Stock & Expiry Alerts"].configure(text=text)

    def show_alert_popup(self):
        """Notification shown when the app starts."""
        alerts = self.collect_alerts()

        expiry_lines = []
        low_lines = []

        for row, labels, kind in alerts:
            if kind in ("expired", "soon"):
                expiry_lines.append(
                    f'- {row["name"]}: {labels[0]} ({row["expiry_date"]})'
                )

            if row["quantity"] <= LOW_STOCK_LIMIT:
                low_lines.append(f'- {row["name"]}: only {row["quantity"]} left')

        if not expiry_lines and not low_lines:
            return

        def section(title, lines):
            shown = lines[:8]
            text = title + "\n" + "\n".join(shown)
            if len(lines) > 8:
                text += f"\n...and {len(lines) - 8} more"
            return text

        parts = []

        if expiry_lines:
            parts.append(section("EXPIRY ALERT", expiry_lines))

        if low_lines:
            parts.append(section(f"LOW STOCK ALERT (quantity {LOW_STOCK_LIMIT} or less)", low_lines))

        messagebox.showwarning(
            "Stock & Expiry Alerts",
            "\n\n".join(parts) + "\n\nSee the 'Stock & Expiry Alerts' page for details."
        )

    def notify_low_stock(self, medicine_ids):
        """Notification after a sale if a sold medicine is now low on stock."""
        if not medicine_ids:
            return

        connection = get_connection()
        cursor = connection.cursor()

        placeholders = ",".join("?" * len(medicine_ids))

        cursor.execute(f"""
            SELECT name, quantity FROM medicines
            WHERE id IN ({placeholders}) AND quantity <= ?
        """, (*medicine_ids, LOW_STOCK_LIMIT))

        rows = cursor.fetchall()
        connection.close()

        if not rows:
            return

        lines = [f'- {row["name"]}: only {row["quantity"]} left' for row in rows]

        messagebox.showwarning(
            "Low Stock Alert",
            "These medicines are running low after this sale:\n\n" + "\n".join(lines)
        )


    def refresh_all(self):
        self.refresh_medicines()
        self.refresh_dashboard()
        self.refresh_sales()
        self.refresh_alerts()
        self.refresh_billing_medicine_list()


def run_app():
    initialize_database()

    while True:
        login_window = LoginWindow()
        login_window.mainloop()

       
        if not login_window.authenticated:
            break

        app = MainApplication()
        app.mainloop()

       
        if not app.logged_out:
            break


if __name__ == "__main__":
    run_app()
