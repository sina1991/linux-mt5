# تکمیل بررسی نهایی نصب — 2.3.0a1

در ۲۶ دسامبر ۲۰۲۶، مالک روی Ubuntu 24.04 amd64 نامزد 82dd67362cc56fb79a9b0434dc3600b06a441a77 را نصب کرد. نصب پس از ثبت حساب‌ها و راه‌اندازی سرویس‌ها در خط ۲۵۴ به TERMINAL_BUSY برخورد کرد. هر دو ناظر، ترمینال و تایمر Watchdog فعال بودند. نمونه اولیه PROP ناموجود بود. در مشاهده مستقیم بعدی هر دو حساب با مالکیت معتبر، اتصال تازه، dry_run=true، trading_authorized=false، positions=0 و orders=0 تأیید شدند. مالک سپس تکمیل نصب و بازیابی پس از reboot را با موفقیت گزارش کرد؛ شواهد در ادامه ثبت شده‌اند.

اصلاح scripts/final_verify.sh در نصب‌های بعدی تنها خواندن‌های دارای پاسخ صریح TERMINAL_BUSY را با ۷ تلاش مجدد و فاصله ۱ تا ۷ ثانیه تکرار می‌کند. خطاهای دیگر و پاسخ نامعتبر قابل قبول نیستند. هیچ دستور ورود، توقف، راه‌اندازی یا تغییر حساب اضافه نشده است. برخورد موقت با قفل در مسیر عملیاتی همچنان همان رفتار پیشین را دارد.

## مسیر تاریخی بازیابی میزبان نیمه‌تمام (انجام شده؛ تکرار نشود)

فقط ابزار اصلاح‌شده را از checkout مورد تأیید جدید اجرا کنید. آن از فایل‌های نصب‌شده و آداپتور مرجع اصلی 82dd673 استفاده می‌کند و پیش از تأیید، SHA نصب، نبود نشانگر تکمیل/ارتقا، تطابق سورس و فرمان‌ها، غیرفعال بودن نویسنده‌ها، فعال و enabled بودن سرویس‌ها، هویت و مالکیت و تنظیمات محافظتی دو حساب و مشاهده تازه exposure را بررسی می‌کند. در صورت شکست، نشانگر complete ایجاد نخواهد شد.

```bash
bash scripts/final_verify.sh --recover
```

این فرمان فقط از checkout کامل و بازبینی‌شده اصلاح جدید توسط root روی میزبان مشاهده‌شده اجرا شود. گزارش خصوصی در /var/log/linux-mt5-final-verification.*.log است. از ارسال محتوای کامل گزارش خودداری کنید. پس از PASS، ابزار پذیرش و بررسی reboot را طبق VPS-ACCEPTANCE اجرا کنید. هیچ نصب خام یا بازنشانی Credential روی میزبان موجود انجام نشود. بررسی منابع پیش از نصب Login ضروری است؛ در اولین مشاهده RAM قابل استفاده 638 MiB و 115 MiB swap مصرف شده بود.


## شواهد پذیرش مالک — 2026-12-26 UTC

- نصب واقعی همچنان `82dd67362cc56fb79a9b0434dc3600b06a441a77`، نسخه 2.3.0a1 است. مالک ابزار اصلاحی `scripts/final_verify.sh --recover` از `79a6afb18ae6e8a9b5091c05aa850db189e7cbd2` را پس از تطبیق SHA256 اجرا کرد و خروجی `Final verification: PASS | 82dd67362cc56fb79a9b0434dc3600b06a441a77` و `Trading authorization: OFF` را دریافت کرد. این ارتقای کد نصب‌شده نیست.
- 20:35:43Z: boot_hash=d800b3ff403d8257، NTP همگام، هر دو account service فعال و enabled با NRestarts=0؛ هر دو حساب verified_live_managed، مالکیت معتبر، بدون پوزیشن و سفارش، distinct_verified_accounts=True.
- 20:38:25Z: boot_hash=08ce79f6e65918d4؛ reboot تأیید شد، سرویس‌ها هنوز در حال راه‌اندازی و NTP هنوز همگام نشده بود.
- 20:40:15Z: همان boot_hash جدید، هر دو account service فعال و enabled؛ NRestarts برای PROP=2 و PERSONAL=1. ترمینال‌ها و Wine active/exited، Xvfb active/running و هر دو Watchdog timer active/waiting. NTP همگام، هر دو حساب verified_live_managed با مالکیت معتبر، positions=0 و orders=0 و distinct_verified_accounts=True. این شواهد بازیابی خودکار است، نه بوت بدون retry؛ علت retryها هنوز بررسی نشده است.
- منابع در نمونه پس از reboot: RAM کل 1.9 GiB، مصرف 947 MiB، قابل استفاده 1.0 GiB، swap مصرف 268 KiB از 2 GiB؛ دیسک 16 GiB آزاد. MemoryCurrent سرویس PROP=107081728 و PERSONAL=91172864 بایت. CPUUsageNSec مقادیر تجمعی 2083213000 و 2983861000 است و benchmark CPU یا latency نیست.

**نتیجه محدود:** PASS تکمیل نصب بازیابی‌شده و بازگشت خودکار دو حساب پس از reboot، بر اساس خروجی مالک. هیچ سفارش واقعی یا تغییر مجوز توسط ایجنت انجام نشده است. CI/آزمون آفلاین جدا از شواهد VPS است. نصب خام اصلاح جدید بدون خطا، علت retryها، پایداری بلندمدت، latency و skew متصل، ساعت مستقل، CLI و همه صفحات داشبورد، HTTPS/Login مالک و عدم تداخل HPR هنوز در این میزبان اثبات نشده‌اند. برای نصب Login منابع بررسی شوند. نصب خام و اجرای دوباره recovery روی این میزبان تکمیل‌شده انجام نشود.


## نصب مجدد مالک — نامزد 146e498 (2026-12-27)

پس از Rebuild، نصب تا 85% پیش رفت. سه پاسخ MT5_CONNECT در مرحله حساب PROP ثبت شد و سپس پیام JSON با error=TERMINAL_BUSY و exit 2 مشاهده شد. سرویس PROP بعداً active/running و PERSONAL inactive بود. بررسی فقط‌خواندنی بعدی PROP: connected/verified/ownership=true، stale=false، dry_run=true و trading_authorized=false. این خطا در مرحله ثبت حساب‌هاست، نه gate نهایی نصب قبلی؛ نقطه دقیق تابع از لاگ محدود مشخص نیست. در کد، پس از شروع ناظر، autostart و recovery دو تنظیم idempotent هستند که پیش از تغییر تحت coordinated_lock قرار می‌گیرند و ممکن است TERMINAL_BUSY دریافت کنند. اصلاح جدید فقط این دو تنظیم را در صورت رد صریح قفل، با ۷ تلاش مجدد و فاصله ۱ تا ۷ ثانیه تکرار می‌کند. خواندن credential-backed status نیز TERMINAL_BUSY را در بودجه قبلی می‌پذیرد. هیچ start/stop، تغییر هویت، ارسال یا خروج سفارش، یا نتیجه نامشخص تکرار نمی‌شود.

میزبان 146e498 باید با مسیر موجود `mt5-account --machine book resume-initial` تحت بررسی مالک از دو رکورد رمزگذاری‌شده اولیه ادامه یابد؛ پس از موفقیت هر دو نقش، ابزار اصلاح‌شده final_verify با --recover فقط همین SHA نصب‌شده و SHA تاریخی 82dd673 را می‌پذیرد و قبل از ثبت complete تمام بررسی‌های اصلی را اجرا می‌کند. نسخه جدید هنوز نصب خام تأییدشده نیست. وضعیت بازیابی این تلاش تا دریافت شواهد جدید مالک ناتمام است.


### تکمیل بازیابی نامزد 146e498 توسط مالک

- بازیابی با مدیر حساب اصلاح‌شده از `0b1c8ebaff1c486536ccff2bef469b8d0e6952be` و `final_verify.sh --recover` موفق شد؛ نصب واقعی همچنان `146e49858f90c0a1f90ff5e36f2036c3a6748c83`، نسخه 2.3.0a1 است. هر دو balance معتبر نمایش داده شدند (شماره و موجودی حساب‌ها عمداً در مخزن ثبت نشده‌اند). Trading authorization OFF و CLOCK_EVIDENCE_MISSING در هر دو نقش باقی ماند.
- 2026-12-26 21:31:53Z: boot_hash=6877f6e5a8273b4e، NTP=yes و NTPSynchronized=yes؛ PROP active/enabled با NRestarts=1 و PERSONAL active/enabled با NRestarts=2. Wine و ترمینال‌ها active/exited؛ Xvfb active/running و Watchdog timers فعال. هر دو حساب verified_live_managed=True و distinct_verified_accounts=True، positions=0 و orders=0. POST-REBOOT ACCEPTANCE: PASS. این بازیابی موفق پس از بوت است، نه بوت بدون retry. علت restartها و همگام‌سازی مستقل ساعت هنوز نیازمند بررسی است.
- نتیجه: نصب بازیابی‌شده و بازگشت حساب‌ها پس از Reboot PASS. نصب خام بدون مداخله SHA اصلاحیه، Shared Login روی VPS بازسازی‌شده، داشبورد و سایر گیت‌های عملیاتی تأیید نشده‌اند.

## پذیرش نصب خام و Reboot نامزد 9a39757 — 2026-12-26 UTC

- مالک برای Ubuntu 24.04 amd64 گزارش کرد که نصب خام `9a39757cf0781b2b1cc4d07d6eb8a20afebaa8df` در اجرای اول به `Installation: PASS` رسید. نسخه 2.3.0a1 و Wine 11.0 گزارش شدند. هر دو حساب متصل بودند و موجودی معتبر نمایش داده شد. مجوز معامله OFF و گیت هر دو حساب `CLOCK_EVIDENCE_MISSING` بود.
- 22:16:02Z: هر دو حساب تأیید شده بودند، اما شمارش پوزیشن‌ها و سفارش‌ها در دسترس نبود. در 22:20:06Z بررسی مجدد روی boot_hash=5027a3e089074238 موفق شد. هر دو حساب متمایز و تأییدشده بودند و هر دو صفر پوزیشن و صفر سفارش داشتند. Reboot برای 22:21:11Z زمان‌بندی شد.
- 22:24:23Z: boot_hash=44b90253d4bb9457، NTP همگام، هر دو observer فعال و enabled. NRestarts برای PROP=1 و PERSONAL=3 بود. Wine، ترمینال‌ها، Xvfb و تایمرهای Watchdog فعال بودند. هر دو حساب متمایز با مالکیت و اتصال زنده تأیید شدند و هر دو صفر پوزیشن و صفر سفارش داشتند. `POST-REBOOT ACCEPTANCE: PASS`.
- نتیجهٔ این نامزد: نصب خام در اجرای اول و بازیابی خودکار پس از Reboot پذیرفته شدند. علت Restartهای بوت، آزمون وقفه و ادامهٔ همان SHA روی VPS، شواهد مستقل ساعت، Shared Login و داشبورد روی این VPS همچنان بازند. CI همان نامزد جداگانه موفق بود: Simulator contracts 52012207010 و Startup documentation generation 52012207013.
