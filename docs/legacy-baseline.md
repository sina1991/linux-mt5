# مرجع انتقال زیرساخت Two Sides Trades

مخزن مرجع: https://github.com/sina1991/trading-2sides

شاخهٔ مرجع موتور ماندگار: `feat/persistent-mt5-v040`

Commit ثابت: `b0eaf0228d95330513a1efb48c1dd5ec208d8881`

این Ref براساس بررسی قبلی کد انتخاب شده است؛ Commit در حال اجرای VPS احراز نشده است. AGENTS.md همین Commit هنگام ایجاد این مخزن خوانده شد. قوانینی که باید در انتقال حفظ شوند: Worker مختص هر Terminal، هویت حساب تأییدشده، رزرو عملیات پیش از ارسال، عدم تکرار ارسال بی‌پاسخ، تطبیق شناسهٔ پوزیشن و تاریخچه.

| جزء موجود | هدف انتقال | شرط قبل از انتقال |
|---|---|---|
| lab/persistent_mt5.py | Worker ماندگار واحد MT5 | آزمون pipe، lock، timeout و پایان فرایند |
| lab/mt5_worker.py | Bridge اجرای Windows Python | هویت حساب، Receipt و SL/TP |
| lab/account_dashboard.py | منطق Accounts و Terminal Assignment | جداکردن UI و تضمین تخصیص یکتا |
| lab/account_phase.py | Phase/Pair coordination | تطبیق رفتار خروج، رزرو و Restart |
| lab/broker.py و lab/engine.py | Broker state و Ledger | حفظ حالت unknown/review و شواهد اجرا |
| lab/phase_policy.py | قوانین نسخه‌دار Two Sides | جداسازی سیاست از Executor عمومی |

در v0.1 فایل‌ها منتقل نشده بودند. در v0.2 کد persistent_mt5.py و mt5_worker.py به bridge/transport.py و bridge/worker.py منتقل شده است. شرط Demo در account() و serve() طبق دستور کاربر حذف شده است. عملیات positions و فیلد اطلاعاتی trade_mode اضافه شده‌اند. import خطای transport به خطای محلی تغییر کرده است. قرارداد و Simulator جدید مسیر انتقال کنترل‌شده را آماده می‌کنند. استراتژی موجود، قواعد کامل فاز، نسبت حجم Personal، Guard واقعی و مدیریت سرویس‌های Wine هنوز منتقل نشده‌اند. هیچ سرویس قبلی تغییر نکرده است. در نسخهٔ 0.3 مسیر CLI ورود/خروج و Reconciliation نیز به Executor و BrokerRisk متصل است. نصب/راه‌اندازی Terminalها و آزمون حساب متصل هنوز انجام نشده است.

برای حفظ قابلیت عملیاتی باید تست‌های همان Ref روی Checkout مستقل اجرا شوند و نسخهٔ منتقل‌شده با آن مقایسه شود؛ تست‌های Simulator جایگزین این تست‌ها نیستند.

## انتقال محدود Strategy در نسخهٔ 0.10

مرجع همان Commit ثابت بالاست و تاریخچه یا Branch جدید جایگزین نشده است. parse/is_spike/build از lab/immediate.py، signal از lab/feeds.py و trading_session از lab/phase_policy.py منتقل شدند. نگاشت جهت با اجرای متدهای اصلی Direct.step و Direct.enter از lab/broker.py روی Harness بدون I/O تطبیق شد. چهار فایل خام مرجع و Blob SHA در tests/fixtures/legacy ثبت شده‌اند.

این تست تطبیقی فقط مرز سیگنال و جهت را تأیید می‌کند؛ جایگزین اجرای کامل Suite قدیمی، تأیید نسخهٔ VPS یا تست MT5 متصل نیست. HTTP client قدیمی، سیاست حجم/TP و state machine حساب/فاز هنوز منتقل نشده‌اند. جزئیات و تفاوت Phase 1 تک‌جفت در [گزارش انتقال سیگنال](legacy-signals.md) ثبت شده‌اند. محدودیت Demo از دستورهای قدیمی مرجع، طبق دستور صریح کاربر در محصول جدید اعمال نشده است.

## انتقال محاسبات Phase در نسخهٔ 0.11

lab/account_phase.py نیز با Blob SHA مرجع به Fixtureها اضافه شد. اندازه‌گذاری با متد اصلی AccountPhase.size_entry و TP/Guard با Direct.intent از همان Commit مقایسه شدند. این تطبیق، اتصال حساب، Settlement خودکار Broker یا State machine کامل Legacy را اثبات نمی‌کند. پروفایل‌های five-pairs و legacy-selected تفاوت سقف فاز ۱ را صریح می‌کنند؛ دفتر جدید فقط مشاهدات اعلام‌شدهٔ اپراتور را نگه می‌دارد.
