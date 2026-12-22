# گزارش اعتبارسنجی محلی v0.1.0

محیط: Python 3.12.16 روی Linux. این گزارش فقط Backend شبیه‌سازی را پوشش می‌دهد.

- ۳۴ تست unittest پاس شد؛ شامل هشت واحد CLI در فرایندهای مستقل.
- اجرای هم‌زمان دو اتصال SQLite فقط یک پوزیشن ایجاد کرد و درخواست دوم رسید قبلی را دریافت کرد.
- تکرار درخواست پس از بازکردن مجدد DB، عدم Replay پاسخ نامعلوم، تعارض payload و منع تغییر تخصیص در حالت رزرو تست شدند.
- SL/TP در حالت cash/price/distance، جهت buy/sell، شبکهٔ قیمت، سقف ریسک و حجم تست شدند.
- رد معاملهٔ دوم Pair، پوزیشن باز Prop، نگهداری Review پس از قطع اجرا و نبود شواهد قطعی تست شدند.
- سناریوی README از ایجاد Terminal تا بستن Pair با ۲۱ پاسخ JSON و بدون خطا اجرا شد.
- نصب editable در venv و اجرای فرمان trade --version موفق بود.
- compileall و git diff --check بدون خطا بودند.

آزمون‌نشده: Python 3.11/3.13 (فقط در Matrix پیشنهادی CI)، GitHub Actions، Wine، MT5، Broker، معاملات Demo/Live و سرویس‌های VPS.

انتشار GitHub: ساخت نخستین فایل با اتصال GitHub خطای 403 Resource not accessible by integration داد. تلاش Git در محیط نیز به خطای زنجیرهٔ Certificate رسید؛ بررسی TLS غیرفعال نشد. هیچ Commit یا Branch روی GitHub ایجاد نشد.
