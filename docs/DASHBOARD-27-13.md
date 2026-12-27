# Linux-MT5 27-13

مبنای بررسی در ۲۷ دسامبر ۲۰۲۶

| مخزن | شاخه | HEAD مبنا |
|---|---|---|
| linux-mt5 | develop/dashboard | `cf75bf0b75a2d84be71e0dc2bca607b4bfe9a684` |
| linux-mt5 | develop/v2.3 | `d52ca2f8f621ae0e84ff4bc07aa059dc890ac093` |
| login | develop/linux-mt5 | `35e6fbff973f50d41dcd19e3163d48b05d0e5831` |

`previews/27-13/` حاوی اسلات آزمایشی است. ورودی‌های Yellow و Blue به دو سند مستقل با حالت حافظهٔ مجزا باز می‌شوند. حالت اولیهٔ Blue تم روشن Pearl Prism است. گزینه‌های تم مشترک‌اند و فاصلهٔ بازخوانی برای هر پروفایل کلید جدا دارد. نسخهٔ 27-07 از ZIP با همان بایت‌ها در مسیر مرجع قرار دارد. هیچ فایل اجرایی داشبورد فعال در این مرحله جایگزین نشده است.

## پذیرش قابلیت‌ها

وضعیت هر ردیف برای همان سطح شواهد نوشته شده است. PENDING نیازمند پیاده‌سازی یا پذیرش مالک است. BLOCKED یعنی قرارداد لازم در مسیر وب بررسی‌شده موجود نیست.

| قابلیت | قرارداد موجود | وضعیت | محدودیت و اقدام لازم |
|---|---|---|---|
| اسلات 27-13 و مرجع 27-07 | فایل‌های مستقل در Git و نصب‌کنندهٔ افزایشی Shared Login | PASS در بررسی محلی فایل و JavaScript، PENDING روی VPS | تأیید ورود و رد دسترسی، کارت Projects، بازکردن تم‌ها و بازگشت با سینا. |
| حساب داخلی و بروکر، Add/Create/Edit/Remove | `GET/POST /api/accounts`، `GET /api/catalogue`، helper ثابت catalogue-v2 | PENDING | حالت مدیریت مالک باید موجود باشد. فرم Add مسیر اعتبارنامهٔ helper و شناسهٔ واقعی را مصرف کند. کاتالوگ خواندنی اطلاعات ورود ندارد. |
| مانده، اتصال، وضعیت حساب | `GET /api/status` و projection موجود کاتالوگ | PENDING | مشاهدهٔ نقش‌ها مستقل است. دادهٔ stale یا verified=false نباید به‌عنوان اتصال تأییدشده نمایش یابد. ماندهٔ حساب داخلی و snapshot بروکر دو منبع متفاوت‌اند. |
| تخصیص، Clear، Lock و Unlock | `assign`، `clear`، `lock`، `unlock` در `/api/accounts` | PENDING | revision و محافظت slot و فاز از helper گرفته شود. تخصیص برنامه‌ریزی به‌خودی‌خود اتصال ترمینال نیست. |
| Start و Release دو ترمینال | `terminal-start`، `terminal-release` با `role` و `confirm_quiesced` | PENDING | Release واقعی توقف محافظت‌شده است و رکورد حساب را نگه می‌دارد. اتصال حساب تازه با drag-and-drop مطابق شبیه‌ساز در قرارداد این کنترل وجود ندارد. |
| Phase Allocation، شماره‌های Trade و دو نمای Planned Trades | `profile_plan`، `phase_policy`، slots، readiness و run از `/api/accounts` | PENDING | 101–105، 201–205 و 301–305 شناسه‌های نمایشی‌اند. وضعیت معامله از run و ledger خوانده شود. نمونه‌های روز، نتیجه و P&L نسخهٔ آزمایشی دادهٔ عملیاتی نیستند. |
| وضعیت و انتقال زنجیره | `phase-activate`، `chain-prepare`، `chain-bind`، `chain-transfer`، `chain-archive` | PENDING | revision برنامه و کاتالوگ رعایت شود. بستن و تسویه از گزارش واقعی و سیاست بک‌اند می‌آیند. مجوز و راه‌اندازی عملیات تابع قرارداد فعال مالک است. |
| خلاصهٔ مالی و Simulator مقایسه‌ای | `/api/monitor/history`، `/api/monitor/reports`، simulator موجود | PENDING | گزارش وب شامل نمونه‌های محدود ledger و journal است. دسترسی مستقیم به تاریخچهٔ کامل بروکر و مقایسه‌گر وب واقعی تأیید نشده است. شبیه‌سازی باید فقط در Simulator نمایش داده شود. |
| Market Chart Single/Dual | `GET /api/chart`، `GET /api/status` | PENDING | Single و Dual در رابط عملیاتی موجود کندل و وضعیت هر نقش را از پاسخ واقعی نشان می‌دهند. انتقال کامل چیدمان 27-13 باز است. پاسخ هر نقش حداکثر ۳۱ کندل بستهٔ XAUUSD M1 و timestamp دارد. فعلاً endpoint وب تیک لحظه‌ای تأیید نشده است. تازگی قیمت پس از بازگشایی بررسی شود. |
| Trading Sessions، زمان و Hold | `GET /api/status` و `GET /api/monitor/time`، clock/blocking_reason و readiness | PENDING | وضعیت ساعت و دلیل توقف خواندنی‌اند. تقویم خبری و ویرایش پنجره‌های زمان از API وب موجود تأیید نشده‌اند. رویدادهای نمونه حذف یا در Simulator محدود شوند. |
| Spike و Immediate | `GET /api/catalogue`، `management/strategies.py` | PENDING برای نمایش، BLOCKED برای ثبت پایدار | دو Strategy در کاتالوگ signal-only هستند. در allowlist وب عمل ثبت انتخاب وجود ندارد. پیش از اضافه‌کردن write، محل ذخیره، scope پروفایل و مصرف‌کنندهٔ آن در اجرای واقعی مشخص شود. محتوای Strategies آموزشی بماند. |
| Settings، تاریخچه، گزارش و سرویس‌ها | `/api/monitor/{history,reports,services,events,performance,time,exposure}` | PENDING | خواندن مسیرهای موجود و نمایش نبود دسترسی یا داده. تنظیمات مرورگر محلی‌اند. تغییر تنظیمات میزبان فقط با قرارداد و مجوز موجود. |
| Model | `GET /api/catalogue` و `deploy/accounts/model_book.py` | BLOCKED برای انتخاب کامل | projection خواندنی، فهرست مدل موجود و مالکیت تنظیمات بررسی شوند. مأموریت تخصصی باید مدل و نسخه، سازگاری Strategy و مرجع حساب و مصرف‌کنندهٔ انتخاب را مشخص کند. |
| Risk Manager | `GET /api/risk` و policy موجود risk | BLOCKED برای انتخاب کامل | endpoint وب درصد تنظیم‌شده و evaluation flag می‌دهد. مأموریت تخصصی باید دامنهٔ پارامترها، scope، مرجع تنظیمات و رفتار fail-closed را با سیاست موجود تعیین کند. |
| ظاهر Shared Login 27-06 | `gateway.py:render_portal` | PENDING | قالب Git فعلی ساده است. مرجع 27-06 در پیوست‌ها حاضر نبود و ظاهر پورتال فعال تأیید نشده است. |

## نصب و پذیرش اسلات آزمایشی

نصب‌کننده و دستور بازگشت در مخزن Login، `docs/MT5-PREVIEW-27-13.md` هستند. مسیر پس از نصب `https://x.30na.top/linux-mt5-preview-27-13/` است. این نصب به ارتقای Linux-MT5 و دسترسی ورود حساب MT5 نیاز ندارد. پذیرش اتصال عملیاتی در تحویل بعدی انجام می‌شود.
