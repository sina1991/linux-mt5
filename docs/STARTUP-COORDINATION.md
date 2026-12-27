# Stage 10.1.2-B/C — هماهنگی شروع ترمینال

**A2-0007:** بودجه Watchdog با monotonic همان Boot ثبت می‌شود؛ بودجه قدیمی/بوت قبلی محافظه‌کارانه در پنجره جدید حفظ می‌شود. تغییر زمان wall مجوز recovery بیشتر نمی‌دهد.

**A2-0007:** [Time Manager](TIME-MANAGER.md) روی شاخهٔ مستقل؛ ورود جدید نیازمند UTC evidence و offset validation تازه است. شواهد عملی A3 و مجوز ادغام/استقرار هنوز بازند.
**A2-0006:** [Terminal Desired State](TERMINAL-DESIRED-STATE.md) در شاخهٔ مستقل توسعه یافته؛ ادغام در توسعه انجام شد و استقرار مجاز نیست. وضعیت مطلوب و policy هر مسیر از ownership و وضعیت واقعی جداست. ExecStart از `--autostart` و ExecStop از `--shutdown` استفاده می‌کند. enablement systemd مستقل است؛ مهاجرت fail-closed و resume صریح لازم است. راهنمای جدید بر دستورهای تاریخی start/stop مقدم است.


**A2-0005 / 10.1.2-D — وضعیت مصوب A1:** توسعهٔ Startup Coordination با Fast-forward به `feat/rc9-2-project-standard` پذیرفته شد (مبنای تاییدشده: `b041d7c464e3ad166a042a2fa73d9bbca1742ca5`). اعتبارسنجی آفلاین در [CI استاندارد 51423901587](https://github.com/sina1991/linux-mt5/actions/runs/51423901587) و [تولید مستندات 51423901478](https://github.com/sina1991/linux-mt5/actions/runs/51423901478) موفق بود: 407 آزمون در هر نسخه Python 3.11–3.13، شامل 22 تست Startup و اجرای مجموعهٔ 43 تست آداپتور. تأیید زنده VPS توسط A3 هنوز باز است و استقرار مجاز نیست. Stage 6 شبیه‌سازی ناقص و متوقف است؛ Clock Health صرفاً برنامه‌ریزی شده و آغاز توسعهٔ آن یا ادامهٔ Stage 6 نیازمند مأموریت جداگانه است. این وضعیت بر یادداشت‌های تاریخی مراحل B/C مقدم است.

SHA بالا مرجع کد مصوب A1 است، نه مجوز اجرا روی VPS. نسخهٔ نهایی توسعه پس از ثبت مستندات و CI همان SHA باید در گزارش تحویل ثبت و برای A3 pin شود. محدودیت attach-only، رفتار stop در reboot و سنجش Wine همچنان بازند.


A2-0003 ادامه A2-0002 است. شاخه fix/rc9-startup-coordination از 152f7a3016b126b7777f05cec58fc46b12cfcced، فرزند 3107e6cfb629b66d14f0aee3c83a647f420db0d4، آغاز شد. مرحله ۶ محفوظ است. این تحویل میانی مجوز merge یا استقرار نیست.


در شروع سرد، Worker فرایند اولیه را پیش از اجرا به یک Windows Job اختصاصی
همان درخواست وصل می‌کند. رسید تنها وقتی ثبت می‌شود که یک فرایند یکتای عضو همان
Job با هویت یکسان شش ثانیه پایدار بماند. فرایندهای از پیش موجود، خارج از Job یا
ابهامِ ادامه‌دار تا پایان مهلت ۱۶ ثانیه‌ای، مسیر بازبینی را فعال می‌کنند. این
بررسی در مسیر شروع است و روی درخواست‌های گرم ناظر اجرا نمی‌شود.
اگر محیط اجرا نتواند فرایند را به Job وصل کند، فقط هویت فرایند اولیه که از
handle ایجاد خوانده شده است واجد شرایط است.
پذیرش Wine و بازیابی هر دو نقش پس از Reboot روی VPS جداگانه انجام می‌شود.

## سیاست و محدودیت
Lifecycle Controller تنها مسیر ایجاد صریح فرایند است. ObserverBridge و account watch از managed_attachment و ready_terminal استفاده می‌کنند؛ هیچ رسید، رسید قدیمی، UID یا runtime متفاوت، توقف دستی، هویت نامعلوم و چند فرایند مجوز initialize نمی‌دهند. boot_id، runtime_uid، fingerprint، PID، Creation time و مسیر دقیق بررسی می‌شوند. هر دو قفل executor و terminal در همان Bridge نگه داشته می‌شوند؛ RLock و held-key مانع flock دوباره هستند. ناظر فقط terminal_status و عملیات مشاهده را مجاز می‌داند. بین تلاش‌ها قفل آزاد است. ناظر پایدار پس از اولین مشاهده موفق بدون انتظار طولانی روی readiness کار می‌کند؛ polling دسته‌ای نیز بدون انتظار است. retry پس از ارسال ممنوع است. هیچ lock سراسری وجود ندارد.

در هر دو manager مسیر HOME، config، WINEPREFIX و UID باید برابر باشد. After بین managerها تضمین نیست. LINUX_MT5_STARTUP_WAIT برای terminal/watchdog برابر 30 و برای observer برابر 45 ثانیه است. LINUX_MT5_LOCK_BACKOFF_INITIAL_MS=20 و LINUX_MT5_LOCK_BACKOFF_MAX_MS=250 قابل override هستند. TimeoutStartSec=180 برای هر دو نوع سرویس؛ انتظار display و readiness جداگانه محدودند و I/O در حال اجرا timeout مستقل دارد. واحد terminal با --require-managed اجرا می‌شود. هیچ adopt یا kill خودکار نیست.

MT5 initialize طبق https://www.mql5.com/en/docs/python_metatrader5/mt5initialize_py می‌تواند خود terminal را ایجاد کند. attach-only رسمی وجود ندارد. Worker قبل و بعد initialize هویت و مسیر terminal_info را بررسی می‌کند. فاصله race با crash خارجی باقی است؛ فرایند ناخواسته خودکار متوقف یا adopt نمی‌شود. آزمون Wine و VPS لازم است. هیچ تغییر سیاست ورود، خروج، SL/TP، Ledger، Phase یا شبیه‌سازی منظور نشده است.

## بررسی آفلاین
```bash
PYTHONPATH=src python3 -m unittest discover -s tests -p test_startup_coordination.py -v
PYTHONPATH=src python3 -m unittest discover -s deploy/accounts -v
PYTHONPATH=src python3 -m unittest discover -s tests -v
python3 scripts/update_handbook.py --check
python3 scripts/file_index.py --check
```
تست inventory ساختگی و flock/SQLite واقعی، نه MT5 زنده است. نتیجه CI همان SHA باید بررسی شود. هیچ تست VPS در A2 انجام نشده.

## تشخیص خواندنی و مهاجرت (فقط پس از مجوز A1/A3)
در کاربر runtime:
```bash
eval "$(mt5-admin env)"
cat /proc/sys/kernel/random/boot_id
trade --backend mt5 mt5 terminal status PROP
trade --backend mt5 mt5 terminal status PERSONAL
# پس از نصب نسخه تاییدشده:
trade --backend mt5 mt5 terminal diagnose PROP
trade --backend mt5 mt5 terminal diagnose PERSONAL
systemctl --user status linux-mt5-terminal@PROP.service linux-mt5-terminal@PERSONAL.service --no-pager
sudo systemctl status linux-mt5-account-prop.service linux-mt5-account-personal.service --no-pager
```
diagnose اتصال Broker انجام نمی‌دهد. قبل از ارتقا، نبود عملیات معلق و exposure، dry_run، EA، پشتیبان SQLite و تنظیمات و نسخه هر دو manager بررسی شود. ناظرهای قدیمی و تایمرهای همان نقش در پنجره نگهداری مجاز متوقف شوند؛ توقف terminal unit ممکن است ExecStop اجرا کند. CLI و root observer باید هماهنگ نصب شوند. رسید قدیمی بدون boot_id یا UID stale است؛ در حضور فرایند یکتای دقیق فقط adopt صریح پس از تایید مجزا. reset فقط پس از اثبات inventory خالی و رفع ابهام و مجوز. حذف lock یا Ledger، force، restart کور ممنوع. پس از running_managed می‌توان failed unit را با reset-failed و start همان نقش (نه restart) بررسی کرد. بازگشت CLI با update.sh rollback و بازگرداندن بسته observer و unitها از پشتیبان، بدون حذف receipt. ناظر قدیمی بدون guard دوباره فعال نشود.

## مرحله 10.1.2-C
بازبینی diff و CI کامل، تست reconnect/unknown receipt و شرایط cross-process بیشتر، ارزیابی سربار inventory روی Wine، مهاجرت کنترل‌شده دو نقش و reboot با A3. تایید اتصال Broker و مالکیت مستقل و عدم ایجاد تکراری ثبت شود. هیچ سفارش آزمایشی لازم نیست.

## A2-0004 — مسیر گرم و کنترل خطا
Worker متصل، PID و creation timestamp و executable همان فرایند را با OpenProcess/GetProcessTimes/QueryFullProcessImageNameW بررسی می‌کند؛ دیگر در هر درخواست گرم دو inventory کامل اجرا نمی‌شود. در شروع سرد یا reconnect، inventory یکتا قبل و بعد initialize و مسیر terminal_info بررسی می‌شوند. ناظرها همچنان قبل از هر اتصال/درخواست، رسید جاری managed و inventory را زیر قفل همان مسیر احراز می‌کنند. پیدا شدن duplicate خارجی در فاصلهٔ دو مشاهدهٔ کامل در مسیر گرم عمومی تضمیناً ممکن نیست؛ PID معتبر و حساب تطبیق‌یافته لازم‌اند. اتصال گرم با هویت تغییرکرده قطع می‌شود؛ درخواست نامعلوم خودکار تکرار نمی‌شود. نسل اتصال در Worker داخلی است و فقط کش احراز مجدد آداپتور را جدا می‌کند؛ کلید receipt تغییر نمی‌کند. زمان یا سربار Wine در این تحویل اندازه‌گیری نشده است.

### چک‌لیست نگهداری A3 (پس از CI سبز و مجوز A1؛ هیچ دستور روی VPS توسط A2 اجرا نشده)
پیش از هر تغییری، با کاربر runtime:
```bash
export PATH="$HOME/.local/bin:$PATH"
eval "$(mt5-admin env)"
git status --short --branch
git rev-parse HEAD
cat /proc/sys/kernel/random/boot_id
systemctl --user show linux-mt5-terminal@PROP.service linux-mt5-terminal@PERSONAL.service -p ActiveState -p SubState -p Result -p TimeoutStartUSec
sudo systemctl show linux-mt5-account-prop.service linux-mt5-account-personal.service -p ActiveState -p SubState -p Result -p TimeoutStartUSec
journalctl --user -b -u linux-mt5-terminal@PROP.service -u linux-mt5-terminal@PERSONAL.service --no-pager
sudo journalctl -b -u linux-mt5-account-prop.service -u linux-mt5-account-personal.service --no-pager
trade --backend mt5 mt5 terminal status PROP
trade --backend mt5 mt5 terminal status PERSONAL
```
ثبت نسخه فعال CLI و فایل‌های root adapter و unitها، وضعیت enablement و timer هر نقش، policy و dry_run، نبود سفارش/رزرو نامعلوم، موقعیت یا pending order و EA. هیچ credential یا environment حاوی رمز را در گزارش کپی نکنید. پس از تأیید پنجره نگهداری:
```bash
mt5-admin backup "$HOME/mt5-backup-$(date -u +%Y%m%dT%H%M%SZ)"
# علاوه بر snapshot، نسخه root adapter و unitهای کاربر/سیستم را در پشتیبان دسترسی محدود حفظ کنید.
sudo systemctl stop linux-mt5-account-prop.service linux-mt5-account-personal.service
systemctl --user stop linux-mt5-watchdog@PROP.timer linux-mt5-watchdog@PERSONAL.timer
# فقط پس از پایان هر watchdog در حال اجرا و بررسی وضعیت، از checkout تاییدشده:
bash update.sh check
bash update.sh
mt5-admin units
# ADMIN_CHECKOUT must be an administrator-owned, reviewed checkout at the approved SHA.
# Do not run root installation from the runtime user's writable checkout.
ADMIN_CHECKOUT=/root/linux-mt5-reviewed
sudo git -C "$ADMIN_CHECKOUT" rev-parse HEAD
sudo python3 -I "$ADMIN_CHECKOUT/deploy/accounts/install.py" check --user linux-mt5 --display :97
sudo python3 -I "$ADMIN_CHECKOUT/deploy/accounts/install.py" install --user linux-mt5 --display :97
sudo python3 -I "$ADMIN_CHECKOUT/deploy/accounts/install.py" check --user linux-mt5 --display :97
trade --backend mt5 mt5 terminal diagnose PROP
trade --backend mt5 mt5 terminal diagnose PERSONAL
```
اگر یک process موجود با سابقه قدیمی مشاهده شود، پیش از هر adopt، مسیر، PID، زمان ایجاد، UID، runtime و boot را جداگانه با A1 تطبیق دهید. فقط با مجوز صریح همان نقش، مثال PROP:
```bash
trade --backend mt5 mt5 terminal adopt PROP
trade --backend mt5 mt5 terminal diagnose PROP
systemctl --user reset-failed linux-mt5-terminal@PROP.service
systemctl --user start linux-mt5-terminal@PROP.service
sudo systemctl start linux-mt5-account-prop.service
```
برای PERSONAL جدا تکرار کنید. شروع سرویس تنها پس از running_managed یا مجوز ایجاد فرایند جدید از inventory خالی و receipt قطعی؛ در unknown یا duplicate متوقف و بررسی کنید. adopt نه اتصال بروکر را ثابت می‌کند نه سفارش را مجاز می‌کند. reset فقط پس از رفع ابهام و تأیید صریح. ترتیب monitor-first و terminal-first در reboot مجاز به صورت مستقل ثبت شود. برای توقف دستی پایدار بین reboot، enablement واحد terminal و watchdog همان نقش را طبق مجوز تنظیم کنید؛ start صریح systemd قصد start است و با stop ناظر یکی نیست. ExecStop در shutdown ممکن است stop ثبت کند؛ خودکارسازی معنای جدید توقف بین reboot نیازمند تصمیم جداگانه است.

### سلامت و اندازه‌گیری A3
پس از شروع مجاز، diagnose هر دو نقش و status واحدها را تکرار کنید. با فرمان‌های status/health موجود mt5-account و گزارش حساب، اتصال Broker و مالکیت را جدا ثبت کنید. برای latency از benchmark موجود در docs/RC9-ACCOUNTS.md (فقط probe/configuration/exposure و reconnect Worker بدون سفارش) استفاده کنید؛ اجرای سرد و گرم، P50/P95/P99 در صورت وجود نمونه کافی، شمار initialize، identity هر نقش و زمان UTC را مقایسه کنید. benchmark فعلی فقط min/median/p95/max را گزارش می‌کند؛ P99 از نمونه‌های کافی جداگانه محاسبه شود. برای reboot، تنها با تأیید A1، پس از ثبت enablement و نبود عملیات باز، بوت کنترل‌شده انجام شود. journal هر دو manager، boot_id جدید، یک process به ازای هر مسیر، readiness، dry_run و اتصال دمو ثبت شود. در هر مغایرت از retry عملیاتی، force، kill یا پاک‌کردن lock/receipt خودداری کنید.

Rollback: توقف ناظر و timer در پنجره مجاز، bash update.sh rollback، بازگرداندن adapter و unitهای متناظر از پشتیبان، daemon-reload هر manager، تشخیص دوباره. ترمینال زنده را کورکورانه restart نکنید. بازگشت CLI به تنهایی adapter و schema یا وضعیت زنده را برنمی‌گرداند. در وجود receipt نامعلوم یا exposure از بازگشت به اجرای معامله خودداری کنید.

### تولید نمایه‌های واقعی
Workflow محدود به fix/rc9-startup-coordination مولدهای اصلی را با contents:read و بدون persist-credentials اجرا می‌کند، هر دو --check را بررسی و دو سند را به artifact تبدیل می‌کند. تغییرات دقیق مولدها در log برای بازیابی متنی مجاز منتشر می‌شوند؛ هیچ commit/push خودکار یا secret access وجود ندارد. فقط خروجی مولدها با connector ثبت شود.

### آزمون‌های نهایی مرحله C
در CI، آزمون flock واقعی و SQLite روی Linux با Worker ساختگی، Event مشترک برای زمان‌بندی هم‌زمان دارد؛ watchdog و monitor در حین terminal_start واقعیِ ساختگی در برابر همان قفل بررسی می‌شوند. تغییر generation پس از reconnect و عدم initialize بدون PID معتبر یا در receipt نامعلوم، با API ساختگی آزمون می‌شود. در adopt صریح نیز boot_id معتبر الزامی است. رگرسیون استاندارد در d3310a1 با Workflow 51422482285 سبز شد؛ هر SHA بعدی نیاز به تأیید مستقل دارد.

آزمون `test_uncontended_lock_cost_and_no_nested_flock` در suite اختصاصی، 500 نمونه از transport و 500 نمونه از coordinated_lock در Runner ثبت می‌کند. خروجی STARTUP_LOCK_BENCH شامل median_us و p95_us است؛ هیچ آستانه زمان غیرقطعی ندارد. این فقط هزینه محلی قفل است، نه latency Wine/MT5 یا اجرای معامله. همان آزمون ثابت می‌کند ورود مجدد همان Bridge به flock اضافی منجر نمی‌شود.

### فرمان دقیق مشاهده و benchmark برای A3
پس از مجوز جداگانه A1 برای اتصال فقط‌خواندنی دمو، نه در مرحلهٔ تشخیص بدون اتصال:
```bash
trade --backend mt5 mt5 terminal diagnose PROP
trade --backend mt5 mt5 terminal diagnose PERSONAL
sudo mt5-account health prop
sudo mt5-account health personal
sudo mt5-account status prop
sudo mt5-account status personal
sudo mt5-account benchmark prop
sudo mt5-account benchmark personal
trade --backend mt5 mt5 terminal diagnose PROP
trade --backend mt5 mt5 terminal diagnose PERSONAL
```
benchmark یک Worker موقت و reconnect مجاز بدون سفارش دارد؛ برای جلوگیری از تداخل، ناظر همان نقش را طبق پنجرهٔ نگهداری مجاز موقتاً متوقف کنید و وضعیت قبل را بازگردانید. روی نسخه قبلی و نسخه جدید فقط با شرایط یکسان، ساعت همگام، dry_run و هویت یکسان اندازه بگیرید؛ PID و creation هر ترمینال باید ثابت بماند. فرمان health فقط وضعیت Worker/سوکت است؛ خروجی status و benchmark هویت حساب و اتصال Broker را جداگانه می‌خواند. در هر مغایرت، فرمان بعدی یا reboot را اجرا نکنید. شروع خودکار واحد terminal در reboot همچنان قصد start صریح systemd است؛ تمایز توقف دستی و shutdown نیازمند تصمیم A1 است، پس برای توقف پایدار فراتر از reboot واحد همان نقش را طبق مجوز از autostart خارج کنید.
