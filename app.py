"""واجهة سيستم الورشة (Streamlit). التشغيل: streamlit run app.py"""
import html

import streamlit as st
import streamlit.components.v1 as components

import art
import db
import printing

st.set_page_config(page_title="سيستم الورشه", page_icon="🪵", layout="wide")
st.markdown(
    """<style>
html, body, [data-testid='stAppViewContainer'], [data-testid='stDialog'], [data-testid='stSidebar'] {direction: rtl;}
[data-testid='stDataFrame'] {direction: ltr;}
.card-lbl {text-align:center; font-weight:700; font-size:1.05rem; margin-top:6px;}
.card-sub {text-align:center; opacity:.8; font-size:.9rem; min-height:1.3rem;}
.bad {color:#ff6b5b; font-weight:700;}
</style>""",
    unsafe_allow_html=True,
)
db.init_db()

MONTHS_AR = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو",
             "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]


def fmt_month(m):
    return m if m == "كل الشهور" else f"{MONTHS_AR[int(m[5:]) - 1]} {m[:4]}"


def money(x):
    return f"{x:,.0f} جنيه"


def esc(x):
    return html.escape(str(x))


def grid(items, n=3):
    """بيرجع (عمود، عنصر) بحيث كل صف فيه 3 مربعات، والجديد بينزل تحت لوحده."""
    for i in range(0, len(items), n):
        cols = st.columns(n)
        for col, it in zip(cols, items[i:i + n]):
            yield col, it


def flash(kind, msg):
    st.session_state["flash"] = (kind, msg)
    st.rerun()


def item_card(it, key, btn, extra=""):
    """مربع صنف: رسمة لوح + الاسم والسمك + زر. بيرجع True لو اتضغط."""
    with st.container(border=True):
        st.markdown(
            art.board_svg(it["name"], it["id"])
            + f'<div class="card-lbl">{esc(it["short"])}</div>'
            + f'<div class="card-sub">{extra}</div>',
            unsafe_allow_html=True,
        )
        return st.button(btn, key=key, use_container_width=True)


def stock_line(it):
    txt = f'الرصيد: {it["balance"]} | {esc(it["size"])}'
    return txt + (' <span class="bad">• ناقص</span>' if it["status"] != "متاح" else "")


def print_view(page, filename):
    """معاينة صفحة الطباعة + تحميلها. الطباعة: زر الطباعة أو Ctrl+P (وتنفع تتحفظ PDF)."""
    components.html(page, height=620, scrolling=True)
    st.download_button("⬇️ تحميل الصفحة (افتحها واطبعها لو زر الطباعة ما اشتغلش)", page.encode("utf-8"),
                       file_name=filename, mime="text/html")


# ═════════ الدخول والصلاحيات ═════════
def auth_gate():
    if db.user_count() == 0:
        st.title("🪵 إعداد أول مرة")
        st.info("اعمل حساب المدير. باقي المستخدمين بتضيفهم بعد كده من تبويب «الإدارة».")
        with st.form("setup"):
            u = st.text_input("اسم المستخدم")
            p = st.text_input("كلمة السر", type="password")
            p2 = st.text_input("تأكيد كلمة السر", type="password")
            if st.form_submit_button("إنشاء الحساب", type="primary"):
                if p != p2:
                    st.error("كلمتين السر مش متطابقين")
                else:
                    try:
                        db.create_user(u, p, "admin")
                    except ValueError as e:
                        st.error(str(e))
                    else:
                        st.session_state["user"] = db.verify_login(u, p)
                        st.rerun()
        st.stop()
    if "user" not in st.session_state:
        st.title("🪵 سيستم الورشة")
        with st.form("login"):
            u = st.text_input("اسم المستخدم")
            p = st.text_input("كلمة السر", type="password")
            if st.form_submit_button("دخول", type="primary"):
                user = db.verify_login(u, p)
                if user:
                    st.session_state["user"] = user
                    st.rerun()
                st.error("اسم المستخدم أو كلمة السر غلط")
        st.stop()


auth_gate()
USER = st.session_state["user"]


# ═════════ نوافذ الإدخال: المخزن والمشاريع ═════════
@st.dialog("إضافة ألواح للمخزن (شراء)")
def purchase_dialog(it=None):
    """it=None معناها مربع جديد. أي ألواح بتدخل المخزن لازم تتسجل كشراء."""
    if it:
        st.subheader(it["label"])
    else:
        name = st.text_input("الاسم", key="pd_name")
        c1, c2 = st.columns(2)
        size = c1.text_input("المقاس", value="122×244", key="pd_size")
        thick = c2.text_input("السمك", key="pd_thick")
    qty = st.number_input("عدد الألواح", min_value=0, step=1, key="pd_qty")
    total = st.number_input("السعر الإجمالي للألواح (جنيه)", min_value=0.0, step=50.0, key="pd_total")
    supplier = st.text_input("المورد (اختياري)", key="pd_sup")
    if qty > 0 and total > 0:
        st.info(f"متوسط سعر اللوح: **{total / qty:,.2f}** جنيه")
    if st.button("✅ موافق", type="primary", use_container_width=True, key="pd_ok"):
        try:
            if it:
                db.add_purchase(it["id"], int(qty), total, supplier)
            else:
                db.create_item_with_purchase(name, thick, size, int(qty), total, supplier)
        except ValueError as e:
            st.error(str(e))
            return
        flash("success", "تم الشراء وزاد المخزن")


@st.dialog("مشروع جديد", width="large")
def new_project_dialog():
    kind = st.radio("نوع المشروع", art.KINDS, horizontal=True, key="np_kind")
    c1, c2 = st.columns(2)
    owner = c1.text_input("اسم صاحب المشروع (مثلاً: مطبخ الدكتور محمد)", key="np_owner")
    style = c2.text_input("الطراز (أمريكاني، ...)", key="np_style")
    st.markdown("**اختار المواد وحدد العدد المطلوب من كل مادة:**")
    items = db.list_items()
    if not items:
        st.warning("المخزن فاضي. ضيف أصناف من قسم المخزن الأول.")
    wanted = {}
    for col, it in grid(items):
        with col, st.container(border=True):
            st.markdown(
                art.board_svg(it["name"], it["id"])
                + f'<div class="card-lbl">{esc(it["short"])}</div>'
                + f'<div class="card-sub">الموجود: {it["balance"]}</div>',
                unsafe_allow_html=True,
            )
            q = st.number_input("العدد المطلوب", min_value=0, step=1, key=f"np_q_{it['id']}")
            wanted[it["id"]] = q
            if q > it["balance"]:
                st.markdown(f'<div class="bad">ناقص {q - it["balance"]} لوح</div>', unsafe_allow_html=True)
    if st.button("💾 حفظ المشروع وسحب المواد من المخزن", type="primary", use_container_width=True, key="np_ok"):
        try:
            _, shortages = db.create_project(owner, kind, style, wanted)
        except ValueError as e:
            st.error(str(e))
            return
        if shortages:
            miss = "، ".join(f'{s["label"]}: ناقص {s["missing"]}' for s in shortages)
            flash("warning", f"اتحفظ المشروع واتسحب المتاح من المخزن. النواقص: {miss}")
        flash("success", "اتحفظ المشروع واتسحبت المواد من المخزن")


@st.dialog("تفاصيل المشروع", width="large")
def project_dialog(pid):
    p = db.get_project(pid)
    st.subheader(p["name"])
    st.caption(f'{art.kind_of(p)}' + (f' | {p["type"]}' if p["type"] else "") + f' | {p["status"]}')
    rows = db.project_rows(pid)
    st.dataframe(
        [{"الصنف": r["label"], "المطلوب": r["required"], "المصروف": r["issued"], "الهالك": r["waste"],
          "المستخدم فعليًا": r["used"], "الناقص": r["missing"]} for r in rows],
        use_container_width=True, hide_index=True,
    )
    if p["status"] != db.ACTIVE:
        if st.button("↩️ إعادة فتح المشروع", key="pj_reopen", use_container_width=True):
            db.set_project_status(pid, db.ACTIVE)
            flash("success", "اتفتح المشروع تاني")
        return
    b = st.columns(3)
    if b[0].button("✅ المشروع انتهى", key="pj_done", use_container_width=True):
        db.set_project_status(pid, db.DONE)
        flash("success", "اتنقل المشروع للمشاريع المنتهية")
    if b[1].button("➕ إضافة ألواح", key="pj_add", use_container_width=True):
        st.session_state["pmode"] = "add"
    if b[2].button("🗑️ إضافة هالك", key="pj_waste", use_container_width=True):
        st.session_state["pmode"] = "waste"
    mode = st.session_state.get("pmode")
    if mode == "add":
        items = db.list_items()
        it = st.selectbox("الصنف", items, key="pa_item",
                          format_func=lambda i: f'{i["label"]} (المتاح {i["balance"]})')
        q = st.number_input("عدد الألواح المضافة", min_value=0, step=1, key="pa_q")
        if st.button("موافق", type="primary", key="pa_ok"):
            try:
                db.add_boards_to_project(pid, it["id"], int(q))
            except ValueError as e:
                st.error(str(e))
                return
            flash("success", "اتسحبت الألواح من المخزن واتضافت للمشروع")
    elif mode == "waste":
        opts = [r for r in rows if r["issued"] - r["waste"] > 0]
        if not opts:
            st.info("مفيش ألواح اتصرفت للمشروع لسه.")
            return
        r = st.selectbox("نوع الهالك (من مواد المشروع بس)", opts, key="pw_item",
                         format_func=lambda r: f'{r["label"]} (ممكن {r["issued"] - r["waste"]})')
        q = st.number_input("عدد الهالك", min_value=0, step=1, key="pw_q")
        reason = st.text_input("السبب (اختياري)", key="pw_reason")
        if st.button("موافق", type="primary", key="pw_ok"):
            try:
                db.add_waste(pid, r["item_id"], int(q), reason)
            except ValueError as e:
                st.error(str(e))
                return
            flash("success", "اتسجل الهالك في المشروع وفي قسم الهالك")


# ═════════ نوافذ الإدخال: المبيعات والعملاء ═════════
@st.dialog("إضافة للفاتورة")
def add_line_dialog(item_id):
    it = db.get_item(item_id)
    cart = st.session_state.setdefault("cart", {})
    in_cart = cart.get(item_id, 0)
    st.subheader(it["label"])
    st.caption(f'السعر: {it["price"]:,.2f} جنيه | المتاح: {it["balance"]}' + (f" | في الفاتورة: {in_cart}" if in_cart else ""))
    qty = st.number_input("عدد الألواح", min_value=0, step=1, key="al_qty")
    if qty > 0:
        st.info(f"الإجمالي: **{money(qty * it['price'])}**")
    if st.button("✅ موافق", type="primary", use_container_width=True, key="al_ok"):
        if it["price"] <= 0:
            st.error("حدد سعر للصنف الأول من «تعديل الأسعار»")
        elif qty <= 0:
            st.error("اكتب عدد أكبر من صفر")
        elif qty + in_cart > it["balance"]:
            st.error(f'الرصيد المتاح {it["balance"]} بس')
        else:
            cart[item_id] = in_cart + int(qty)
            flash("success", "اتضاف للفاتورة. كمّل أصناف أو أصدر الفاتورة من فوق.")


@st.dialog("الفاتورة", width="large")
def invoice_dialog(inv_id):
    page = printing.invoice_html(db.get_invoice(inv_id), db.get_settings())
    print_view(page, f"invoice_{inv_id:05d}.html")


@st.dialog("بيانات العميل")
def customer_dialog(cu=None):
    name = st.text_input("الاسم", value=cu["name"] if cu else "", key="cd_name")
    phone = st.text_input("التليفون", value=cu["phone"] if cu else "", key="cd_phone")
    address = st.text_input("العنوان", value=cu["address"] if cu else "", key="cd_addr")
    notes = st.text_area("ملاحظات", value=cu["notes"] if cu else "", key="cd_notes")
    if st.button("💾 حفظ", type="primary", use_container_width=True, key="cd_ok"):
        try:
            if cu:
                db.update_customer(cu["id"], name, phone, address, notes)
            else:
                db.add_customer(name, phone, address, notes)
        except ValueError as e:
            st.error(str(e))
            return
        flash("success", "اتحفظ العميل")


@st.dialog("تسجيل دفعة")
def payment_dialog(cu):
    st.subheader(cu["name"])
    st.caption(f'الرصيد الحالي: {cu["balance"]:,.2f} جنيه')
    amount = st.number_input("المبلغ المدفوع (جنيه)", min_value=0.0, step=50.0, key="pm_amount")
    note = st.text_input("ملاحظة (اختياري)", key="pm_note")
    if st.button("✅ موافق", type="primary", use_container_width=True, key="pm_ok"):
        try:
            db.add_payment(cu["id"], amount, note, USER["username"])
        except ValueError as e:
            st.error(str(e))
            return
        flash("success", "اتسجلت الدفعة")


@st.dialog("كشف حساب", width="large")
def statement_dialog(cid):
    cu = db.get_customer(cid)
    print_view(printing.statement_html(cu, db.customer_statement(cid), db.get_settings()),
               f"statement_{cid}.html")


@st.dialog("جرد الشهر", width="large")
def month_print_dialog(mk):
    print_view(printing.month_html(fmt_month(mk), db.month_summary(mk), db.get_settings()), f"inventory_{mk}.html")


# ═════════ التبويبات ═════════
def render_stock():
    if st.button("➕ مربع جديد", type="primary", key="stk_new"):
        purchase_dialog(None)
    items = db.list_items()
    m = st.columns(3)
    m[0].metric("عدد الأصناف", len(items))
    m[1].metric("أصناف ناقصة", sum(1 for i in items if i["status"] != "متاح"))
    m[2].metric("إجمالي الألواح", sum(i["balance"] for i in items))
    if not items:
        st.info("لسه مفيش أصناف. دوس على «مربع جديد».")
    for col, it in grid(items):
        with col:
            if item_card(it, f"stk_{it['id']}", "➕ إضافة ألواح", stock_line(it)):
                purchase_dialog(it)


def render_buy():
    if st.button("➕ مربع جديد", type="primary", key="buy_new"):
        purchase_dialog(None)
    for col, it in grid(db.list_items()):
        with col:
            if item_card(it, f"buy_{it['id']}", "➕ زيادة الكمية", f'الرصيد: {it["balance"]}'):
                purchase_dialog(it)
    with st.expander("📋 سجل المشتريات"):
        st.dataframe(
            [{"التاريخ": p["date"], "الصنف": p["label"], "العدد": p["qty"],
              "السعر الإجمالي": round(p["total"], 2), "متوسط سعر اللوح": round(p["unit_price"], 2),
              "المورد": p["supplier"]} for p in db.list_purchases()],
            use_container_width=True, hide_index=True)


def render_projects():
    if st.button("➕ مشروع جديد", type="primary", key="pj_new"):
        new_project_dialog()
    sub_active, sub_done = st.tabs(["المشاريع الجارية", "المشاريع المنتهية"])
    for sub, status in ((sub_active, db.ACTIVE), (sub_done, db.DONE)):
        with sub:
            projects = db.list_projects(status)
            if not projects:
                st.info("مفيش مشاريع هنا.")
            for col, p in grid(projects):
                with col, st.container(border=True):
                    kind = art.kind_of(p)
                    st.markdown(
                        art.project_svg(kind)
                        + f'<div class="card-lbl">{esc(p["name"])}</div>'
                        + f'<div class="card-sub">{esc(kind)}' + (f' • {esc(p["type"])}' if p["type"] else "") + "</div>",
                        unsafe_allow_html=True)
                    if st.button("فتح المشروع", key=f"pj_{status}_{p['id']}", use_container_width=True):
                        st.session_state["pmode"] = None
                        project_dialog(p["id"])


def render_waste():
    sel = st.selectbox("الشهر", ["كل الشهور"] + db.months(), index=1, format_func=fmt_month, key="w_month")
    month = None if sel == "كل الشهور" else sel
    by_project = db.waste_by_project(month)
    m = st.columns(2)
    m[0].metric("إجمالي الهالك (لوح)", sum(r["qty"] for r in by_project))
    m[1].metric("خسارة الهالك", money(sum(r["loss"] for r in by_project)))
    st.subheader("أكتر المشاريع هالك")
    st.dataframe(
        [{"الترتيب": i + 1, "المشروع": r["project"], "الهالك (لوح)": r["qty"], "الخسارة": round(r["loss"])}
         for i, r in enumerate(by_project)],
        use_container_width=True, hide_index=True)
    st.subheader("الهالك حسب نوع الألواح")
    groups = db.waste_by_item(month)
    if not groups:
        st.info("مفيش هالك في الفترة دي.")
    for g in groups:
        with st.expander(f'{g["label"]} — {g["qty"]} لوح — خسارة {money(g["loss"])}'):
            st.dataframe(
                [{"المشروع": r["project"], "العدد": r["qty"], "السبب": r["reason"],
                  "التاريخ": r["date"], "الخسارة": round(r["loss"])} for r in g["rows"]],
                use_container_width=True, hide_index=True)


def cart_panel(by_id):
    """الفاتورة الحالية: الأصناف المضافة + العميل والخصم والدفع + زر الإصدار."""
    cart = st.session_state.setdefault("cart", {})
    settings = db.get_settings()
    with st.container(border=True):
        st.subheader("🧾 الفاتورة الحالية")
        lines = [(i, q) for i, q in cart.items() if i in by_id]
        if not lines:
            st.caption("دوس على «إضافة للفاتورة» تحت أي صنف.")
            return
        subtotal = sum(q * by_id[i]["price"] for i, q in lines)
        st.dataframe([{"الصنف": by_id[i]["label"], "العدد": q, "سعر اللوح": by_id[i]["price"],
                       "الإجمالي": q * by_id[i]["price"]} for i, q in lines],
                     use_container_width=True, hide_index=True)
        c = st.columns([3, 1, 1])
        rm = c[0].selectbox("حذف سطر", [None] + [i for i, _ in lines], key="cart_rm",
                            format_func=lambda i: "—" if i is None else by_id[i]["label"])
        if c[1].button("🗑️ حذف", key="cart_rm_btn") and rm is not None:
            cart.pop(rm)
            st.rerun()
        if c[2].button("تفريغ", key="cart_clear"):
            cart.clear()
            st.rerun()
        cu = st.selectbox("العميل", [None] + db.list_customers(), key="cart_cust",
                          format_func=lambda x: "عميل نقدي" if x is None else f'{x["name"]} {x["phone"]}'.strip())
        d = st.columns(3)
        discount = d[0].number_input("الخصم (جنيه)", min_value=0.0, step=10.0, key="cart_disc")
        tax = d[1].number_input("الضريبة %", min_value=0.0, value=float(settings["tax_percent"]), step=1.0, key="cart_tax")
        net = round(max(subtotal - discount, 0) * (1 + tax / 100), 2)
        full = d[2].checkbox("مدفوعة بالكامل", value=True, key="cart_full")
        paid = net
        if not full:
            paid = st.number_input("المبلغ المدفوع (جنيه)", min_value=0.0, step=50.0, key="cart_paid")
            if cu is None:
                st.warning("البيع الآجل لازم يكون لعميل مسجل.")
        notes = st.text_input("ملاحظات (اختياري)", key="cart_notes")
        st.markdown(f"الإجمالي: **{money(subtotal)}** | الصافي: **{money(net)}** | المتبقي: **{money(net - paid)}**")
        if st.button("✅ إصدار الفاتورة", type="primary", use_container_width=True, key="cart_ok"):
            try:
                inv_id = db.create_invoice(cu["id"] if cu else None, lines, discount, tax, paid, notes, USER["username"])
            except ValueError as e:
                st.error(str(e))
                return
            cart.clear()
            st.session_state["open_invoice"] = inv_id
            flash("success", f"اتصدرت الفاتورة رقم {inv_id:05d} واتسحبت الألواح من المخزن")


def sales_new():
    items = db.list_items()
    if USER["role"] == "admin":
        with st.expander("💰 تعديل الأسعار"):
            c = st.columns(2)
            with c[0].form("bump"):
                st.markdown("**تغيير كل الأسعار بنسبة**")
                pct = st.number_input("النسبة % (سالب = تخفيض)", value=0.0, step=1.0)
                if st.form_submit_button("تطبيق على الكل"):
                    try:
                        db.bump_prices(pct)
                    except ValueError as e:
                        st.error(str(e))
                    else:
                        flash("success", "اتغيرت الأسعار")
            if items:
                with c[1].form("one_price"):
                    st.markdown("**تحديد سعر صنف**")
                    it = st.selectbox("الصنف", items, format_func=lambda i: i["label"], key="price_item")
                    price = st.number_input("سعر اللوح", min_value=0.0, step=10.0)
                    if st.form_submit_button("حفظ السعر"):
                        db.set_price(it["id"], price)
                        flash("success", "اتحفظ السعر")
    cart_panel({i["id"]: i for i in items})
    for col, it in grid(items):
        with col:
            price = f'السعر: {it["price"]:,.0f} جنيه' if it["price"] > 0 else '<span class="bad">السعر مش محدد</span>'
            if item_card(it, f"sell_{it['id']}", "➕ إضافة للفاتورة", f'{price} | المتاح: {it["balance"]}'):
                add_line_dialog(it["id"])


def sales_invoices():
    sel = st.selectbox("الشهر", ["كل الشهور"] + db.months(), index=1, format_func=fmt_month, key="iv_month")
    invs = db.list_invoices(None if sel == "كل الشهور" else sel)
    st.dataframe(
        [{"رقم": f"{i['id']:05d}", "التاريخ": i["date"], "العميل": i["customer"] or "نقدي", "الصافي": i["net"],
          "المدفوع": i["paid"], "المتبقي": i["remaining"], "الحالة": i["status"]} for i in invs],
        use_container_width=True, hide_index=True)
    if not invs:
        return
    inv = st.selectbox("اختار فاتورة", invs, key="iv_pick",
                       format_func=lambda i: f"#{i['id']:05d} - {i['customer'] or 'نقدي'} - {i['net']:,.0f}")
    b = st.columns(2)
    if b[0].button("🖨️ عرض وطباعة", key="iv_view", use_container_width=True):
        invoice_dialog(inv["id"])
    if inv["status"] == db.INV_OK:
        sure = b[1].checkbox("أكيد عايز ألغي الفاتورة (الألواح هترجع المخزن)", key="iv_sure")
        if b[1].button("❌ إلغاء الفاتورة", key="iv_cancel", disabled=not sure, use_container_width=True):
            db.cancel_invoice(inv["id"], USER["username"])
            flash("success", "اتلغت الفاتورة ورجعت الألواح للمخزن")


def sales_transactions():
    sel = st.selectbox("الشهر", ["كل الشهور"] + db.months(), index=1, format_func=fmt_month, key="tx_month")
    sales = db.list_sales(None if sel == "كل الشهور" else sel)
    m = st.columns(2)
    m[0].metric("الألواح المباعة", sum(s["qty"] for s in sales))
    m[1].metric("إجمالي سطور البيع", money(sum(s["total"] for s in sales)))
    st.dataframe(
        [{"التاريخ": s["date"], "فاتورة": f"{s['invoice_id']:05d}" if s["invoice_id"] else "", "الصنف": s["label"],
          "العدد": s["qty"], "سعر اللوح وقت البيع": s["unit_price"], "الإجمالي": s["total"]} for s in sales],
        use_container_width=True, hide_index=True)


def render_sales():
    t_new, t_inv, t_tx = st.tabs(["فاتورة جديدة", "الفواتير", "المعاملات"])
    with t_new:
        sales_new()
    with t_inv:
        sales_invoices()
    with t_tx:
        sales_transactions()


def render_customers():
    c = st.columns([3, 1])
    q = c[0].text_input("بحث بالاسم أو التليفون", key="cu_q")
    if c[1].button("➕ عميل جديد", type="primary", key="cu_new", use_container_width=True):
        customer_dialog(None)
    customers = db.list_customers(q)
    st.dataframe(
        [{"الاسم": x["name"], "التليفون": x["phone"], "العنوان": x["address"],
          "الرصيد (المطلوب منه)": x["balance"]} for x in customers],
        use_container_width=True, hide_index=True)
    if not customers:
        return
    cu = st.selectbox("افتح حساب عميل", customers, key="cu_pick",
                      format_func=lambda x: f'{x["name"]} {x["phone"]}'.strip())
    st.metric("الرصيد الحالي", money(cu["balance"]))
    b = st.columns(3)
    if b[0].button("✏️ تعديل البيانات", key="cu_edit", use_container_width=True):
        customer_dialog(cu)
    if b[1].button("💵 تسجيل دفعة", key="cu_pay", use_container_width=True):
        payment_dialog(cu)
    if b[2].button("🖨️ كشف حساب", key="cu_stmt", use_container_width=True):
        statement_dialog(cu["id"])
    st.dataframe(
        [{"التاريخ": r["date"], "البيان": r["desc"], "مدين": r["debit"], "دائن": r["credit"],
          "الرصيد": r["balance"]} for r in db.customer_statement(cu["id"])],
        use_container_width=True, hide_index=True)


def show_month(mk):
    s = db.month_summary(mk)
    r1 = st.columns(3)
    r1[0].metric("إجمالي المبيعات", money(s["sales_total"]))
    r1[1].metric("الألواح المباعة", s["sales_qty"])
    r1[2].metric("خسائر الهالك", money(s["waste_loss"]))
    r2 = st.columns(3)
    r2[0].metric("ألواح الهالك", s["waste_qty"])
    r2[1].metric("إجمالي المشتريات", money(s["buy_total"]))
    r2[2].metric("رصيد المخزن آخر الشهر", s["end_stock"])
    if st.button("🖨️ طباعة جرد الشهر", key=f"invp_{mk}"):
        month_print_dialog(mk)


def render_inventory():
    all_months = db.months()
    st.subheader(f"الجرد الحالي — {fmt_month(all_months[0])}")
    show_month(all_months[0])
    if len(all_months) > 1:
        st.subheader("الجرد السابق")
        for mk in all_months[1:]:
            with st.expander(fmt_month(mk)):
                show_month(mk)


def render_admin():
    st.subheader("👥 المستخدمين")
    users = db.list_users()
    st.dataframe([{"المستخدم": u["username"], "الصلاحية": db.ROLES[u["role"]],
                   "شغال": "نعم" if u["active"] else "لا"} for u in users],
                 use_container_width=True, hide_index=True)
    st.caption("مدير: كل حاجة | أمين مخزن: المخزن والمشتريات والمشاريع والهالك | بائع: المبيعات والعملاء")
    with st.expander("➕ مستخدم جديد"):
        with st.form("new_user", clear_on_submit=True):
            u = st.text_input("اسم المستخدم")
            p = st.text_input("كلمة السر", type="password")
            role = st.selectbox("الصلاحية", list(db.ROLES), format_func=db.ROLES.get)
            if st.form_submit_button("إضافة"):
                try:
                    db.create_user(u, p, role)
                except ValueError as e:
                    st.error(str(e))
                else:
                    flash("success", "اتضاف المستخدم")
    with st.expander("✏️ تعديل مستخدم"):
        u = st.selectbox("المستخدم", users, format_func=lambda x: x["username"], key="ed_user")
        role = st.selectbox("الصلاحية", list(db.ROLES), index=list(db.ROLES).index(u["role"]),
                            format_func=db.ROLES.get, key=f"ed_role_{u['id']}")
        active = st.checkbox("شغال", value=bool(u["active"]), key=f"ed_active_{u['id']}")
        newpw = st.text_input("كلمة سر جديدة (سيبها فاضية لو مش عايز تغيرها)", type="password", key=f"ed_pw_{u['id']}")
        if st.button("💾 حفظ التعديل", key="ed_ok"):
            try:
                db.update_user(u["id"], role, active)
                if newpw:
                    db.reset_password(u["id"], newpw)
            except ValueError as e:
                st.error(str(e))
            else:
                flash("success", "اتحفظ التعديل")
    st.subheader("🏭 بيانات الورشة (بتظهر في الفواتير والطباعة)")
    cur = db.get_settings()
    with st.form("settings"):
        shop = st.text_input("اسم الورشة", value=cur["shop_name"])
        phone = st.text_input("التليفون", value=cur["phone"])
        address = st.text_input("العنوان", value=cur["address"])
        tax = st.number_input("نسبة الضريبة الافتراضية % (صفر = بدون ضريبة)", min_value=0.0, value=float(cur["tax_percent"]))
        if st.form_submit_button("حفظ"):
            db.set_settings({"shop_name": shop, "phone": phone, "address": address, "tax_percent": tax})
            flash("success", "اتحفظت البيانات")
    st.subheader("💾 نسخة احتياطية")
    st.caption("خد نسخة كل فترة واحتفظ بيها بره الجهاز.")
    if st.button("تجهيز نسخة احتياطية", key="bk_make"):
        st.session_state["backup"] = db.backup_bytes()
    if "backup" in st.session_state:
        st.download_button("⬇️ تحميل النسخة الاحتياطية", st.session_state["backup"],
                           file_name=f"workshop_backup_{db.now()[:10]}.db", key="bk_dl")


RENDER = {"المخزن": render_stock, "المشتريات": render_buy, "المشاريع": render_projects, "الهالك": render_waste,
          "المبيعات": render_sales, "العملاء": render_customers, "الجرد": render_inventory, "الإدارة": render_admin}

# ═════════ الصفحة ═════════
st.title("🪵 سيستم الورشة")
with st.sidebar:
    st.markdown(f'👤 **{esc(USER["username"])}** ({db.ROLES[USER["role"]]})')
    if st.button("تسجيل الخروج", key="logout"):
        st.session_state.clear()
        st.rerun()
if "flash" in st.session_state:
    kind, msg = st.session_state.pop("flash")
    getattr(st, kind)(msg)
if "open_invoice" in st.session_state:
    invoice_dialog(st.session_state.pop("open_invoice"))

names = db.ROLE_TABS[USER["role"]]
for tab, name in zip(st.tabs(names), names):
    with tab:
        RENDER[name]()
