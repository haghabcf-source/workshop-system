"""منطق النظام وقاعدة البيانات (SQLite). مفيش واجهة هنا."""
import hashlib
import hmac
import os
import secrets
import sqlite3
import tempfile
from contextlib import contextmanager
from datetime import datetime

DB_PATH = "workshop.db"
ACTIVE, DONE = "جاري", "منتهي"
INV_OK, INV_CANCELLED = "صادرة", "ملغية"

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    thickness TEXT NOT NULL,
    size TEXT NOT NULL,
    min_stock INTEGER NOT NULL DEFAULT 0,
    price REAL NOT NULL DEFAULT 0,
    UNIQUE (name, thickness, size)
);
-- كل حركة دخول (+) أو خروج (-). رصيد المخزن = مجموع الحركات.
CREATE TABLE IF NOT EXISTS stock_movements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id INTEGER NOT NULL REFERENCES items(id),
    qty INTEGER NOT NULL,
    kind TEXT NOT NULL,          -- purchase / project / sale / adjust
    ref_id INTEGER,
    note TEXT,
    date TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS purchases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id INTEGER NOT NULL REFERENCES items(id),
    qty INTEGER NOT NULL,
    unit_price REAL NOT NULL,
    supplier TEXT,
    date TEXT NOT NULL,
    total REAL NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS projects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,          -- اسم صاحب المشروع
    type TEXT,                   -- الطراز (أمريكاني ...)
    status TEXT NOT NULL DEFAULT 'جاري',
    created TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT ''  -- أوضة نوم / مطبخ / ...
);
CREATE TABLE IF NOT EXISTS project_requirements (
    project_id INTEGER NOT NULL REFERENCES projects(id),
    item_id INTEGER NOT NULL REFERENCES items(id),
    qty INTEGER NOT NULL,
    PRIMARY KEY (project_id, item_id)
);
CREATE TABLE IF NOT EXISTS waste (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(id),
    item_id INTEGER NOT NULL REFERENCES items(id),
    qty INTEGER NOT NULL,
    reason TEXT,
    date TEXT NOT NULL,
    unit_cost REAL NOT NULL DEFAULT 0   -- متوسط تكلفة اللوح وقت الهالك
);
CREATE TABLE IF NOT EXISTS sales (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id INTEGER NOT NULL REFERENCES items(id),
    qty INTEGER NOT NULL,
    unit_price REAL NOT NULL,   -- سعر البيع وقت العملية (بيفضل ثابت)
    total REAL NOT NULL,
    date TEXT NOT NULL,
    invoice_id INTEGER
);
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    pw_hash TEXT NOT NULL,
    salt TEXT NOT NULL,
    role TEXT NOT NULL,                 -- admin / store / sales
    active INTEGER NOT NULL DEFAULT 1,
    created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS customers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    phone TEXT NOT NULL DEFAULT '',
    address TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '',
    created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS invoices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id INTEGER REFERENCES customers(id),   -- NULL = عميل نقدي
    date TEXT NOT NULL,
    subtotal REAL NOT NULL,
    discount REAL NOT NULL DEFAULT 0,
    tax_percent REAL NOT NULL DEFAULT 0,
    net REAL NOT NULL,
    status TEXT NOT NULL DEFAULT 'صادرة',
    notes TEXT NOT NULL DEFAULT '',
    created_by TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS payments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id INTEGER REFERENCES customers(id),
    invoice_id INTEGER REFERENCES invoices(id),
    amount REAL NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    date TEXT NOT NULL,
    created_by TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""

# أعمدة اتضافت بعد النسخة الأولى (عشان قاعدة البيانات القديمة تتحدث لوحدها)
MIGRATIONS = [
    ("purchases", "total", "REAL NOT NULL DEFAULT 0"),
    ("waste", "unit_cost", "REAL NOT NULL DEFAULT 0"),
    ("projects", "kind", "TEXT NOT NULL DEFAULT ''"),
    ("sales", "invoice_id", "INTEGER"),
]


@contextmanager
def db():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys = ON")
    try:
        yield c
        c.commit()
    finally:
        c.close()


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def month_now():
    return datetime.now().strftime("%Y-%m")


def init_db():
    with db() as c:
        c.executescript(SCHEMA)
        for table, col, ddl in MIGRATIONS:
            cols = [r["name"] for r in c.execute(f"PRAGMA table_info({table})")]
            if col not in cols:
                c.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")


def label(name, thickness="", size=""):
    return " - ".join(str(p).strip() for p in (name, thickness, size) if p and str(p).strip())


def short(name, thickness=""):
    t = str(thickness or "").strip()
    return f"{name} ({t})" if t else name


def _positive(qty, what="العدد"):
    if int(qty) <= 0:
        raise ValueError(f"{what} لازم يكون أكبر من صفر")
    return int(qty)


def _balance(c, item_id):
    return c.execute("SELECT COALESCE(SUM(qty),0) FROM stock_movements WHERE item_id=?", (item_id,)).fetchone()[0]


def _avg_cost(c, item_id):
    """متوسط سعر شراء اللوح = إجمالي اللي اتدفع ÷ إجمالي الألواح المشتراة."""
    r = c.execute(
        "SELECT SUM(CASE WHEN total > 0 THEN total ELSE qty * unit_price END) AS t, SUM(qty) AS q "
        "FROM purchases WHERE item_id=?", (item_id,)).fetchone()
    return (r["t"] / r["q"]) if r["q"] else 0.0


# ───────── المخزن والمشتريات ─────────
def add_item(name, thickness, size, min_stock=0, price=0):
    if not name.strip():
        raise ValueError("اكتب اسم الصنف")
    try:
        with db() as c:
            return c.execute(
                "INSERT INTO items (name, thickness, size, min_stock, price) VALUES (?,?,?,?,?)",
                (name.strip(), str(thickness).strip(), size.strip(), int(min_stock), float(price)),
            ).lastrowid
    except sqlite3.IntegrityError:
        raise ValueError("الصنف ده موجود قبل كده، دوس على مربعه وزوّد الكمية")


def _purchase(c, item_id, qty, total, supplier):
    c.execute(
        "INSERT INTO purchases (item_id, qty, unit_price, supplier, date, total) VALUES (?,?,?,?,?,?)",
        (item_id, qty, total / qty, supplier.strip(), now(), total))
    c.execute("INSERT INTO stock_movements (item_id, qty, kind, note, date) VALUES (?,?,?,?,?)",
              (item_id, qty, "purchase", supplier.strip(), now()))


def _check_purchase(qty, total):
    qty = _positive(qty, "عدد الألواح")
    total = float(total)
    if total <= 0:
        raise ValueError("اكتب السعر الإجمالي للألواح")
    return qty, total


def add_purchase(item_id, qty, total_price, supplier=""):
    """شراء ألواح لصنف موجود: بيزوّد المخزن وبيحسب متوسط سعر اللوح."""
    qty, total = _check_purchase(qty, total_price)
    with db() as c:
        _purchase(c, item_id, qty, total, supplier)


def create_item_with_purchase(name, thickness, size, qty, total_price, supplier=""):
    """صنف جديد: ما بيتعملش غير ومعاه عملية شراء (مفيش حاجة بتدخل المخزن ببلاش)."""
    qty, total = _check_purchase(qty, total_price)
    item_id = add_item(name, thickness, size)
    with db() as c:
        _purchase(c, item_id, qty, total, supplier)
    return item_id


def adjust_stock(item_id, delta, note="جرد"):
    if int(delta) == 0:
        raise ValueError("اكتب الفرق (غير صفر)")
    with db() as c:
        if _balance(c, item_id) + int(delta) < 0:
            raise ValueError("التعديل هيخلي الرصيد بالسالب")
        c.execute("INSERT INTO stock_movements (item_id, qty, kind, note, date) VALUES (?,?,?,?,?)",
                  (item_id, int(delta), "adjust", note, now()))


def _reserved_by_item(c):
    """المحجوز = (المطلوب - المصروف) لكل مشروع جاري."""
    issued = {(r["pid"], r["item_id"]): r["s"] for r in c.execute(
        "SELECT ref_id AS pid, item_id, -SUM(qty) AS s FROM stock_movements "
        "WHERE kind='project' GROUP BY ref_id, item_id")}
    reserved = {}
    for r in c.execute(
            "SELECT r.project_id, r.item_id, r.qty FROM project_requirements r "
            "JOIN projects p ON p.id = r.project_id WHERE p.status = ?", (ACTIVE,)):
        left = max(r["qty"] - issued.get((r["project_id"], r["item_id"]), 0), 0)
        reserved[r["item_id"]] = reserved.get(r["item_id"], 0) + left
    return reserved


def list_items():
    """الأصناف بترتيب إضافتها (الجديد بيظهر في الآخر)."""
    with db() as c:
        reserved = _reserved_by_item(c)
        rows = c.execute(
            "SELECT i.*, COALESCE((SELECT SUM(qty) FROM stock_movements m WHERE m.item_id=i.id),0) AS balance "
            "FROM items i ORDER BY i.id").fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["label"] = label(r["name"], r["thickness"], r["size"])
            d["short"] = short(r["name"], r["thickness"])
            d["reserved"] = reserved.get(r["id"], 0)
            d["avg_cost"] = _avg_cost(c, r["id"])
            if d["balance"] < d["reserved"]:
                d["status"] = "عجز (أقل من المحجوز للمشاريع)"
            elif d["balance"] < d["min_stock"]:
                d["status"] = "تحت الحد الأدنى"
            else:
                d["status"] = "متاح"
            out.append(d)
    return out


def get_item(item_id):
    return next(i for i in list_items() if i["id"] == item_id)


def _month_clause(col, month):
    return (f" AND substr({col},1,7)=?", (month,)) if month else ("", ())


def list_purchases(month=None):
    cl, args = _month_clause("p.date", month)
    with db() as c:
        rows = [dict(r) for r in c.execute(
            "SELECT p.date, i.name, i.thickness, i.size, p.qty, p.unit_price, p.supplier, "
            "CASE WHEN p.total > 0 THEN p.total ELSE p.qty * p.unit_price END AS total "
            f"FROM purchases p JOIN items i ON i.id = p.item_id WHERE 1=1{cl} ORDER BY p.id DESC", args)]
    for r in rows:
        r["label"] = label(r["name"], r["thickness"], r["size"])
    return rows


# ───────── المشاريع ─────────
def create_project(owner, kind, style, materials):
    """مشروع جديد بمواده. بيسحب من المخزن فورًا اللي متاح، وبيرجع النواقص (لو في)."""
    owner = owner.strip()
    if not owner:
        raise ValueError("اكتب اسم صاحب المشروع")
    mats = {int(k): int(v) for k, v in materials.items() if int(v) > 0}
    if not mats:
        raise ValueError("اختار مادة واحدة على الأقل")
    shortages = []
    with db() as c:
        pid = c.execute(
            "INSERT INTO projects (name, type, kind, status, created) VALUES (?,?,?,?,?)",
            (owner, style.strip(), kind, ACTIVE, now())).lastrowid
        for item_id, qty in mats.items():
            c.execute("INSERT INTO project_requirements (project_id, item_id, qty) VALUES (?,?,?)",
                      (pid, item_id, qty))
            take = min(qty, _balance(c, item_id))
            if take > 0:
                c.execute("INSERT INTO stock_movements (item_id, qty, kind, ref_id, date) VALUES (?,?,?,?,?)",
                          (item_id, -take, "project", pid, now()))
            if take < qty:
                r = c.execute("SELECT name, thickness, size FROM items WHERE id=?", (item_id,)).fetchone()
                shortages.append({"label": label(r["name"], r["thickness"], r["size"]), "missing": qty - take})
    return pid, shortages


def list_projects(status=None):
    sql, args = "SELECT * FROM projects", ()
    if status:
        sql, args = sql + " WHERE status=?", (status,)
    with db() as c:
        return [dict(r) for r in c.execute(sql + " ORDER BY id DESC", args)]


def get_project(pid):
    with db() as c:
        return dict(c.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone())


def set_project_status(pid, status):
    with db() as c:
        c.execute("UPDATE projects SET status=? WHERE id=?", (status, pid))


def add_boards_to_project(pid, item_id, qty):
    """إضافة ألواح لمشروع شغال: بتتسحب من المخزن فورًا."""
    qty = _positive(qty)
    with db() as c:
        bal = _balance(c, item_id)
        if qty > bal:
            raise ValueError(f"الرصيد المتاح {bal} بس")
        c.execute("INSERT INTO stock_movements (item_id, qty, kind, ref_id, date) VALUES (?,?,?,?,?)",
                  (item_id, -qty, "project", pid, now()))
        issued = -c.execute("SELECT SUM(qty) FROM stock_movements WHERE kind='project' AND ref_id=? AND item_id=?",
                            (pid, item_id)).fetchone()[0]
        c.execute(
            "INSERT INTO project_requirements (project_id, item_id, qty) VALUES (?,?,?) "
            "ON CONFLICT(project_id, item_id) DO UPDATE SET qty = MAX(qty, excluded.qty)",
            (pid, item_id, issued))


def project_rows(pid):
    """لكل صنف: المطلوب، المصروف، الهالك، المستخدم فعليًا، الناقص."""
    with db() as c:
        req = {r["item_id"]: r["qty"] for r in c.execute(
            "SELECT item_id, qty FROM project_requirements WHERE project_id=?", (pid,))}
        iss = {r["item_id"]: r["s"] for r in c.execute(
            "SELECT item_id, -SUM(qty) AS s FROM stock_movements "
            "WHERE kind='project' AND ref_id=? GROUP BY item_id", (pid,))}
        was = {r["item_id"]: r["s"] for r in c.execute(
            "SELECT item_id, SUM(qty) AS s FROM waste WHERE project_id=? GROUP BY item_id", (pid,))}
        labels = {r["id"]: label(r["name"], r["thickness"], r["size"]) for r in c.execute("SELECT * FROM items")}
    rows = []
    for item_id in sorted(set(req) | set(iss) | set(was)):
        taken, w = iss.get(item_id, 0), was.get(item_id, 0)
        rows.append({"item_id": item_id, "label": labels[item_id], "required": req.get(item_id, 0),
                     "issued": taken, "waste": w, "used": taken - w,
                     "missing": max(req.get(item_id, 0) - taken, 0)})
    return rows


# ───────── الهالك ─────────
def add_waste(pid, item_id, qty, reason=""):
    """الهالك جزء من اللي اتصرف للمشروع، فمبيخصمش من المخزن تاني."""
    qty = _positive(qty)
    row = next((r for r in project_rows(pid) if r["item_id"] == item_id), None)
    available = (row["issued"] - row["waste"]) if row else 0
    if qty > available:
        raise ValueError(f"اللي اتصرف للمشروع من الصنف ده ومتسجلش هالك: {available} بس")
    with db() as c:
        c.execute("INSERT INTO waste (project_id, item_id, qty, reason, date, unit_cost) VALUES (?,?,?,?,?,?)",
                  (pid, item_id, qty, reason.strip(), now(), _avg_cost(c, item_id)))


def waste_list(pid=None, month=None):
    """هالك مشروع (pid) أو الهالك العام، ولشهر معين لو month=YYYY-MM. فيه خسارة كل بند."""
    cond, args = "", []
    if pid is not None:
        cond += " AND w.project_id=?"
        args.append(pid)
    cl, a = _month_clause("w.date", month)
    with db() as c:
        rows = [dict(r) for r in c.execute(
            "SELECT w.date, w.project_id, p.name AS project, p.kind, w.item_id, i.name, i.thickness, i.size, "
            "w.qty, w.reason, w.unit_cost FROM waste w JOIN projects p ON p.id = w.project_id "
            f"JOIN items i ON i.id = w.item_id WHERE 1=1{cond}{cl} ORDER BY w.id DESC", (*args, *a))]
        costs = {}
        for r in rows:
            r["label"] = label(r["name"], r["thickness"], r["size"])
            cost = r["unit_cost"] or costs.setdefault(r["item_id"], _avg_cost(c, r["item_id"]))
            r["loss"] = r["qty"] * cost
    return rows


def waste_by_project(month=None):
    """المشاريع مرتبة من الأكتر هالك."""
    agg = {}
    for r in waste_list(month=month):
        a = agg.setdefault(r["project_id"], {"project": r["project"], "qty": 0, "loss": 0.0})
        a["qty"] += r["qty"]
        a["loss"] += r["loss"]
    return sorted(agg.values(), key=lambda a: (-a["qty"], -a["loss"]))


def waste_by_item(month=None):
    """الهالك لكل نوع ألواح، وجواه الهالك ده حصل في أنهي مشاريع."""
    agg = {}
    for r in waste_list(month=month):
        a = agg.setdefault(r["item_id"], {"label": r["label"], "qty": 0, "loss": 0.0, "rows": []})
        a["qty"] += r["qty"]
        a["loss"] += r["loss"]
        a["rows"].append(r)
    return sorted(agg.values(), key=lambda a: -a["qty"])


# ───────── المبيعات ─────────
def set_price(item_id, price):
    if float(price) < 0:
        raise ValueError("السعر مينفعش يكون بالسالب")
    with db() as c:
        c.execute("UPDATE items SET price=? WHERE id=?", (float(price), item_id))


def bump_prices(percent):
    factor = 1 + float(percent) / 100
    if factor < 0:
        raise ValueError("النسبة غير منطقية")
    with db() as c:
        c.execute("UPDATE items SET price = ROUND(price * ?, 2)", (factor,))


def sell(item_id, qty, customer_id=None, user=""):
    """بيع سريع لصنف واحد: بيطلع فاتورة بسطر واحد."""
    return create_invoice(customer_id, [(item_id, qty)], user=user)


def list_sales(month=None):
    """سطور البيع (الفواتير الملغية مش بتظهر)."""
    cl, args = _month_clause("s.date", month)
    with db() as c:
        rows = [dict(r) for r in c.execute(
            "SELECT s.date, s.invoice_id, i.name, i.thickness, i.size, s.qty, s.unit_price, s.total "
            "FROM sales s JOIN items i ON i.id = s.item_id LEFT JOIN invoices v ON v.id = s.invoice_id "
            f"WHERE COALESCE(v.status, ?) = ?{cl} ORDER BY s.id DESC", (INV_OK, INV_OK, *args))]
    for r in rows:
        r["label"] = label(r["name"], r["thickness"], r["size"])
    return rows


# ───────── الجرد الشهري (على التقويم) ─────────
def months():
    """كل شهر من أول حركة لحد الشهر الحالي، الأحدث الأول. الشهور القديمة بتفضل محفوظة."""
    cur = month_now()
    with db() as c:
        first = c.execute(
            "SELECT MIN(d) FROM (SELECT substr(date,1,7) d FROM sales UNION ALL "
            "SELECT substr(date,1,7) FROM waste UNION ALL SELECT substr(date,1,7) FROM purchases "
            "UNION ALL SELECT substr(date,1,7) FROM stock_movements)").fetchone()[0] or cur
    first = min(first, cur)
    y, m = int(first[:4]), int(first[5:7])
    out = []
    while f"{y:04d}-{m:02d}" <= cur:
        out.append(f"{y:04d}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out[::-1]


def month_summary(month):
    with db() as c:
        inv = c.execute("SELECT COALESCE(SUM(net),0) FROM invoices WHERE status=? AND substr(date,1,7)=?",
                        (INV_OK, month)).fetchone()[0]
        old = c.execute("SELECT COALESCE(SUM(total),0) FROM sales WHERE invoice_id IS NULL AND substr(date,1,7)=?",
                        (month,)).fetchone()[0]
        qty = c.execute(
            "SELECT COALESCE(SUM(s.qty),0) FROM sales s LEFT JOIN invoices v ON v.id = s.invoice_id "
            "WHERE COALESCE(v.status, ?) = ? AND substr(s.date,1,7)=?", (INV_OK, INV_OK, month)).fetchone()[0]
        p = c.execute("SELECT COALESCE(SUM(CASE WHEN total > 0 THEN total ELSE qty * unit_price END),0) AS t, "
                      "COALESCE(SUM(qty),0) AS q FROM purchases WHERE substr(date,1,7)=?", (month,)).fetchone()
        end_stock = c.execute("SELECT COALESCE(SUM(qty),0) FROM stock_movements WHERE substr(date,1,7)<=?",
                              (month,)).fetchone()[0]
    w = waste_list(month=month)
    return {"sales_total": inv + old, "sales_qty": qty,
            "waste_qty": sum(r["qty"] for r in w), "waste_loss": sum(r["loss"] for r in w),
            "buy_total": p["t"], "buy_qty": p["q"], "end_stock": end_stock}


# ───────── المستخدمين والصلاحيات ─────────
ROLES = {"admin": "مدير", "store": "أمين مخزن", "sales": "بائع"}
ROLE_TABS = {
    "admin": ["المخزن", "المشتريات", "المشاريع", "الهالك", "المبيعات", "العملاء", "الجرد", "الإدارة"],
    "store": ["المخزن", "المشتريات", "المشاريع", "الهالك"],
    "sales": ["المبيعات", "العملاء"],
}


def _hash(password, salt_hex):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), 200_000).hex()


def user_count():
    with db() as c:
        return c.execute("SELECT COUNT(*) FROM users").fetchone()[0]


def create_user(username, password, role):
    username = username.strip()
    if not username:
        raise ValueError("اكتب اسم المستخدم")
    if len(password) < 4:
        raise ValueError("كلمة السر لازم تكون 4 حروف على الأقل")
    if role not in ROLES:
        raise ValueError("الصلاحية غير معروفة")
    salt = secrets.token_hex(16)
    try:
        with db() as c:
            c.execute("INSERT INTO users (username, pw_hash, salt, role, created) VALUES (?,?,?,?,?)",
                      (username, _hash(password, salt), salt, role, now()))
    except sqlite3.IntegrityError:
        raise ValueError("اسم المستخدم موجود قبل كده")


def verify_login(username, password):
    with db() as c:
        r = c.execute("SELECT * FROM users WHERE username=? AND active=1", (username.strip(),)).fetchone()
    if r and hmac.compare_digest(r["pw_hash"], _hash(password, r["salt"])):
        return {"id": r["id"], "username": r["username"], "role": r["role"]}
    return None


def list_users():
    with db() as c:
        return [dict(r) for r in c.execute("SELECT id, username, role, active, created FROM users ORDER BY id")]


def update_user(user_id, role=None, active=None):
    """تعديل صلاحية أو تفعيل مستخدم. مينفعش يتشال آخر مدير شغال."""
    with db() as c:
        u = c.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        new_role = role if role is not None else u["role"]
        new_active = int(active) if active is not None else u["active"]
        others = c.execute("SELECT COUNT(*) FROM users WHERE role='admin' AND active=1 AND id<>?",
                           (user_id,)).fetchone()[0]
        if others == 0 and (new_role != "admin" or not new_active):
            raise ValueError("لازم يفضل مدير واحد شغال على الأقل")
        c.execute("UPDATE users SET role=?, active=? WHERE id=?", (new_role, new_active, user_id))


def reset_password(user_id, password):
    if len(password) < 4:
        raise ValueError("كلمة السر لازم تكون 4 حروف على الأقل")
    salt = secrets.token_hex(16)
    with db() as c:
        c.execute("UPDATE users SET pw_hash=?, salt=? WHERE id=?", (_hash(password, salt), salt, user_id))


# ───────── إعدادات الورشة (بتظهر في الطباعة) ─────────
DEFAULT_SETTINGS = {"shop_name": "الورشة", "phone": "", "address": "", "tax_percent": "0"}


def get_settings():
    with db() as c:
        saved = {r["key"]: r["value"] for r in c.execute("SELECT * FROM settings")}
    return {**DEFAULT_SETTINGS, **saved}


def set_settings(values):
    with db() as c:
        for k, v in values.items():
            if k in DEFAULT_SETTINGS:
                c.execute("INSERT INTO settings (key, value) VALUES (?,?) "
                          "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (k, str(v)))


# ───────── العملاء ─────────
def _customer_balance(c, cid):
    inv = c.execute("SELECT COALESCE(SUM(net),0) FROM invoices WHERE customer_id=? AND status=?",
                    (cid, INV_OK)).fetchone()[0]
    paid = c.execute("SELECT COALESCE(SUM(amount),0) FROM payments WHERE customer_id=?", (cid,)).fetchone()[0]
    return round(inv - paid, 2)


def add_customer(name, phone="", address="", notes=""):
    if not name.strip():
        raise ValueError("اكتب اسم العميل")
    with db() as c:
        return c.execute("INSERT INTO customers (name, phone, address, notes, created) VALUES (?,?,?,?,?)",
                         (name.strip(), phone.strip(), address.strip(), notes.strip(), now())).lastrowid


def update_customer(cid, name, phone="", address="", notes=""):
    if not name.strip():
        raise ValueError("اكتب اسم العميل")
    with db() as c:
        c.execute("UPDATE customers SET name=?, phone=?, address=?, notes=? WHERE id=?",
                  (name.strip(), phone.strip(), address.strip(), notes.strip(), cid))


def list_customers(search=None):
    """العملاء ومعاهم الرصيد (الموجب = عليه فلوس للورشة)."""
    with db() as c:
        rows = [dict(r) for r in c.execute("SELECT * FROM customers ORDER BY name")]
        for r in rows:
            r["balance"] = _customer_balance(c, r["id"])
    if search and search.strip():
        q = search.strip().lower()
        rows = [r for r in rows if q in r["name"].lower() or q in r["phone"]]
    return rows


def get_customer(cid):
    return next(r for r in list_customers() if r["id"] == cid)


def add_payment(customer_id, amount, note="", user=""):
    if float(amount) <= 0:
        raise ValueError("اكتب مبلغ أكبر من صفر")
    with db() as c:
        c.execute("INSERT INTO payments (customer_id, amount, note, date, created_by) VALUES (?,?,?,?,?)",
                  (customer_id, float(amount), note.strip(), now(), user))


def customer_statement(cid):
    """كشف حساب: الفواتير (مدين) والدفعات (دائن) بالترتيب مع الرصيد الجاري."""
    with db() as c:
        ev = [(r["date"], r["id"], f"فاتورة رقم {r['id']:05d}" + ("" if r["status"] == INV_OK else " (ملغية)"),
               r["net"] if r["status"] == INV_OK else 0, 0, 0)
              for r in c.execute("SELECT id, date, net, status FROM invoices WHERE customer_id=?", (cid,))]
        ev += [(r["date"], r["id"], "دفعة" + (f" - {r['note']}" if r["note"] else ""), 0, r["amount"], 1)
               for r in c.execute("SELECT id, date, amount, note FROM payments WHERE customer_id=?", (cid,))]
    rows, bal = [], 0.0
    for date, _, desc, debit, credit, _ in sorted(ev, key=lambda e: (e[0], e[5], e[1])):
        bal = round(bal + debit - credit, 2)
        rows.append({"date": date, "desc": desc, "debit": debit, "credit": credit, "balance": bal})
    return rows


# ───────── الفواتير ─────────
def create_invoice(customer_id, lines, discount=0, tax_percent=0, paid=None, notes="", user=""):
    """lines = [(item_id, qty)]. بتسحب من المخزن فورًا. paid=None معناها مدفوعة بالكامل.
    البيع الآجل (مدفوع أقل من الصافي) مسموح لعميل مسجل بس."""
    agg = {}
    for item_id, qty in lines:
        agg[int(item_id)] = agg.get(int(item_id), 0) + _positive(qty)
    if not agg:
        raise ValueError("الفاتورة فاضية")
    discount, tax = float(discount), float(tax_percent)
    if discount < 0 or tax < 0:
        raise ValueError("الخصم والضريبة مينفعش يكونوا بالسالب")
    with db() as c:
        rows, subtotal = [], 0.0
        for item_id, qty in agg.items():
            it = c.execute("SELECT name, thickness, size, price FROM items WHERE id=?", (item_id,)).fetchone()
            lab = label(it["name"], it["thickness"], it["size"])
            if it["price"] <= 0:
                raise ValueError(f"حدد سعر للصنف الأول: {lab}")
            bal = _balance(c, item_id)
            if qty > bal:
                raise ValueError(f"{lab}: الرصيد المتاح {bal} بس")
            rows.append((item_id, qty, it["price"]))
            subtotal += qty * it["price"]
        if discount > subtotal:
            raise ValueError("الخصم أكبر من إجمالي الفاتورة")
        net = round((subtotal - discount) * (1 + tax / 100), 2)
        paid = net if paid is None else round(float(paid), 2)
        if paid < 0 or paid > net:
            raise ValueError("المبلغ المدفوع لازم يكون بين صفر وصافي الفاتورة")
        if customer_id is None and paid < net:
            raise ValueError("البيع الآجل لازم يكون لعميل مسجل")
        stamp = now()
        inv_id = c.execute(
            "INSERT INTO invoices (customer_id, date, subtotal, discount, tax_percent, net, notes, created_by) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (customer_id, stamp, subtotal, discount, tax, net, notes.strip(), user)).lastrowid
        for item_id, qty, price in rows:
            sid = c.execute(
                "INSERT INTO sales (item_id, qty, unit_price, total, date, invoice_id) VALUES (?,?,?,?,?,?)",
                (item_id, qty, price, qty * price, stamp, inv_id)).lastrowid
            c.execute("INSERT INTO stock_movements (item_id, qty, kind, ref_id, date) VALUES (?,?,?,?,?)",
                      (item_id, -qty, "sale", sid, stamp))
        if paid > 0:
            c.execute("INSERT INTO payments (customer_id, invoice_id, amount, note, date, created_by) "
                      "VALUES (?,?,?,?,?,?)", (customer_id, inv_id, paid, "عند الفاتورة", stamp, user))
    return inv_id


def list_invoices(month=None, customer_id=None):
    cond, args = "", []
    if customer_id is not None:
        cond, args = " AND i.customer_id=?", [customer_id]
    cl, a = _month_clause("i.date", month)
    with db() as c:
        rows = [dict(r) for r in c.execute(
            "SELECT i.id, i.date, i.net, i.status, i.customer_id, cu.name AS customer, "
            "COALESCE((SELECT SUM(amount) FROM payments p WHERE p.invoice_id=i.id),0) AS paid "
            "FROM invoices i LEFT JOIN customers cu ON cu.id = i.customer_id "
            f"WHERE 1=1{cond}{cl} ORDER BY i.id DESC", (*args, *a))]
    for r in rows:
        r["remaining"] = round(r["net"] - r["paid"], 2) if r["status"] == INV_OK else 0
    return rows


def get_invoice(inv_id):
    with db() as c:
        inv = dict(c.execute(
            "SELECT i.*, cu.name AS customer, cu.phone AS phone FROM invoices i "
            "LEFT JOIN customers cu ON cu.id = i.customer_id WHERE i.id=?", (inv_id,)).fetchone())
        inv["lines"] = [dict(r, label=label(r["name"], r["thickness"], r["size"])) for r in c.execute(
            "SELECT i.name, i.thickness, i.size, s.qty, s.unit_price, s.total FROM sales s "
            "JOIN items i ON i.id = s.item_id WHERE s.invoice_id=? ORDER BY s.id", (inv_id,))]
        inv["paid"] = c.execute("SELECT COALESCE(SUM(amount),0) FROM payments WHERE invoice_id=?",
                                (inv_id,)).fetchone()[0]
        inv["remaining"] = round(inv["net"] - inv["paid"], 2) if inv["status"] == INV_OK else 0
        inv["customer_balance"] = _customer_balance(c, inv["customer_id"]) if inv["customer_id"] else None
    return inv


def cancel_invoice(inv_id, user=""):
    """إلغاء فاتورة: الألواح بترجع المخزن. الدفعات المسجلة بتفضل رصيد للعميل."""
    with db() as c:
        inv = c.execute("SELECT status FROM invoices WHERE id=?", (inv_id,)).fetchone()
        if inv["status"] != INV_OK:
            raise ValueError("الفاتورة دي ملغية قبل كده")
        for s in c.execute("SELECT id, item_id, qty FROM sales WHERE invoice_id=?", (inv_id,)).fetchall():
            c.execute("INSERT INTO stock_movements (item_id, qty, kind, ref_id, note, date) VALUES (?,?,?,?,?,?)",
                      (s["item_id"], s["qty"], "return", s["id"], f"إلغاء فاتورة {inv_id} {user}".strip(), now()))
        c.execute("UPDATE invoices SET status=? WHERE id=?", (INV_CANCELLED, inv_id))


# ───────── نسخة احتياطية ─────────
def backup_bytes():
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    try:
        src, dst = sqlite3.connect(DB_PATH), sqlite3.connect(path)
        src.backup(dst)
        dst.close()
        src.close()
        with open(path, "rb") as f:
            return f.read()
    finally:
        os.remove(path)
