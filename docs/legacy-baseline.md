# مرجع انتقال زیرساخت Two Sides Trades

مخزن مرجع: https://github.com/sina1991/trading-2sides

شاخهٔ مرجع موتور ماندگار: `feat/persistent-mt5-v040`

Commit ثابت: `b0eaf0228d95330513a1efb48c1dd5ec208d8881`

این Ref براساس بررسی قبلی کد انتخاب شده است؛ Commit در حال اجرای VPS احراز نشده است. AGENTS.md همین Commit هنگام ایجاد این مخزن خوانده شد. قوانینی که باید در انتقال حفظ شوند: Worker مختص هر Terminal، حساب Demo تأییدشده، رزرو عملیات پیش از ارسال، عدم تکرار ارسال بی‌پاسخ، تطبیق شناسهٔ پوزیشن و تاریخچه.

| جزء موجود | هدف انتقال | شرط قبل از انتقال |
|---|---|---|
| lab/persistent_mt5.py | Worker ماندگار واحد MT5 | آزمون pipe، lock، timeout و پایان فرایند |
| lab/mt5_worker.py | Bridge اجرای Windows Python | هویت حساب، Demo، Receipt و SL/TP |
| lab/account_dashboard.py | منطق Accounts و Terminal Assignment | جداکردن UI و تضمین تخصیص یکتا |
| lab/account_phase.py | Phase/Pair coordination | تطبیق رفتار خروج، رزرو و Restart |
| lab/broker.py و lab/engine.py | Broker state و Ledger | حفظ حالت unknown/review و شواهد اجرا |
| lab/phase_policy.py | قوانین نسخه‌دار Two Sides | جداسازی سیاست از Executor عمومی |

در v0.1 هیچ‌کدام از این فایل‌ها کپی یا بازنویسی نشده‌اند. قرارداد و Simulator جدید مسیر انتقال کنترل‌شده را آماده می‌کنند. استراتژی موجود، قواعد کامل فاز، نسبت حجم Personal، Guard واقعی و مدیریت سرویس‌های Wine هنوز منتقل نشده‌اند. هیچ سرویس قبلی تغییر نکرده است.

برای حفظ قابلیت عملیاتی باید تست‌های همان Ref روی Checkout مستقل اجرا شوند و نسخهٔ منتقل‌شده با آن مقایسه شود؛ تست‌های Simulator جایگزین این تست‌ها نیستند.
