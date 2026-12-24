# مدیریت فرایندهای Terminal

**A2-0006:** [Terminal Desired State](TERMINAL-DESIRED-STATE.md) در شاخهٔ مستقل توسعه یافته؛ ادغام در توسعه انجام شد و استقرار مجاز نیست. وضعیت مطلوب و policy هر مسیر از ownership و وضعیت واقعی جداست. ExecStart/ExecStop به helperهای system manager ارجاع می‌دهند؛ START helper پس از readiness، START صریح managed را با --require-managed و --systemd-restart اجرا می‌کند و دیگر --autostart را به START صریح تحمیل نمی‌کند. STOP helper از --shutdown برای hold همان boot استفاده می‌کند. enablement systemd مستقل است؛ مهاجرت fail-closed و resume صریح لازم است. راهنمای جدید بر دستورهای تاریخی start/stop مقدم است.


**A2-0004 / 10.1.2-C:** کنترل PID گرم بدون enumeration کامل، احراز دوباره در نسل اتصال جدید، و حفظ receipt نامعلوم. تأیید CI و آزمون زنده A3 مستقل‌اند.

[مرحلهٔ 10.1.2-B — هماهنگی شروع ترمینال](STARTUP-COORDINATION.md): تحویل میانی A2-0003 روی fix/rc9-startup-coordination؛ تأیید CI و آزمون زنده A3 جداگانه لازم است. مرحله ۶ حفظ شده و ناقص است.

فرمان‌های این راهنما روی Backend MT5 و مسیرهای ثبت‌شدهٔ Terminal کار می‌کنند. فایل اجرایی و Windows Python باید از قبل نصب شده باشند. نصب خودکار فایل‌ها و تنظیم سرویس‌های VPS در این نسخه انجام نمی‌شود.

```bash
./trade --backend mt5 mt5 terminal register T01 --path 'C:\Accounts\Slot01\terminal64.exe'
./trade --backend mt5 mt5 terminal start T01
./trade --backend mt5 mt5 terminal status T01
./trade --backend mt5 mt5 terminal stop T01
./trade --backend mt5 mt5 terminal restart T01
```

فایل bridge-config و HOME مطابق راهنمای حساب‌ها مشخص می‌شوند. عملیات توسط Windows Python همان command و محیط WINEPREFIX اجرا می‌شوند. start از /portable استفاده می‌کند و اطلاعات حساب یا رمز را در آرگومان فرایند نمی‌گذارد. برای start/status خود کتابخانهٔ MetaTrader5 بارگذاری نمی‌شود. بررسی Exposure حساب یا Terminal به آن کتابخانه نیاز دارد.

## وضعیت و مالکیت

status فرایند را از Windows API پیدا می‌کند و PID، زمان ایجاد و مسیر executable را گزارش می‌کند. managed=true یعنی هویت فعلی با سابقهٔ ثبت‌شدهٔ همین HOME و runtime تطبیق دارد. running فقط زنده‌بودن فرایند را نشان می‌دهد. اتصال Broker با account verify جداگانه بررسی می‌شود.

شروع دوبارهٔ یک Terminal در حال اجرا پنجرهٔ دیگری نمی‌سازد. اگر پنجره قبلاً توسط کاربر یا فراخوانی initialize کتابخانهٔ MT5 باز شده باشد، managed=false گزارش می‌شود. برای قرار دادن همان فرایند مشاهده‌شده تحت مدیریت، فرمان صریح adopt اجرا می‌شود.

```bash
./trade --backend mt5 mt5 terminal adopt T01
```

adopt فقط در حضور یک فرایند با مسیر دقیق ثبت‌شده انجام می‌شود و سفارش یا درخواست ورود به حساب ارسال نمی‌کند. چند فرایند منطبق به‌عنوان وضعیت ambiguous گزارش می‌شوند. انتخاب خودکار یکی از چند فرایند انجام نمی‌شود. تغییر زمان ایجاد حتی با PID یکسان، فرایند دیگری محسوب می‌شود.

## رفتار توقف و Restart

پیش‌فرض stop/restart برای Terminal تخصیص‌یافته، نبود درخواست نامشخص محلی و نبود پوزیشن/Pending order را در حساب بررسی می‌کند. برای Terminal بدون تخصیص، Exposure نشست موجود همان Terminal با کتابخانهٔ MT5 خوانده می‌شود و اطلاعات ورود جدید ارسال نمی‌شود. اگر بررسی موفق نباشد، توقف پیش‌فرض انجام نمی‌شود.

توقف معمول با WM_CLOSE شروع می‌شود و تا ۵ ثانیه منتظر خروج می‌ماند. اگر فرایند باقی بماند، stop_pending و کد خروج ۳ برگردانده می‌شود. restart فقط پس از تأیید خروج شروع تازه انجام می‌دهد.

```bash
./trade --backend mt5 mt5 terminal stop T01 --force
```

force پس از تلاش برای بستن معمول، پایان اجباری همان Handle فرایندِ دارای هویت تأییدشده را درخواست می‌کند. فرایندهای متعلق به مسیر دیگر یا زمان ایجاد دیگر هدف قرار نمی‌گیرند. این گزینه جایگزین adopt برای فرایند مدیریت‌نشده نیست.

اگر اپراتور بخواهد بررسی Exposure راه دور را آگاهانه کنار بگذارد، گزینهٔ مستقل زیر وجود دارد.

```bash
./trade --backend mt5 mt5 terminal stop T01 --skip-exposure-check
```

این گزینه پوزیشن‌ها را نمی‌بندد و وضعیت Broker را تغییر نمی‌دهد. وجود درخواست اجرایی نامشخص در Ledger محلی همچنان مانع توقف است. هیچ‌یک از فرمان‌های چرخهٔ Terminal دستور بستن معامله صادر نمی‌کند. بستن برنامه می‌تواند پایش و منطق سمت Terminal را متوقف کند، در حالی که پوزیشن در Broker باقی می‌ماند.

## نتیجهٔ نامشخص

عملیات شروع پیش از ارسال ثبت می‌شود. اگر پاسخ شروع گم شود، سیستم شروع تازه را خودکار تکرار نمی‌کند. ابتدا status خوانده می‌شود. اگر فرایند منطبق دیده شود، adopt صریح مالکیت را ثبت می‌کند. اگر فهرست فرایندها خالی باشد، اپراتور می‌تواند فقط وضعیت مالکیت را reset کند و سپس start تازه بفرستد.

```bash
./trade --backend mt5 mt5 terminal status T01
./trade --backend mt5 mt5 terminal reset T01
```

reset در حضور فرایند زنده رد می‌شود و Ledger معاملات را پاک نمی‌کند. Timeout توقف نیز به‌عنوان خروج تأییدشده گزارش نمی‌شود. هدف‌گیری فرایند از PID لینوکسی Wine، pkill یا wineserver -k استفاده نمی‌کند.

## محدودهٔ تست

تست‌های Linux از مدل فرایند و Broker ساختگی استفاده می‌کنند. Windows CI روی executable اختصاصیِ آزمایشی APIهای واقعی فرایند را بررسی می‌کند. سازگاری اجرایی با نصب واقعی MT5، نسخهٔ Wine، محیط نمایش و تنظیمات VPS کاربر هنوز بررسی نشده است. توسعهٔ این قابلیت هیچ پنجرهٔ MT5 یا حساب متعلق به کاربر را اجرا یا متوقف نکرده است.

پیاده‌سازی از QueryFullProcessImageNameW، GetProcessTimes، Toolhelp process snapshot، WM_CLOSE و در حالت force از TerminateProcess و WaitForSingleObject استفاده می‌کند. مشخصات API در مستندات رسمی Microsoft موجود است.

- https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getprocesstimes
- https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-terminateprocess
- https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-queryfullprocessimagenamew


Monitor از نسخهٔ 0.6 قصد توقف/شروع ثبت‌شده را زیر قفل Executor می‌خواند. فرایندی که با stop بسته شده با polling خودکار دوباره باز نمی‌شود. نتیجهٔ نامشخصِ شروع نیز ابتدا به اقدام صریح اپراتور نیاز دارد. start صریح حتی در حضور پنجرهٔ مدیریت‌نشدهٔ موجود، قصد ادامهٔ کار را ثبت می‌کند و فرایند تازه نمی‌سازد. مالکیت همچنان با adopt صریح مشخص می‌شود.

## مرحلهٔ ۴ — ناظر مستقل فرایند برای هر ترمینال

از محیط همان کاربر و نصب استفاده کنید. اگر terminal با رشتهٔ WINEPREFIX یا تنظیمات متفاوت اجرا شده باشد، مالکیت معتبر نیست. فرمان بدون --recover فقط فهرست پردازه‌های Windows را بررسی می‌کند. در وضعیت healthy مالکیت با مسیر، PID و زمان ایجاد تأیید شده است. این آزمون اتصال حساب، قیمت یا اجرای سفارش را تأیید نمی‌کند.

```bash
clear
export PATH="$HOME/.local/bin:$PATH"
eval "$(mt5-admin env)"
trade --backend mt5 mt5 terminal watchdog PROP
trade --backend mt5 mt5 terminal watchdog PERSONAL
```

کد خروج صفر برای healthy، recovered و manual_stop است. کد ۳ برای missing، unmanaged، review و rate_limited است. کد ۲ نشان‌دهندهٔ خطا مانند قفل مشغول است. در حالت busy درخواست دیگری را قطع نکنید. اگر آخرین اقدام start پاسخ قطعی ندارد، پیش از هر تصمیم فهرست فرایندها را بازبینی کنید. هیچ adopt، reset یا force خودکاری وجود ندارد.

### راه‌اندازی اختیاری

پیش‌فرض هر دو تایمر خاموش است. فقط پس از تطبیق نسخهٔ نصب‌شده، تأیید نبود EA یا اجرای خودکار ناخواسته و مجوز راه‌اندازی ترمینال روی میزبان دمو اقدام کنید. شروع MT5 می‌تواند نشست قبلی ترمینال را بازیابی کند. بستن پنجرهٔ گرافیکی با خرابی قابل تفکیک نیست. برای توقف دستی حتماً تایمر همان نقش و سپس ناظرهای متصل را متوقف کنید و از فرمان terminal stop استفاده کنید. پیش از اتکا به توقف، نسخهٔ ناظر حساب نصب‌شده را نیز بررسی کنید. به‌روزرسانی CLI به تنهایی آداپتور خارج از مخزن را تغییر نمی‌دهد.

mt5-admin units فایل‌های مدیریت‌شدهٔ کاربر را به‌روز می‌کند. هیچ تایمری را فعال نمی‌کند. از unitهای موجود پیش از جایگزینی نسخهٔ پشتیبان تهیه کنید. نصب با نمایشگر :97 و مسیرهای پیش‌فرض سازگار است. Requisite به فعال بودن سرویس ترمینال همان نقش و Xvfb نیاز دارد. OnActiveSec و OnUnitInactiveSec هر دو ۳۰ ثانیه هستند. مثال فعال‌سازی فقط برای PROP است. برای PERSONAL مسیر مستقل دارد.

```bash
clear
mt5-admin units
systemctl --user is-active linux-mt5-xvfb.service linux-mt5-terminal@PROP.service
```

فقط پس از احراز هر دو وضعیت و مجوز فعال‌سازی، در پنجرهٔ نگهداری اجرا کنید.

```bash
clear
systemctl --user enable --now linux-mt5-watchdog@PROP.timer
systemctl --user list-timers linux-mt5-watchdog@PROP.timer
journalctl --user -u linux-mt5-watchdog@PROP.service -n 15 --no-pager
```

برای توقف دوره‌ای پیش از بازگشت CLI، برای هر نقش فعال اجرا کنید. خاموش کردن تایمر عملیات از قبل شروع‌شده را لغو نمی‌کند. تا پایان سرویس صبر کنید.

```bash
clear
systemctl --user disable --now linux-mt5-watchdog@PROP.timer
systemctl --user status linux-mt5-watchdog@PROP.service --no-pager
```

### مسیر تصمیم

check_terminal قفل executor و مسیر را بدون انتظار می‌گیرد. فقط در نبود قطعی فرایند با سابقهٔ running معتبر و گزینهٔ --recover، ناظر پس از ثبت تلاش در states با کلید watchdog و مسیر نرمال‌شده، start_locked را اجرا می‌کند. این مسیر دو بار موجودی را کنترل می‌کند. حد هر مسیر سه تلاش در ۳۰۰ ثانیه و حداقل فاصلهٔ ۳۰ ثانیه است. خطای ساعت رو به عقب می‌تواند زمان انتظار را بیشتر کند. بودجه فقط مربوط به این ناظر است. رویدادهای terminal.recovery_attempt و terminal.recovered در دفتر محلی باقی می‌مانند. حساب‌ها و وضعیت سفارش‌ها تغییر نمی‌کنند. قفل مشترک ممکن است باعث TERMINAL_BUSY شود. پیش از استفاده در محیط حساس، تداخل زمانی را روی میزبان آزمایشی اندازه‌گیری کنید.


## A2-0014 — مالکیت cgroup و restart هم‌boot

START helperهای PROP و PERSONAL از Type=notify همراه ExitType=cgroup استفاده می‌کنند. helper پس از اجرای START صریح، خروجی managed lifecycle و سپس terminal status مستقل را بررسی می‌کند؛ فقط وقتی دقیقاً یک Process با status=running، managed=true و lifecycle_status=running_managed دیده شد، READY=1 می‌فرستد و خارج می‌شود. با ExitType=cgroup، خروج helper باعث پایان Unit نمی‌شود: Unit تا وقتی child در cgroup همان نقش وجود دارد active می‌ماند. KillMode=control-group حفظ شده است؛ ExecStartPre با start_preflight.py بررسی می‌کند START Unit قبلی inactive باشد؛ بنابراین شکست STOP به‌علت exposure یا خطای cgroup نمی‌تواند با start مجددِ Unit فعال به موفقیت کاذب تبدیل شود. ExecStartPost با start_preflight.py منتظر می‌ماند تا START Unit در وضعیت active و MainPID=0 باشد؛ یعنی helper واقعاً خارج شده اما cgroup به‌علت child زنده هنوز active است. STOP ابتدا lifecycle و exposure را از مسیر CLI بررسی می‌کند و سپس فقط START Unit همان نقش را متوقف می‌کند. هر دو لایهٔ user/system از KillMode=control-group استفاده می‌کنند؛ هیچ KillMode=process، KillMode=none یا cleanup سراسری برای فرار از مالکیت cgroup استفاده نمی‌شود.

این رفتار به systemd نسخهٔ 250 یا بالاتر نیاز دارد. NotifyAccess=main فقط اجازهٔ READY به process اصلی helper می‌دهد. Polkit برای start فقط چهار Unit ثابت START/STOP و برای stop فقط دو START Unit همان نقش را مجاز می‌کند؛ هیچ اجازهٔ عمومی مدیریت Unit اضافه نشده است.

در Restart هم‌boot، STOP با action=shutdown یک hold موقت همان boot ثبت می‌کند. START بعدی به‌صورت صریح managed اجرا می‌شود، hold موقت را از مسیر resume پاک می‌کند و تا تأیید Process identity موفق محسوب نمی‌شود. نتیجهٔ skipped یا هر پاسخ غیر-managed خطاست، نه موفقیت. اگر receipt نشان دهد آخرین تصمیم اپراتور persistent stop بوده (phase=stopped, action=stop, desired_running=false)، START/Restart خودکار رد می‌شود؛ برای تغییر آن ابتدا باید از مسیر کنترل‌شدهٔ ownership reset استفاده شود. Exposure و unresolved operation checks در مسیر CLI دور زده نمی‌شوند.

آزمون Linux واقعی cgroup در tests/test_systemd_cgroup_ownership.py روی میزبان دارای systemd و دسترسی root اجرا می‌شود؛ در runner فاقد systemd مناسب، فقط همان آزمون با دلیل مشخص skip می‌شود. آزمون ثابت می‌کند child پس از خروج helper زنده می‌ماند و با توقف همان Unit از cgroup خارج می‌شود.
