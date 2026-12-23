# Stage 10.1.2-B — هماهنگی شروع ترمینال

A2-0003 ادامه A2-0002 است. شاخه fix/rc9-startup-coordination از 152f7a3016b126b7777f05cec58fc46b12cfcced، فرزند 3107e6cfb629b66d14f0aee3c83a647f420db0d4، آغاز شد. مرحله ۶ محفوظ است. این تحویل میانی مجوز merge یا استقرار نیست.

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
