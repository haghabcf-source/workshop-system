# 🪵 سيستم الورشة

نظام إدارة متكامل لورش الأخشاب والموبيليا: مخزن ألواح، مشاريع، فواتير، عملاء، وجرد شهري — كله بالعربي وواجهة RTL.

![شاشة المخزن](docs/shot-stock.png)

## بيعمل إيه؟

- **المخزن:** أصناف الألواح (أبلكاش، MDF، زان...) بالمقاس والسمك، رصيد كل صنف، وتنبيه للنواقص. كل لوح بيظهر برسمة SVG بتتولد حسب نوع الخشب.
- **المشتريات:** أي ألواح داخلة المخزن بتتسجل كشراء بسعر إجمالي، والنظام بيحسب متوسط تكلفة اللوح.
- **المشاريع:** مشروع جديد (مطبخ، غرفة نوم...) بيسحب مواده من المخزن فورًا وبيطلع النواقص، مع متابعة الهالك لكل مشروع.
- **المبيعات والفواتير:** فاتورة بتسحب من المخزن لحظيًا، خصم وضريبة ودفع كامل أو آجل، والبيع الآجل مسموح لعميل مسجل بس.
- **العملاء:** كشف حساب لكل عميل بالفواتير والدفعات والرصيد الجاري.
- **الجرد الشهري:** ملخص الشهر: مبيعات، مشتريات، هالك، وصافي.
- **الطباعة:** فاتورة وكشف حساب وجرد بصيغة HTML جاهزة للطباعة أو الحفظ PDF.
- **المستخدمين والصلاحيات:** مدير، أمين مخزن، وبائع — كل واحد شايف التبويبات بتاعته بس. كلمات السر متخزنة PBKDF2 مش نص صريح.
- **نسخة احتياطية:** تحميل قاعدة البيانات كلها بنفس واحدة.

## الشاشات

| المخزن | المشاريع | الفاتورة المطبوعة |
|---|---|---|
| ![المخزن](docs/shot-stock.png) | ![المشاريع](docs/shot-projects.png) | ![الفاتورة](docs/shot-invoice-print.png) |

## التقنيات

- Python + [Streamlit](https://streamlit.io) للواجهة (RTL كامل)
- SQLite لقاعدة البيانات (ملف واحد `workshop.db`)
- مفيش أي مكتبات تانية غير Streamlit

## التشغيل محليًا

```bash
pip install -r requirements.txt
streamlit run app.py
```

أول تشغيل هيطلب منك تعمل حساب المدير، وبعدها تقدر تضيف مستخدمين من تبويب «الإدارة».

## الديمو المباشر

النسخة المنشورة على Streamlit Community Cloud بتشتغل على ملفات مؤقتة، يعني **أي بيانات بتضيفها بترجع تتمسح مع كل إعادة تشغيل**. البيانات اللي فيها بيانات تجريبية للعرض بس.

حساب التجربة: المستخدم `demo` وكلمة السر `demo1234`

---

## Workshop Management System (English)

An Arabic, RTL-first management system for woodworking and furniture workshops, built with Python, Streamlit, and SQLite. It tracks board inventory with purchase-based average costing, projects that pull materials from stock and report shortages and waste, invoicing with discounts/tax and deferred payments for registered customers, customer statements, monthly summaries, print-ready HTML invoices, and role-based access (admin, storekeeper, salesperson) with PBKDF2-hashed passwords.

Run it locally:

```bash
pip install -r requirements.txt
streamlit run app.py
```

The live demo runs on an ephemeral filesystem, so data resets on every restart. Demo login: `demo` / `demo1234` (sample data only).
