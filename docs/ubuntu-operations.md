# راهنمای عملیاتی RC5 روی Ubuntu 24.04 amd64

در Wine 9 و Windows Python 3.11.9 از numpy<2 استفاده می‌شود؛ NumPy 2.4.6 با ucrtbase.crealf متوقف شد. import نسخه‌های NumPy 1.26.4 و MetaTrader5 5.0.6231 تأیید شد. نصب تعاملی را از PTY اجرا کنید؛ هدایت ورودی/خروجی Wine به فایل عادی می‌تواند WinError 6 ایجاد کند.

این راهنما برای محیط آزمایشی مستقل است. [معیار تحویل ایجنت](REMAINING-STAGES.md#rc5) شامل آزمون Wine، دو ترمینال و reboot است. نتیجهٔ آزمون آفلاین برای تأیید آن‌ها کافی نیست.

## ۱. نصب محلی بدون دسترسی به حساب

با کاربر عادی و Python 3.11+ در ریشهٔ مخزن اجرا کنید. ابزارها در ~/.local/bin و نسخه‌ها در ~/.local/opt/linux-mt5 قرار می‌گیرند.

```bash
clear
bash install.sh
export PATH="$HOME/.local/bin:$PATH"
trade --version
mt5-admin --help
```

## ۲. آماده‌سازی دو ترمینال آزمایشی

در Ubuntu 24.04 با Wine 9، نصب‌کنندهٔ amd64 پایتون bootstrapper سی‌ودوبیتی دارد؛ پیش از ساخت Prefix، معماری i386 و بستهٔ wine32:i386 لازم‌اند. نصب‌کنندهٔ Ubuntu این پیش‌نیاز و python3-venv را نصب می‌کند. Prefix ناقص ساخته‌شده پیش از نصب Wine32 را بدون بررسی بازنویسی یا حذف نکنید.

روی ماشین مجاز با کاربر اختصاصی دارای sudo و نشست systemd کاربر اجرا کنید. ابتدا systemctl --user status را بررسی کنید. بسته‌های سیستم از apt و کتابخانهٔ MetaTrader5 از pip دریافت می‌شوند. نسخهٔ wheel ثابت نشده است. نسخه‌های نصب‌شده را در گزارش آزمون ثبت کنید. نصب‌کنندهٔ [Python ویندوز](https://docs.python.org/3.11/using/windows.html) نسخهٔ ۶۴ بیتی و یک کپی پاک از [MT5](https://www.metatrader5.com/en/terminal/help/start_advanced/install_linux) تهیه کنید. مسیرها را جایگزین و هش مورد انتظار را از منبع معتبر مستقل تنظیم کنید.

```bash
clear
bash install.sh --ubuntu --python-installer "$HOME/installers/python-amd64.exe" \
  --python-sha256 "${PY_SHA256:?}" --terminal-source "$HOME/installers/clean-mt5"
```

این حالت Xvfb را روی :97 راه می‌اندازد. برای نصب با پنجرهٔ تعاملی در دسکتاپ قابل مشاهده، به‌جای --terminal-source و مقدارش از گزینه‌های زیر در همان فرمان استفاده کنید.

```text
--mt5-installer "$HOME/installers/mt5setup.exe" --mt5-sha256 "${MT_SHA256:?}" --interactive
```

نصب تعاملی را در C:\Program Files\MetaTrader 5 تمام کنید و برنامه را ببندید. مسیر Wine برابر ~/.local/share/linux-mt5/wine است. فایل‌های exe و dll سطح اول در دو مسیر C:\LinuxMT5\PROP و C:\LinuxMT5\PERSONAL کپی می‌شوند. پروفایل‌ها منتقل نمی‌شوند. نصب دوباره محتوای ترمینال مدیریت‌شده را ارتقا نمی‌دهد. نصب نیمه‌کاره را بررسی کنید و پوشهٔ ناشناس را حذف نکنید.

```bash
clear
export PATH="$HOME/.local/bin:$PATH"
mt5-admin service display start
eval "$(mt5-admin env)"
mt5-admin doctor
```

کد ۳ یعنی بررسی محیط کامل نشده است. doctor هویت یا اتصال بروکر را تأیید نمی‌کند. env را در هر نشست تازه اجرا کنید. مسیر دادهٔ واحدها ~/.local/state/linux-mt5 است. در صورت استفاده از LINUX_MT5_HOME متفاوت، واحدهای پیش‌فرض را اجرا نکنید.

## ۳. تنظیم محافظت و کنترل مستقل

فایل اولیهٔ ~/.config/linux-mt5/bridge.json ترمینال‌ها را دارد. account init را تکرار نکنید. حساب و risk_percent خودکار تعیین نمی‌شوند. پیش از اتصال مجاز دمو، متغیرهای login و server را با اطلاعات همان دو حساب تنظیم کنید. اگر حساب از قبل موجود است ابتدا تخصیص آن را بررسی کنید.

```bash
clear
trade --backend mt5 account add PROP --login "${PROP_LOGIN:?}" --server "${PROP_SERVER:?}" --terminal PROP --password-env MT5_PROP_PASSWORD
trade --backend mt5 account dry-run PROP on
trade --backend mt5 account add PERSONAL --login "${PERSONAL_LOGIN:?}" --server "${PERSONAL_SERVER:?}" --terminal PERSONAL --password-env MT5_PERSONAL_PASSWORD
trade --backend mt5 account dry-run PERSONAL on
```

[راهنمای حالت‌های حساب](account-dry-run.md) و [تعریف زنجیره](chain-tracking.md) را بخوانید. رمزها فقط هنگام نیاز از محیط فرایند تأمین شوند. برای سرویس‌ها از محیط موقت مدیر systemd کاربر اختصاصی استفاده کنید. سایر فرایندهای آن کاربر ممکن است به محیط دسترسی داشته باشند. پس از reboot باید دوباره تأمین شود. رمز را در unit یا فایل تنظیمات ننویسید.

```bash
clear
read -rs -p 'Prop demo: ' MT5_PROP_PASSWORD
read -rs -p 'Personal demo: ' MT5_PERSONAL_PASSWORD
export MT5_PROP_PASSWORD MT5_PERSONAL_PASSWORD
systemctl --user import-environment MT5_PROP_PASSWORD MT5_PERSONAL_PASSWORD
unset MT5_PROP_PASSWORD MT5_PERSONAL_PASSWORD
```

mt5-admin units فایل‌های مدیریت‌شده را در ~/.config/systemd/user نصب و daemon-reload می‌کند. گزینهٔ --ubuntu این گام را انجام می‌دهد. دستور کنترل به شکل mt5-admin service MODULE ACTION است. عمل‌های مجاز start، stop، restart، enable، disable، status و is-active هستند.

| MODULE | عملکرد و محدودیت |
|---|---|
| display | نمایشگر اختصاصی با Xauthority و TCP غیرفعال |
| prop و personal | کنترل جداگانهٔ terminal@PROP و terminal@PERSONAL. وضعیت active در oneshot تضمین اتصال نیست |
| monitor | پایش حساب‌ها هر ۱۰ ثانیه |
| paper | نیازمند ~/.config/linux-mt5/chain.json و محافظت هر دو حساب با --paper-only |
| recovery | اجرای pair watch-v2 با امکان بستن معاملهٔ مدیریت‌شده. فقط با مجوز صریح و پس از بررسی دفتر اجرا شود |

هیچ واحدی برای ورود خودکار واقعی نصب نمی‌شود. فعال‌سازی هنگام بوت مستقل از start است. ماندگاری نشست کاربر با loginctl enable-linger فقط در صورت مجوز مدیریت میزبان بررسی شود. پس از توقف سرویس‌های نیازمند رمز، محیط مدیر را با systemctl --user unset-environment MT5_PROP_PASSWORD MT5_PERSONAL_PASSWORD پاک کنید. این فرمان محیط پردازه‌های جاری را تغییر نمی‌دهد.

## ۴. پشتیبان و بازگشت

در بازهٔ بدون تغییر وضعیت و پس از اطمینان از نبود سفارش در جریان، دو مقصد تازه انتخاب کنید.

```bash
clear
mt5-admin backup "$HOME/mt5-backup-01"
mt5-admin restore "$HOME/mt5-backup-01" "$HOME/mt5-review-01"
```

فقط فایل‌های موجود simulator.sqlite و broker/simulator.sqlite در state و bridge.json و chain.json در config ذخیره می‌شوند. این بسته حساس است. Wine، محیط و نصب‌ها داخل آن نیستند. هش و سلامت SQLite بررسی می‌شود. بازیابی صرفاً برای بررسی است. دفتر قدیمی را بدون تطبیق رسیدها و معاملات جاری با بروکر فعال نکنید.

پس از توقف امن سرویس‌ها در ریشهٔ نسخهٔ جدید bash install.sh update را اجرا کنید. bash install.sh rollback فقط به نسخهٔ قبلی مدیریت‌شدهٔ CLI برمی‌گردد. برای هماهنگی فایل‌های واحد پس از هر تغییر mt5-admin units را اجرا کنید. venv قدیمی خودکار برنمی‌گردد. پیش از bash install.sh uninstall سرویس‌ها را پس از بررسی تعهدات باز متوقف و غیرفعال کنید. حذف فقط پیوندهای CLI را برمی‌دارد. نسخه‌ها، تنظیمات، Wine، دفتر و فایل‌های واحد باقی می‌مانند.

## یادداشت اعتبارسنجی استقرار RC9

در آزمون Ubuntu 24.04 amd64، Windows Python 3.11.9 و MetaTrader5 5.0.6231 با NumPy 1.26.4 import شدند. MT5 build 6416 روی Wine 9 با خطای startup متوقف شد؛ پس از نصب WineHQ stable 11.0 از مخزن رسمی، دو مسیر Portable مستقل اجرا و با lifecycle پروژه شناسایی شدند. این شاهد اجرای فرایند است، نه اتصال حساب یا تأیید معامله. برای بازتولید با MT5 جدید، سازگاری WineHQ را پیش از provision بررسی کنید؛ --ubuntu به‌تنهایی فقط بسته Wine مخزن Ubuntu را نصب می‌کند و جایگزین این اعتبارسنجی نیست. روی WineHQ نصب‌شده، apt نصب Wine مخزن Ubuntu را بدون بررسی تعارض بسته‌ها تکرار نکنید.

در buildهای جدید، MCP داخلی می‌تواند روی هر دو ترمینال پورت پیش‌فرض 22346 را درخواست کند. این سرویس در Bridge پروژه کاربرد ندارد. از تنظیمات Options → MCP آن را برای هر دو ترمینال غیرفعال کنید و پس از restart نبود تداخل را بررسی کنید. تغییر دادن این گزینه به معنی فعال‌سازی Python API یا مجوز معامله نیست.

واحد terminal@ از نوع oneshot و Restart=no است؛ active (exited) به معنی سلامت لحظه‌ای MT5 یا restart خودکار هنگام crash نیست. Monitor پس از پیکربندی حساب به اطلاعات اتصال نیاز دارد. قبل از ادعای ماندگاری Worker و بازیابی متصل، آن‌ها را با دو دموی مجاز جداگانه بررسی کنید. آزمون reboot، اتصال بروکر و همگام‌سازی ساعت را با آزمون‌های آفلاین جایگزین نکنید.
