# نصب، به‌روزرسانی و بازگشت

**A2-0026 — v2.0.0 Stable Core:** مرجع اجرایی نامزد `307f41b444d21fe5f189ccdb297b4179bd75e906` (develop/v1.0.1) با CI موفق Simulator contracts `51702064669` و اسناد `51702064741` اعتبارسنجی شد. مالک گزارش نصب کامل تک‌فرمانی روی Ubuntu خام و reboot تازه (boot `e95fc416-e4d4-47c2-b028-22e886eeb1cb`) را ارائه کرد: هر دو ناظر active، احراز هویت DEMO مستقل، `persistent_worker_live`، `stale=false`، `dry_run=true`، `trading_authorized=false`. آزمون audit قیمت `QUOTE_STALE` داد؛ وضعیت حساب جداگانه موفق بود. UTC/offset مستقل و اجرای سفارش هنوز تأیید نشده‌اند. نسخه 2.0.0 فقط شماره نسخه، ادغام launcher و مستندات این مبنا را تثبیت می‌کند؛ runtime معاملاتی تغییر نکرده است. شاهد VPS برای SHA نامزد است، نه نصب جداگانه SHA انتشار. Tag v1.0.0 بدون تغییر می‌ماند.


> سوابق مأموریت‌های قبلی در ادامه تاریخی‌اند؛ وضعیت جاری در A2-0026 مشخص است.

**A2-0020 / v1.0.1 — Fresh Installation:** مرجع پایدار مدیریت v1.0.0 در SHA `f63751e78f150879a6e5803e00bc8ba016f66a47` ثابت است. شاخه توسعه `develop/v1.0.1` برای نصب تک‌فرمانی، WineHQ 11، حساب‌های متنی با رمزگذاری و هماهنگی cold boot است. A2 مسئول توسعه، CI و انتشار؛ مالک پروژه مسئول اجرای نصب روی VPS و ارسال شواهد است. هیچ Tag پایدار قبل از تأیید VPS/reboot ساخته نمی‌شود. [راهنمای نصب](FRESH-INSTALL.md). مطالب مأموریت‌های قبلی شواهد تاریخی هستند.


**A2-0008 / 10.1.12 / Stage 8 — Coordinated Deployment:** با تأیید A1، Time Manager در SHA `07f7ce844eae6226fd8d1835de88eefe39edbd9d` به‌صورت Fast-forward در `feat/rc9-2-project-standard` ادغام شد. توسعهٔ نصب هماهنگ فقط در `feat/coordinated-deployment` است و ادغام/استقرار آن هنوز مجاز نیست. [قرارداد مهاجرت و اجرای A3](COORDINATED-DEPLOYMENT.md)؛ نصب SHA-pinned، backup، journal و gateهای برگشت. هیچ وضعیت CI یا Broker متصل بدون شاهد اعلام نشود. مطالب تاریخی A2-0007 دربارهٔ ممنوعیت ادغام با این تصمیم A1 جایگزین شده‌اند.


**A2-0007:** [Time Manager](TIME-MANAGER.md) روی شاخهٔ مستقل؛ ورود جدید نیازمند UTC evidence و offset validation تازه است. شواهد عملی A3 و مجوز ادغام/استقرار هنوز بازند.
**A2-0006:** [Terminal Desired State](TERMINAL-DESIRED-STATE.md) در شاخهٔ مستقل توسعه یافته؛ ادغام در توسعه انجام شد و استقرار مجاز نیست. وضعیت مطلوب و policy هر مسیر از ownership و وضعیت واقعی جداست. ExecStart از `--autostart` و ExecStop از `--shutdown` استفاده می‌کند. enablement systemd مستقل است؛ مهاجرت fail-closed و resume صریح لازم است. راهنمای جدید بر دستورهای تاریخی start/stop مقدم است.


**A2-0005 / 10.1.2-D — وضعیت مصوب A1:** توسعهٔ Startup Coordination با Fast-forward به `feat/rc9-2-project-standard` پذیرفته شد (مبنای تاییدشده: `b041d7c464e3ad166a042a2fa73d9bbca1742ca5`). اعتبارسنجی آفلاین در [CI استاندارد 51423901587](https://github.com/sina1991/linux-mt5/actions/runs/51423901587) و [تولید مستندات 51423901478](https://github.com/sina1991/linux-mt5/actions/runs/51423901478) موفق بود: 407 آزمون در هر نسخه Python 3.11–3.13، شامل 22 تست Startup و اجرای مجموعهٔ 43 تست آداپتور. تأیید زنده VPS توسط A3 هنوز باز است و استقرار مجاز نیست. Stage 6 شبیه‌سازی ناقص و متوقف است؛ Clock Health صرفاً برنامه‌ریزی شده و آغاز توسعهٔ آن یا ادامهٔ Stage 6 نیازمند مأموریت جداگانه است. این وضعیت بر یادداشت‌های تاریخی مراحل B/C مقدم است.

این ادغام مجوز نصب نیست. دستورهای نگهداری در STARTUP-COORDINATION.md تنها پس از مجوز مستقل A1 قابل اجرا هستند.


**A2-0004 / 10.1.2-C:** کنترل PID گرم بدون enumeration کامل، احراز دوباره در نسل اتصال جدید، و حفظ receipt نامعلوم. تأیید CI و آزمون زنده A3 مستقل‌اند.

[مرحلهٔ 10.1.2-B — هماهنگی شروع ترمینال](STARTUP-COORDINATION.md): تحویل میانی A2-0003 روی fix/rc9-startup-coordination؛ تأیید CI و آزمون زنده A3 جداگانه لازم است. مرحله ۶ حفظ شده و ناقص است.

[مرحلهٔ ۶، Replay آفلاین سه فاز](THREE-PHASE-SIMULATION.md) تحویل جزئی است؛ مدل قیمت، اجرای دوطرفهٔ مستقل و تأیید کامل مرحله باز است. هیچ ارتباطی با Broker ندارد.

[مرحلهٔ ۵، کلیدهای ناظر و مقایسهٔ نصب](RC9-ACCOUNTS.md) در آزمون آفلاین بررسی شد. پیش از نصب روی VPS از install.py check استفاده کنید.


[راه‌اندازی Ubuntu](ubuntu-operations.md) · [ناظر اختیاری و مهاجرت](RC9-ACCOUNTS.md)

به عنوان کاربر runtime، در checkout موجود و تمیز، وضعیت را ببینید. پیش از نصب در پنجرهٔ نگهداری از نبود عملیات معلق اطمینان حاصل کنید. در صورت تغییر محلی توقف کنید. نام و SHA انتشار قبلی را نگه دارید.

```bash
clear
cd "$HOME/src/linux-mt5" || exit 1
git status --short
git branch --show-current
git rev-parse HEAD
systemctl list-units 'linux-mt5-account-*' --all --no-pager
systemctl --user list-units 'linux-mt5-*' --all --no-pager
```

برای اولین دریافت شاخه در checkout موجود اجرا کنید.

```bash
clear
test -z "$(git status --porcelain)" &&
git fetch origin feat/rc9-2-project-standard &&
git switch feat/rc9-2-project-standard &&
bash update.sh check
```

برای نصب تازه CLI از bash install.sh استفاده کنید. برای ارتقا پس از بازبینی هدف، bash update.sh را اجرا کنید. فقط fast-forward روی شاخهٔ مشخص و origin رسمی مجاز است. انتشار قبلی در previous باقی می‌ماند. CLI با Python استاندارد کار می‌کند. این مرحله schema یا دفتر کاربر را ویرایش نمی‌کند. مهاجرت داده و restart لازم نیست. فرایندهای جاری تا شروع مجدد کد قبلی را دارند. سرویس‌های root و ترمینال‌ها خودکار تغییر نمی‌کنند. برای انتقال سرویس‌های حساب از راهنمای جداگانه استفاده کنید.

```bash
clear
"$HOME/.local/bin/trade" --version
"$HOME/.local/bin/trade" mt5 health
"$HOME/.local/bin/mt5-admin" doctor
```

در صورت خرابی CLI یک بار bash update.sh rollback را اجرا کنید. این فرمان previous را فعال می‌کند و HEAD سورس را تغییر نمی‌دهد. برای بازگشت سورس تمیز به شاخهٔ پیشین git switch release/v1.0.0 را انجام دهید. اگر آزمون پیش از نصب شکست خورد CLI قبلی فعال است و rollback لازم نیست. برای بازیابی دفتر از [رویهٔ عملیاتی](RC6-OPERATIONS.md) استفاده کنید.

## ارتقای دفتر رزرو

پیش از ارتقا در پنجرهٔ نگهداری و پس از بررسی وضعیت سرویس‌ها، با کاربر runtime و تنظیمات همان نصب از دفتر پشتیبان بگیرید.

```bash
clear
"$HOME/.local/bin/mt5-admin" backup "$HOME/mt5-backup-$(date -u +%Y%m%dT%H%M%SZ)"
```

Store در نخستین اتصال، نمایهٔ pending_chains را در SQLite دارای JSON ایجاد می‌کند. ساختار ردیف‌ها تغییر نمی‌کند. نسخه‌های قدیمی حفاظت رزرو پس از جبران را ندارند. هنگام pending از بازگشت به اجرای معامله با نسخه قبلی خودداری کنید. فرایندهای طولانی‌مدت برای دریافت کد تازه نیاز به راه‌اندازی مجدد کنترل‌شده دارند. قبل از آن از نبود سفارش در حال ارسال مطمئن شوید. update.sh این سرویس‌ها را تغییر نمی‌دهد.

## A2-0009 — نگهداری ایمن
راهنمای [COORDINATED-DEPLOYMENT.md](COORDINATED-DEPLOYMENT.md) برای snapshot symlink فعال‌سازی، bus معتبر کاربر runtime، جمع‌آوری شاهد Broker پیش از quiesce، بررسی hash کد نصب‌شده و بازیابی ناسازگار RC9 الزامی است. این تغییر در شاخهٔ توسعه است و هیچ نصب روی VPS انجام نشده است. `local_checks_passed` بدون نصب کامل و تطبیق واقعی فایل‌ها هرگز موفق گزارش نمی‌شود.
