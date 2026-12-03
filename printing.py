"""صفحات HTML جاهزة للطباعة (فاتورة، كشف حساب، جرد شهر). الطباعة من المتصفح (Ctrl+P) وتنفع تتحفظ PDF."""
import html

CSS = """
body{font-family:Tahoma,Arial,sans-serif;margin:0;background:#eee;color:#111}
.bar{padding:10px;text-align:center}.bar button{font:inherit;padding:8px 22px;cursor:pointer}
.page{background:#fff;max-width:760px;margin:0 auto 20px;padding:28px 34px;box-sizing:border-box}
header{text-align:center;border-bottom:2px solid #333;padding-bottom:10px;margin-bottom:14px}
header h1{margin:0 0 4px;font-size:26px}
h2{font-size:19px;margin:0 0 10px}
.meta{display:flex;justify-content:space-between;flex-wrap:wrap;gap:6px;margin-bottom:12px;font-size:14px}
table{width:100%;border-collapse:collapse;font-size:14px;margin-bottom:12px}
th,td{border:1px solid #888;padding:7px 9px;text-align:right}th{background:#eee}
.tot{width:55%;margin-right:0;margin-left:auto}.tot td:first-child{background:#f5f5f5;font-weight:700}
.stamp{color:#b00;font-weight:700;font-size:20px;text-align:center}
.foot{margin-top:24px;display:flex;justify-content:space-between;font-size:13px}
@media print{body{background:#fff}.bar{display:none}.page{margin:0;max-width:none;padding:0}}
"""


def esc(x):
    return html.escape(str(x if x is not None else ""))


def n(x):
    return f"{x:,.2f}"


def _wrap(title, body, settings):
    contact = " | ".join(esc(x) for x in (settings.get("phone"), settings.get("address")) if x)
    return (f'<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><title>{esc(title)}</title>'
            f'<style>{CSS}</style></head><body><div class="bar"><button onclick="window.print()">🖨️ طباعة</button></div>'
            f'<div class="page"><header><h1>{esc(settings.get("shop_name"))}</h1><div>{contact}</div></header>'
            f'{body}</div></body></html>')


def invoice_html(inv, settings):
    lines = "".join(
        f"<tr><td>{i}</td><td>{esc(l['label'])}</td><td>{l['qty']}</td><td>{n(l['unit_price'])}</td>"
        f"<td>{n(l['total'])}</td></tr>" for i, l in enumerate(inv["lines"], 1))
    tax_amount = (inv["subtotal"] - inv["discount"]) * inv["tax_percent"] / 100
    rows = [("الإجمالي", inv["subtotal"])]
    if inv["discount"]:
        rows.append(("الخصم", -inv["discount"]))
    if inv["tax_percent"]:
        rows.append((f"الضريبة ({inv['tax_percent']:g}%)", tax_amount))
    rows += [("الصافي", inv["net"]), ("المدفوع", inv["paid"]), ("المتبقي", inv["remaining"])]
    if inv["customer_balance"] is not None:
        rows.append(("رصيد العميل الحالي", inv["customer_balance"]))
    totals = "".join(f"<tr><td>{esc(k)}</td><td>{n(v)}</td></tr>" for k, v in rows)
    who = esc(inv["customer"] or "عميل نقدي") + (f" - {esc(inv['phone'])}" if inv.get("phone") else "")
    cancelled = '<div class="stamp">فاتورة ملغية</div>' if inv["status"] != "صادرة" else ""
    notes = f"<p>ملاحظات: {esc(inv['notes'])}</p>" if inv["notes"] else ""
    body = (f'<h2>فاتورة رقم {inv["id"]:05d}</h2>{cancelled}'
            f'<div class="meta"><span>العميل: {who}</span><span>التاريخ: {esc(inv["date"])}</span></div>'
            f'<table><tr><th>#</th><th>الصنف</th><th>العدد</th><th>سعر اللوح</th><th>الإجمالي</th></tr>{lines}</table>'
            f'<table class="tot">{totals}</table>{notes}'
            f'<div class="foot"><span>المستلم: ................</span><span>أصدرها: {esc(inv["created_by"])}</span></div>')
    return _wrap(f"فاتورة {inv['id']:05d}", body, settings)


def statement_html(customer, rows, settings):
    trs = "".join(
        f"<tr><td>{esc(r['date'])}</td><td>{esc(r['desc'])}</td><td>{n(r['debit']) if r['debit'] else ''}</td>"
        f"<td>{n(r['credit']) if r['credit'] else ''}</td><td>{n(r['balance'])}</td></tr>" for r in rows)
    body = (f'<h2>كشف حساب: {esc(customer["name"])}</h2>'
            f'<div class="meta"><span>التليفون: {esc(customer["phone"])}</span>'
            f'<span>الرصيد الحالي: <b>{n(customer["balance"])}</b> جنيه</span></div>'
            f'<table><tr><th>التاريخ</th><th>البيان</th><th>مدين (فواتير)</th><th>دائن (دفعات)</th><th>الرصيد</th></tr>{trs}</table>'
            '<p>الرصيد الموجب = المطلوب من العميل. السالب = رصيد للعميل.</p>')
    return _wrap(f"كشف حساب {customer['name']}", body, settings)


def month_html(month_label, s, settings):
    rows = [("إجمالي المبيعات", f"{n(s['sales_total'])} جنيه"), ("الألواح المباعة", s["sales_qty"]),
            ("ألواح الهالك", s["waste_qty"]), ("خسائر الهالك", f"{n(s['waste_loss'])} جنيه"),
            ("إجمالي المشتريات", f"{n(s['buy_total'])} جنيه"), ("ألواح اتشترت", s["buy_qty"]),
            ("رصيد المخزن آخر الشهر", s["end_stock"])]
    trs = "".join(f"<tr><td>{esc(k)}</td><td>{esc(v)}</td></tr>" for k, v in rows)
    return _wrap(f"جرد {month_label}", f"<h2>جرد شهر {esc(month_label)}</h2><table>{trs}</table>", settings)
