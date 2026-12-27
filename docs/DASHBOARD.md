# داشبورد Linux-MT5

[013 Desktop — بررسی حساب واقعی، قرارداد و پذیرش](DASHBOARD-013.md)؛ نامزد مستقل، بدون تغییر مسیرهای قبلی یا موتور.

[نسخهٔ نامزد 27-15](DASHBOARD-27-15.md) از پوستهٔ مرجع مالک و Backend مشترک استفاده می‌کند.

[راهنمای موقت پروفایل‌های متصل 27-11](TEMP-27-11.md)

[قراردادها و پذیرش](DASHBOARD-27-13.md) · [ورود مشترک](SHARED-LOGIN.md) · [اجرای پروفایل](PROFILE-EXECUTION.md)

## Run (development checkout only)

As the existing linux-mt5 runtime user, in a readable develop/dashboard checkout:

```bash
PYTHONPATH=src python3 -m linux_mt5.dashboard --port 8765
```

From your workstation, use an existing authorized SSH account and local forwarding:

```bash
ssh -N -L 8765:127.0.0.1:8765 user@your-vps
```

Open the URL printed by the dashboard (including the private fragment token) in the workstation browser. Do not copy the token into public logs. Ctrl+C stops the preview. Each process generates a new token. The browser removes the fragment from its address bar and keeps the token in tab session storage; reload remains authenticated until a server restart. No firewall opening, reverse proxy, VNC or root execution required. Do not expose the port publicly. Browser and forwarded port must match.

## Default read-only API

- GET /api/status: cached observer account snapshots, balance/equity, freshness, terminal ownership, observer/watchdog states and clock evidence.
- GET /api/catalogue: account catalogue (no login/server/credential fields), model metadata and strategy capability. Existing helper permissions are unchanged; unavailable catalogues are explicitly labelled, not treated as empty.
- GET /api/risk: configured host risk percent and evaluation flag only, from the existing CLI service; no entry evaluation or permission.
- All JSON routes require the ephemeral Bearer token; static assets do not expose data. Responses use schema 2.2, no-store, same-origin CSP, strict host/origin checks. No mutating route in default mode. No credentials or live broker requests in default mode.
- Browser status polling every five seconds when visible, one outstanding request; shared server cache throttles repeated queries. Catalogue loaded manually. Cached snapshots can be stale; no unknown state becomes a verified state. No background query when dashboard is unused.

## تمرین بدون معامله

در Overview کنار Market Chart، «تمرین بدون معامله» را بزنید. نمودار کامل ۶۰ دقیقهٔ فرضی را می‌بینید. «پخش» از ابتدای نمودار کامل شروع می‌کند. نوار زمان را جابه‌جا کنید، «سیگنال بعدی» را بزنید یا روی همان کندل بین Spike و Immediate جابه‌جا شوید. برای مقایسه، کد 123456 و Immediate را انتخاب کنید و کندل سوم و پنجم را ببینید.

کد شش رقمی، نام روش، شمارهٔ کندل، نتیجهٔ مورد انتظار، نتیجهٔ دیده‌شده و نسخه را برای گزارش ایراد نگه دارید. مشخصات حساب لازم نیست. خروج از پنجره پخش را می‌بندد. برای بازسازی از همان نسخه و کد استفاده کنید.

مسیر احراز هویت‌شدهٔ `GET /api/chart/practice/{code}` دادهٔ ساختگی را در حافظه تولید می‌کند. زمان در یک جلسهٔ فرضی ثابت است. تابع اصلی `legacy_signals.generate` فقط کندل‌های بسته تا همان لحظه را دریافت می‌کند. جهت‌ها از طرح دوطرفه می‌آیند. اختلاف قیمت پس از سیگنال، سود یا زیان معامله نیست. این تمرین کنترل ریسک، اخبار، تأخیر، اسلیپیج یا اجرای بروکر را اعتبارسنجی نمی‌کند. تنظیمات حساب، پروفایل و روش عملیاتی تغییر نمی‌کنند. تمرین به اجرای مستقل قبلی فرمان توقف نمی‌دهد.

## موبایل 27-14

تا عرض ۷۶۷ پیکسل و در حالت افقی لمسی تا ۱۱۰۰ در ۶۰۰، منوی ☰ و نوار وضعیت بالای صفحه قرار دارند. از ⚙ برای تغییر تم و از ⋯ کنار Market Chart برای انتخاب حساب، Dual و تمرین استفاده کنید. ⛶ نمودار را به اندازهٔ صفحه گسترش می‌دهد. برای مقایسهٔ دو نمودار گوشی را افقی کنید.

بالای Overview فاز اجرای جاری یا فاز فعال ذخیره‌شده را می‌بینید. موجودی به حساب تخصیص‌یافته مربوط است. در نبود تخصیص، حساب تأییدشدهٔ میزبان با برچسب Host account نمایش داده می‌شود. سود و زیان مربوط به آخرین جفت بسته‌شدهٔ ثبت‌شده در اجرای فاز است. تعداد جفت‌ها فقط از تاریخچهٔ موجود می‌آید و سقف مجاز روزانه را نشان نمی‌دهد. انتخاب فاز در Planned Trades فقط نمای کاربر را عوض می‌کند. Simulator پیش‌بینی مقایسه‌ای برنامه است و از تمرین کندلی جداست.
