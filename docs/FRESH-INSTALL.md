# نصب کامل تک‌فرمانی Linux-MT5 v2.1.0

Shared Login 42 · Fresh interactive installs use one mt5-linux identity selected by the root-owned /etc/30na-mt5-linux marker. Existing hosts retain linux-mt5. Both verified live balances are required. VPS acceptance pending. The Login installer creates the marker before MT5 provisioning. Keep it through retries, upgrades and rollback. Never switch users on an existing deployment. Resume only with the same SHA.

Fresh account activation: owner rebuild of 146e498 reached 85% then TERMINAL_BUSY; PROP later verified/owned, PERSONAL inactive. Bounded retries for the two idempotent startup-policy flags on explicit lock rejection and status reads only; known-SHA final verification recovery extended. Fresh-install/reboot proof for this revision pending.

[Fresh final verification recovery](FRESH-FINAL-VERIFICATION.md) — Owner observed TERMINAL_BUSY at final verification of 82dd673 on 26 Dec 2026; both accounts subsequently authenticated and empty via the live observer. Verified-only recovery and bounded busy retry added. Owner verified recovery completion and post-reboot account readiness on 82dd673 (26 Dec 2026 UTC); observer auto-restarts PROP=2/PERSONAL=1. Remaining VPS gates pending.

[v2.2.0 software distribution](RELEASE-2.2.md) · VPS acceptance pending. Public main remains on v2.1.0. Use the tagged installer for this version.

برای نصب ۲٫۲ از [دستور نصب تگ](../README.md) استفاده کنید. دستور main و گزارش‌های زیر مربوط به نسخه‌های قبلی هستند.

[Mission 03 · owner VPS acceptance](VPS-ACCEPTANCE.md) — Pending host evidence. Candidate installer accepts verified registered MT5 modes 0–2. The audit adapter routes M1 and clock reads to the worker. Dashboard Positions & Orders uses authenticated host snapshots on demand. Coordinated deployment checks packaged web assets.

نسخه مرجع v1.0.0 روی `f63751e78f150879a6e5803e00bc8ba016f66a47` بدون تغییر می‌ماند. نسخه 2.0.0 مرجع مدیریت DEMO است. **A2-0026 — v2.0.0 Stable Core:** مرجع اجرایی نامزد `307f41b444d21fe5f189ccdb297b4179bd75e906` (develop/v1.0.1) با CI موفق Simulator contracts `51702064669` و اسناد `51702064741` اعتبارسنجی شد. مالک گزارش نصب کامل تک‌فرمانی روی Ubuntu خام و reboot تازه (boot `e95fc416-e4d4-47c2-b028-22e886eeb1cb`) را ارائه کرد: هر دو ناظر active، احراز هویت DEMO مستقل، `persistent_worker_live`، `stale=false`، `dry_run=true`، `trading_authorized=false`. آزمون audit قیمت `QUOTE_STALE` داد؛ وضعیت حساب جداگانه موفق بود. UTC/offset مستقل و اجرای سفارش هنوز تأیید نشده‌اند. نسخه 2.0.0 فقط شماره نسخه، ادغام launcher و مستندات این مبنا را تثبیت می‌کند؛ runtime معاملاتی تغییر نکرده است. شاهد VPS برای SHA نامزد است، نه نصب جداگانه SHA انتشار. Tag v1.0.0 بدون تغییر می‌ماند.

> نسخه 2.1.0 ابزار mt5 را ارائه می‌کند. ارتقای هماهنگ rc1 تا rc3، rollback از rc3 به rc2 و سلامت هر دو حساب پس از آن توسط مالک تأیید شده است. نسخه پایدار v2.1.0 منتشر شده و نصب‌کننده main همین نسخه را نصب می‌کند. مالک نصب خام و reboot همین SHA را در ۲۵ دسامبر ۲۰۲۶ تأیید کرد.

## نصب روی Ubuntu خام

Ubuntu 24.04 amd64، systemd فعال، دسترسی root، ترمینال SSH تعاملی و curl برای دریافت اولین اسکریپت لازم است. دستور واحد:

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/sina1991/linux-mt5/main/install.sh)
```

خود اسکریپت apt update، نصب وابستگی‌ها، دریافت revision پین‌شده و ادامه مراحل را انجام می‌دهد. Tag v2.1.0 در launcher این نسخه تعیین شده و پس از انتشار رسمی در main در دسترس است؛ کاربر نیازی به وارد کردن SHA ندارد. اگر curl از قبل وجود نداشته باشد، ابزار دریافت اولیه باید از طریق سیستم‌عامل فراهم شود؛ اسکریپت دانلودنشده نمی‌تواند خودش curl را نصب کند. اجرای `bash install.sh` داخل checkout همچنان نصب CLI کاربر است.

در ابتدای نصب و پیش از نصب سنگین وابستگی‌ها، رمز Linux با passwd و تأیید آن ثبت می‌شود. در صورت نبود ابزار اولیه، launcher فقط ابزارهای لازم برای خود bootstrap (Git، Python3، Nano و sudo) را با خروجی زنده نصب می‌کند. سپس فایل PROP و بعد PERSONAL در Nano باز می‌شوند:

```text
Name     : ""
Server   : ""
Login    : ""
Password : ""
```

اطلاعات را داخل نقل‌قول وارد کنید. برای ذخیره و خروج، Ctrl+X، سپس Y و Enter. تنها ورودی ناقص یا نامعتبر باعث بازشدن مجدد فرم همان نقش می‌شود. نقش از نام فایل تعیین می‌شود و Type پیش‌فرض Forex Hedged USD است. دو Login/Server نباید یکسان باشند.

فایل‌های Nano در پوشه موقت root-only زیر /run با mode 0600 هستند؛ هر رمز بلافاصله با systemd-creds رمزگذاری و فایل متنی حذف می‌شود. اطلاعات اولیه در آرگومان، log یا فایل دائمی plaintext قرار نمی‌گیرد. پس از دریافت هر دو فرم، stdin برای مراحل نصب بسته می‌شود تا هیچ پرسش دیرهنگام ظاهر نشود. انتخاب دو حساب و ثبت موجودی پس از احراز هویت زنده انجام می‌گیرد.

پیشرفت مرحله‌ای 0 تا 100 درصد است؛ اعداد نقاط مرحله‌ای‌اند، نه درصد زمان یا حجم کل نصب. پیشرفت واقعی دریافت Git و فایل‌های vendor، بررسی SHA256 و خروجی apt (شامل دو نسخه Wine) همزمان در ترمینال و log با mode 0600 در /var/log/linux-mt5-install.*.log ثبت می‌شوند. مراحل Wine/MT5، تنظیم حساب و بررسی نهایی خروجی تشخیصی خصوصی دارند؛ فقط عنوان مرحله و پیشرفت امن نمایش داده می‌شود. هیچ tee سراسری برای خروجی حساب یا ورودی Nano اجرا نمی‌شود. در خطا شماره مرحله و مسیر log نمایش و ثبت می‌شود. صفحه در پایان پاک نمی‌شود تا روند قابل مرور باشد. وضعیت اتصال، شماره و Balance واقعی هر حساب، نسخه Wine، وضعیت سرویس‌ها و Time Manager تنها پس از عبور از بررسی‌های نهایی چاپ می‌شوند. ورود SSH موجود و سیاست SSH تغییر نمی‌کنند؛ کلید عمومی root روی کاربر تازه کپی می‌شود، اگر مقصد از قبل وجود نداشته باشد.

WineHQ stable 11.0.0.0~noble-1، Python Windows 3.11.9، NumPy 1.26.4 و MetaTrader5 5.0.6231 استفاده می‌شوند. هش دو installer برابر بایت‌هایی است که در نصب دستی کاربر مشاهده شده بودند؛ این هش‌ها تأیید مستقل امضای سازنده نیستند. در صورت تغییر vendor bootstrapper نصب متوقف می‌شود. نصب MT5 با /auto روی Wine 9 بسته Ubuntu در prefix آزمایشی مستقل انجام می‌شود، سپس پس از کنترل چهار فایل اجرایی و توقف Wine آزمایشی، WineHQ 11 برای محیط اصلی Python و دو slot مستقل نصب می‌شود. این ترتیب بر اساس نصب دستی موفق مالک است؛ در تلاش بعدی، Wine به WINDOWS_OK رسید و نصب‌کننده MT5 کد 1 برگرداند؛ این کد به‌تنهایی تعیین نمی‌کند که فایل‌ها ساخته شده‌اند یا خیر. چهار فایل باید PE معتبر با معماری و محدوده بخش‌های صحیح باشند. کد 1 تنها با چهار فایل کامل و تأیید مجدد بعد از توقف prefix پذیرفته می‌شود. در صورت وجود فایل معتبر از تلاش نیمه‌تمام، استخراج تکرار نمی‌شود. نتیجه اتصال واقعی با آزمون‌های بعدی تأیید می‌شود. مرحله و کد خروج خطای نصب جداگانه گزارش می‌شوند. همه فرمان‌های Wine از HOME کاربر اختصاصی و محیط پاک اجرا می‌شوند، نه /root؛ پیش از نصب Windows Python فرمان readiness اجرا می‌شود. Xvfb فقط محلی است؛ VNC یا انتقال از VPS قبلی نیاز نیست. Wine daemon قبل از شروع ترمینال‌ها در سرویس مستقل warm می‌شود. START/STOP تحت قفل مشترک Wine انجام می‌شوند.

## تطبیق با نصب دستی موفق VPS

| مرحله دستی | مسیر اسکریپت اصلاح‌شده |
| --- | --- |
| Ubuntu 24.04 و runtime user | apt، کاربر اختصاصی، SSH key، linger و user bus |
| Wine 9 و MT5 /auto | فقط prefix آزمایشی مستقل، چهار فایل اجرایی و توقف Wine آزمایشی |
| ارتقا به WineHQ 11 | پس از استخراج برنامه، قبل از ساخت محیط عملیاتی |
| Python 3.11.9 و NumPy 1.26.4 / MT5 5.0.6231 | نسخه‌های پین‌شده، readiness ویندوز، import API |
| دو ترمینال portable و Xvfb | دو slot مستقل؛ بدون کپی login، بدون VNC |
| خطای libexec و credential | نصب adapter با والد 0755 و credential رمزگذاری‌شده root-only |
| شروع terminal و اتصال | محیط Wine گرم، مسیر کاربر درست، START helper مستقل و read-only status قبل از observer |
| نمایش Balance | فقط بعد از احراز هویت زنده حساب ثبت‌شده، با dry-run و trading authorization خاموش |
| Offset، Watchdog و reboot | 120 دقیقه اولیه، دو تایمر، intent پایدار؛ UTC و reboot نیازمند شاهد واقعی |
| خطای میانه نصب | نام مرحله و کد خروج؛ ادامه از marker مجاز، بدون حذف حساب یا ledger |

Python محیط عملیاتی روی Wine11 تازه نصب می‌شود، نه ارتقای prefix Python ساخته‌شده با Wine9؛ این تفاوت عمدی برای حذف مهاجرت DLL و runtime قدیمی است و نصب خام نامزد توسط مالک تأیید شد. ساعت، شبکه، حساب‌های موجود و سیاست معامله بدون مجوز تغییر نمی‌کنند.

## ادامه رسمی نصب نیمه‌تمام همین SHA

در نامزد جدید، پس از ثبت دو فرم خالی Nano، فقط سه فایل `initial.json` (metadata بدون رمز plaintext)، `1.cred` و `2.cred` در دایرکتوری root-only `/var/lib/linux-mt5-fresh/prepared` با mode 0700 و فایل‌های 0600 به‌صورت اتمیک منتشر می‌شوند. فرم‌های plaintext فقط موقت در /run هستند و حذف می‌شوند. در اجرای مجدد همان `--fresh <SHA>`، ورودی رمزگذاری‌شده بازیابی می‌شود و پرسش مجدد رمز لازم نیست.

- `runtime-ready`: پس از نصب runtime/adapter و بررسی غیرفعال بودن نویسنده‌ها؛ در ادامه همان SHA، نصب بسته‌ها و Wine و provision تکرار نمی‌شود و فایل‌ها، نسخه، سرویس و adapter مجدداً بررسی می‌شوند.
- `accounts-ready`: فقط پس از تکمیل ثبت دو حساب؛ در ادامه، binding اولیه و ciphertext ذخیره‌شده بدون تغییر بررسی و final verification اجرا می‌شود.
- اگر catalogue نیمه‌وارد شده ولی هیچ نقش یا ناظر فعالی وجود ندارد، فقط وارد کردن همان داده اولیه تکرار می‌شود. در صورت وجود نقش، `resume-initial` فقط رکوردها و ciphertext دقیقاً مطابق ورودی اولیه را می‌پذیرد.
- `complete`: فقط پس از final verification موفق؛ سپس staging رمزگذاری‌شده حذف می‌شود. میزبان تکمیل‌شده، SHA دیگر، checkpoint نامعتبر، یا account-book بدون checkpoint معتبر رد می‌شوند. این مسیر جایگزین ارتقای هماهنگ یا rollback نیست.

این resume محدود به اجرای همان SHA جدید است؛ میزبان 146e498 بازیابی‌شده به‌روزرسانی خودکار نمی‌شود. در صورت تغییر vendor hash، خطای دائمی بروکر، خرابی فضای دیسک یا state نامعتبر، نصب fail-closed متوقف می‌شود. قبل از marker runtime-ready مرحله پیشین ممکن است مجدداً بررسی/اجرا شود. این مسیر با fixture آفلاین آزموده می‌شود، اما نصب خام و قطع‌و‌ادامه واقعی روی VPS هنوز شاهد مستقل می‌خواهد.

## ادامه ثبت حساب‌ها پس از خطای اتصال

اگر نصب به مرحله accounts رسیده و دو رکورد اولیه در `mt5-account book list` موجودند، Wine و Python را دوباره نصب نکنید. روی نسخه اصلاح‌شده، فرمان `sudo mt5-account book resume-initial` بایت‌های رمزگذاری‌شده و binding هر دو شماره را پیشاپیش کنترل می‌کند، با نقش فعال و احرازشده بدون restart ادامه می‌دهد و نقش باقی‌مانده را ثبت می‌کند. این فرمان به دو رکورد اولیه محدود است؛ هیچ هویتی تغییر نمی‌کند، رمز جدید دریافت نمی‌شود و اجرای سفارش همچنان ممنوع است. فرمان به تنهایی جایگزین آزمون نهایی و reboot نیست.

در شروع اتصال، وجود پردازه managed به معنی وصل‌شدن بروکر نیست. حداکثر هشت status خواندنی با فاصله ۵ تا ۲۰ ثانیه و پنجره آغاز تلاش ۱۸۰ ثانیه مجازند؛ هر عملیات timeout مستقل systemd دارد. هویت نامنطبق، خطای صریح احراز رمز و نبود مجوز MASTER فوراً رد می‌شوند. فقط کدهای ثابت تشخیصی در خروجی ثبت می‌شوند. خطای محیط BRIDGE_CONFIG با تنظیم صریح LINUX_MT5_BRIDGE_CONFIG و LINUX_MT5_HOME در هر دو مسیر اجرای CLI رفع شده است.

## حساب‌های قابل انتخاب

`sudo mt5-account book list` فهرست شماره‌های ثبت‌شده را نمایش می‌دهد.

```bash
sudo mt5-account book add
sudo cat /etc/linux-mt5/account-book/account-1.txt
sudoedit /etc/linux-mt5/account-book/account-1.txt
sudo mt5-account book password 1
sudo mt5-account book select 1 prop
```

فایل هر شماره:

```text
Name     : Example
Type     : Forex Hedged USD
Server   : MetaQuotes-Demo
Login    : 12345678
Password : [encrypted]
Role     : Prop
```

Role می‌تواند Prop، Personal یا Reserve باشد. Password فیلد نمایشی است؛ رمز را در فایل ننویسید. رمز MASTER با prompt مخفی وارد و با کلید میزبان encrypt می‌شود، ciphertext و binding در پوشه secrets با مجوز root-only قرار می‌گیرند. تغییر Login/Server نیازمند رمز دوباره است. حساب Reserve تا زمان انتخاب در یکی از دو slot ذخیره‌شده اما تأییدنشده است. برای انتخاب Personal دستور `sudo mt5-account book select 2 personal` استفاده شود. انتخاب همان هویت در دو نقش رد می‌شود.

ثبت واقعی همراه با Balance فقط پس از تطبیق هویت حساب ثبت‌شده و دریافت status زنده اعلام می‌شود. تغییر هویت نقش فعال نیازمند تأیید توقف نویسندگان خارجی، خاموش بودن writerهای محلی، exposure صفر مستقل و ledger بدون تاریخچه سفارش است. تغییر چند فایل اتمیک نیست؛ در صورت وقفه قبل از تطبیق، فایل selection pending مانع ادامه کورکورانه می‌شود. اگر اتصال حساب جدید ناموفق بود، رمز یا همان مشخصات را اصلاح و همان شماره را انتخاب کنید. هیچ رسید نامعلوم یا account history پاک نمی‌شود.

## ترمیم محدود آزمون reboot ناموفق

روی میزبان آزمون قبلی A2-0023 که هر دو ترمینال پس از reboot با رسید معتبر همان boot و inventory خالی مانده‌اند، launcher main گزینه `--repair-boot` دارد. این مسیر ابتدا فایل‌های نصب‌شده قبلی، دو حساب DEMO، writerهای خاموش و دو رسید را کنترل می‌کند. فقط observerها و تایمرهای read-only موقتاً متوقف و adapter اصلاح می‌شود؛ سپس هر نقش از START helper با بودجه watchdog بازیابی می‌شود. هیچ receipt، تنظیم حساب، Credential، Wine، CLI یا marker اصلی overwrite نمی‌شود (صرفاً فایل‌های adapter جایگزین می‌شوند). در خطا ادامه متوقف می‌شود؛ اگر observer یا timer متوقف شده باشد، پیش از هر اقدام جدید وضعیت بررسی شود. این مسیر ادعای نصب یکپارچه SHA جدید نیست. این مسیر تاریخی است: reboot بعد از ترمیم و سپس نصب خام و reboot نامزد توسط مالک گزارش شدند.

## شاهد نصب خام و بازیابی v2.1.0 — ۲۵ دسامبر ۲۰۲۶

- نصب تک‌فرمانی روی VPS جدید: Installation PASS؛ marker نصب برابر `042c35494ca90f6589c9ea0465ab0731dc3f2a3f`، Wine 11.0 و CLI 2.1.0. هر دو حساب DEMO تأیید شده‌اند.
- Doctor در نشست SSH معمولی display=false نشان داد؛ پس از `eval "$(mt5-admin env)"`، display=true و runtime_ready=true. فیلد broker_verified در Doctor عمداً false است؛ شاهد broker از verify حساب می‌آید.
- پس از reboot اولیه، هر دو Terminal/Observer/Watchdog فعال و enabled بودند ولی snapshot و مالکیت هنوز تأیید نشده بود. سپس بدون دستور restart، دو verify متوالی موفق شد؛ connected=true، verified=true، stale=false، dry_run=true، trade_mode=0، terminal_ownership_verified=true. وضعیت کش‌شده و terminal status نیز هر دو نقش را تأیید کرد.
- NTP=yes، NTPSynchronized=yes؛ مستقل از آن CLOCK_EVIDENCE_MISSING باقی مانده و هیچ معامله‌ای مجاز نشده است. زمان دقیق آماده‌شدن از boot اندازه‌گیری نشده؛ این شاهد بازیابی واقعی است، نه آزمون همه شرایط خرابی.

## خروجی پایانی و تأیید reboot

نصب پس از دریافت حساب‌ها clear می‌کند، SHA، نسخه Wine/CLI، doctor، هش adapter، managed ownership، balance، exposure، observer/watchdog/terminal enablement و Time Manager را نشان می‌دهد. خطای quote stale به دلیل تعطیلی بازار دیگر مانع خواندن exposure نیست. گیت UTC و offset دستکاری نمی‌شود؛ مقدار اولیه 120 برای حساب تازه است، offset صریح سابق حفظ می‌شود. ریسک و اجرای سفارش عمداً فعال نمی‌شوند.

پس از PASS نصب، با مجوز کاربر یک reboot واقعی اجرا کرده و پس از اتصال مجدد:

```bash
sudo mt5-account status prop
sudo mt5-account status personal
sudo mt5-account exposure prop
sudo mt5-account exposure personal
sudo -iu linux-mt5 bash -c 'export PATH="$HOME/.local/bin:$PATH"; eval "$(mt5-admin env)"; mt5-admin doctor; trade --backend mt5 mt5 terminal status PROP; trade --backend mt5 mt5 terminal status PERSONAL'
```

با نشست SSH خود linux-mt5 تایمرها را نیز بررسی کنید. Watchdog فقط با رسید معتبر همان boot و intent مجاز از START helper استفاده می‌کند و محدودیت سه تلاش در 300 ثانیه را حفظ می‌کند. هر receipt نامعلوم نیازمند بررسی اپراتور است، نه reset خودکار.

اجرای دوباره همان SHA برای نصب ناقص/سالم فقط در مسیر fresh marker مجاز است. اصلاح A2-0021 همچنین اجازه ادامه نصب شکست‌خورده SHAهای پین‌شده a69964d و 824f666 را فقط پیش از ایجاد config، ledger و حساب‌ها می‌دهد؛ CLI تازه نصب و marker به SHA جدید منتقل می‌شود. prefix آزمایشی قبلی حفظ می‌شود. این مسیر هنوز روی VPS آزموده نشده است. برای نصب‌های قبلی بدون marker از Coordinated Deployment استفاده کنید. ارتقای موجود و rollback روی VPS در این مأموریت تأیید نشده‌اند. شاهد نصب خام و reboot نامزد در A2-0026 ثبت شده است؛ ارتقای VPS موجود و اجرای سفارش مستقل باقی می‌مانند.
