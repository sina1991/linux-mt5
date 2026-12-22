# مدیریت فرایندهای Terminal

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
