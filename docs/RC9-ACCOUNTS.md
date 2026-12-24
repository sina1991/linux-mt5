# RC9.2 — ناظر اختیاری حساب‌های دمو

**A2-0007:** [Time Manager](TIME-MANAGER.md) روی شاخهٔ مستقل؛ ورود جدید نیازمند UTC evidence و offset validation تازه است. شواهد عملی A3 و مجوز ادغام/استقرار هنوز بازند. Root profile قدیمی offset seed است؛ متادیتای صریح time_manager در Bridge مرجع تغییر offset است. Identity، dry_run و سایر کنترل‌های Root بدون تغییرند.
**A2-0006:** [Terminal Desired State](TERMINAL-DESIRED-STATE.md) در شاخهٔ مستقل توسعه یافته؛ ادغام در توسعه انجام شد و استقرار مجاز نیست. وضعیت مطلوب و policy هر مسیر از ownership و وضعیت واقعی جداست. ExecStart از `--autostart` و ExecStop از `--shutdown` استفاده می‌کند. enablement systemd مستقل است؛ مهاجرت fail-closed و resume صریح لازم است. راهنمای جدید بر دستورهای تاریخی start/stop مقدم است.


**A2-0004 / 10.1.2-C:** کنترل PID گرم بدون enumeration کامل، احراز دوباره در نسل اتصال جدید، و حفظ receipt نامعلوم. تأیید CI و آزمون زنده A3 مستقل‌اند.

[مرحلهٔ 10.1.2-B — هماهنگی شروع ترمینال](STARTUP-COORDINATION.md): تحویل میانی A2-0003 روی fix/rc9-startup-coordination؛ تأیید CI و آزمون زنده A3 جداگانه لازم است. مرحله ۶ حفظ شده و ناقص است.

[مرحلهٔ ۴، پایش مستقل ترمینال](terminal-lifecycle.md) در آزمون آفلاین تأیید شد. تایمرها پیش‌فرض خاموش‌اند. پیش از فعال‌سازی، وضعیت سرویس‌های کاربر و مالکیت هر دو نقش را روی VPS بررسی کنید.


## ۱. مرز دسترسی و شواهد

میزبان در ۲۰۲۶/۱۲/۲۳ با هستهٔ 52c02d2ab6d36076816bcf5736c52be42e89f439 و آداپتور محلی RC9.1 دو دموی USD Hedging را تأیید کرد. گزارش میزبان شامل MASTER، مجوز Algo و Python، preflight، بازیابی Worker و استقلال طرف مقابل است. درخواست معامله صفر بود. کد ادغام‌شده هنوز روی VPS آزموده نشده است. HTTPS جایگزین موقت ساعت است. offset را با شاهد مستقل برای هر سرور تعیین کنید.

## ۲. اجزا در deploy/accounts

- profiles.py هویت، policy و تطبیق Bridge را اعتبارسنجی می‌کند. manager.py مدیریت root و قفل تغییرات، bridge_admin.py تغییر متادیتا با کاربر عادی و credential_run.py خواندن credential و تأیید دمو را انجام می‌دهند.
- audit_adapter.py فقط probe، configuration، exposure و positions را می‌پذیرد. مجوز کامل حساب به این مسیر اجازهٔ معامله نمی‌دهد. dry-run off رد می‌شود.
- persistent_service.py به ازای هر نقش یک Worker دارد. rpc_client.py از سوکت محلی /run/linux-mt5-account-ROLE/control.sock با کنترل UID استفاده می‌کند. JSON خطی action یکی از status، audit، snapshot و health است. health وضعیت Worker را نشان می‌دهد. status تازه است. audit مشخصات و exposure را هم می‌خواند. پاسخ cold_live با persistent_worker_live جدا سنجیده شود. cached_snapshot دارای age_seconds و stale است. سن منفی یا بیش از پنج ثانیه و نبود داده معتبر نیست. پس از خطای خواندن تازه، cache قبلی استفاده نمی‌شود. live_validate.py آزمون اتصال مجدد Worker موقت است.
- سیستم از systemd-creds با کلید میزبان و LoadCredentialEncrypted استفاده می‌کند. root، تصویر دیسک همراه کلید و UID مشترک مرزهای اعتمادند. دو نقش Wine prefix و کاربر مشترک دارند. اطلاعات حساب، خروجی status و دفتر را منتشر نکنید.

## ۳. نصب اختیاری با دسترسی مدیر

فقط از checkout بازبینی‌شده و تحت مالکیت مدیر، روی Ubuntu با CLI نصب‌شده برای کاربر اختصاصی، Bridge و ترمینال‌های Portable از قبل آماده استفاده کنید. اجرای root از checkout قابل‌ویرایش توسط کاربر سرویس خطرناک است. پیش از مهاجرت از مسیرهای /usr/local/libexec/linux-mt5-accounts، /usr/local/sbin/mt5-account و دو unit در /etc/systemd/system در محل محافظت‌شده نسخه بردارید. ترتیب عملیات در پنجره نگهداری پس از توقف هر دو ناظر و بررسی نبود عملیات معلق است. نصب به سرویس فعال دست نمی‌زند.

```bash
clear
sudo /usr/bin/python3 -I deploy/accounts/install.py check --user linux-mt5 --display :97
sudo /usr/bin/python3 -I deploy/accounts/install.py install --user linux-mt5 --display :97
```

install.py شناسه‌ها و خانه را از سیستم می‌گیرد و rc9_preflight.py را کنار ابزار نصب می‌کند. نصب policy موجود، پروفایل و credential را حفظ می‌کند. نصب تازه به هیچ هویتی دسترسی نمی‌دهد. در /etc/linux-mt5/policy.json مقدار order_execution_authorized باید false و authorized_demo_identities نگاشت personal و prop به فهرست مجاز آبجکت‌های login و server باشد. فایل‌های accounts/personal.json و accounts/prop.json با مالک root و گروه اختصاصی و مجوز 0640 ساخته شوند. نمونه برای prop با شناسه ساختگی است.

```json
{"schema_version":1,"role":"prop","alias":"PROP","login":"1","server":"MetaQuotes-Demo","enabled":true,"dry_run":true,"authentication":"MASTER","terminal_id":"PROP","terminal":"C:\\LinuxMT5\\PROP\\terminal64.exe","password_env":"MT5_PROP_PASSWORD","credential_id":"mt5-prop-password","tick_offset_minutes":0}
```

برای personal تمام نام‌های نقش را با همان بزرگی حروف عوض کنید. تطابق دقیق مسیر و offset با Bridge لازم است. credential_binding را ابزار پس از ورود رمز ایجاد می‌کند. فقط در نصب تازه و با حساب مجاز اجرا کنید.

```bash
clear
sudo mt5-account create personal
sudo mt5-account create prop
sudo mt5-account passwords all
```

## ۴. بررسی و بازگشت

پس از مجوز اتصال، هر نقش را جداگانه با sudo mt5-account start personal و سپس sudo mt5-account status personal بررسی و برای prop تکرار کنید. start سرویس را در بوت هم فعال می‌کند. در صورت مغایرت هویت یا رمز، سرویس را متوقف و binding را اصلاح کنید. توقف Worker ترمینال را متوقف نمی‌کند. برای حذف پس از توقف هر دو از sudo /usr/bin/python3 -I deploy/accounts/install.py uninstall با همان آرگومان‌های نصب استفاده کنید. فایل تغییرکرده حذف نمی‌شود. سیاست، کلید و credential باقی می‌مانند. برای بازگشت، کد و واحدهای پشتیبان را بازگردانید، sudo systemctl daemon-reload و وضعیت پیشین هر نقش را بررسی کنید. ابزارهای legacy خارج از این بسته خودکار جایگزین نمی‌شوند.

## ۵. کلیدهای مستقل ناظر حساب

هر فرمان فقط نقش مشخص‌شده را هدف می‌گیرد. monitor وضعیت اجرای فعلی سرویس سیستمی و autostart راه‌اندازی در بوت را کنترل می‌کند. هر نقش personal یا prop و هر حالت show، on یا off است. show پیش‌فرض است و فقط systemd را می‌خواند. نتیجه شامل runtime، boot، changed و broker_connection_checked است. فعال بودن سرویس به‌تنهایی شاهد ورود موفق نیست. سرویس ناشناخته یا بارگذاری‌نشده خطا می‌دهد.

```bash
clear
sudo mt5-account monitor prop show
sudo mt5-account autostart personal show
```

برای توقف موقت ناظر شخصی از sudo mt5-account monitor personal off استفاده کنید. برای غیرفعال‌کردن بوت همان ناظر sudo mt5-account autostart personal off را جداگانه اجرا کنید. خاموش کردن ناظر پوزیشن یا ترمینال را نمی‌بندد. برای روشن کردن از on استفاده کنید. تغییر به on اعتبارسنجی زندهٔ ورود دمو دارد؛ در شاخه اصلاح، پیش از initialize رسید managed جاری لازم است و ایجاد صریح ترمینال فقط با Lifecycle Controller مجاز است. محدودیت API attach-only در STARTUP-COORDINATION.md ثبت شده است. autostart on خود سرویس ناظر را start نمی‌کند. اگر نتیجه نامعلوم بود، ابتدا show بگیرید. فرمان قدیمی start همچنان هم enable و هم start می‌کند. این دو کلید مستقل از انتخاب dry_run در هسته هستند. ناظر دمو dry_run=false را رد می‌کند و اجازهٔ سفارش ندارد.

### مقایسهٔ بدون نصب

از ریشهٔ checkout مورد اعتماد، با کاربر عادی، python3 -I deploy/accounts/install.py check --user linux-mt5 --display :97 را اجرا کنید. خروجی JSON کلید all_matched و وضعیت هر فایل برنامه و واحد را دارد. خروج صفر یعنی گزارش تولید شده است. اختلاف محتوا، فایل مفقود، نوع غیرعادی و دسترسی ناکافی را قبل از مهاجرت بررسی کنید. گزارش صلاحیت نصب صادر نمی‌کند و policy، credential، کلید میزبان و حساب‌های خصوصی را مقایسه نمی‌کند. نصب CLI با update.sh ابزار سیستمی را تعویض نمی‌کند.


## A2-0012 — مسیر credential-backed ترمینال

واحد user دیگر برای start/stop به password environment در user manager متکی نیست. ExecStart و ExecStop چهار helper ثابت systemd در system manager را درخواست می‌کنند. START helperها Type=notify و ExitType=cgroup دارند: helper پس از بررسی managed readiness، READY=1 می‌فرستد و خارج می‌شود؛ systemd همان Unit را تا پایان childهای cgroup فعال نگه می‌دارد. KillMode=control-group حفظ شده و STOP پس از lifecycle/exposure validation فقط cgroup همان نقش را متوقف می‌کند. systemd باید حداقل نسخه 250 باشد. polkit فقط start چهار helper ثابت و stop دو START helper مشخص را برای linux-mt5 مجاز می‌کند. هر helper credential رمزگذاری‌شده با کلید میزبان را از مسیر systemd دریافت می‌کند. هیچ رمز در argv، log یا فایل محیط plaintext ذخیره نمی‌شود.


## A2-0013 — تحویل عملیاتی A3

این بخش چک‌لیست اجرای کنترل‌شده است، نه مجوز استقرار. A3 فقط پس از مجوز صریح A1 و روی میزبان آزمایشی Ubuntu با حساب‌های Demo ادامه دهد. هیچ سفارش Broker ارسال نشود؛ `order_execution_authorized=false` و `dry_run=true` باید حفظ شوند. Credential واقعی حساب زنده وارد نشود.

### پیش‌نیاز و بررسی بدون تغییر

از checkout دقیق SHA ادغام‌شده استفاده کنید و ابتدا وضعیت واحدها و نصب موجود را ثبت کنید. اگر helper قبلاً نصب شده، پیش از هر تغییر از فایل‌های root-owned، unitها، policy و credentialهای رمزگذاری‌شده نسخهٔ پشتیبان محافظت‌شده بگیرید؛ کلید میزبان systemd را جداگانه و امن نگه دارید.

```bash
clear
git rev-parse HEAD
git status --short
systemctl --user list-units --all 'linux-mt5-*'
sudo systemctl list-units --all 'linux-mt5-*'
sudo /usr/bin/python3 -I deploy/accounts/install.py check --user linux-mt5 --display :97
```

در میزبان تازه، وضعیت `missing` برای فایل‌هایی که هنوز نصب نشده‌اند طبیعی است؛ در نصب موجود، هر فایل مورد انتظار که `missing` یا `different` باشد gate توقف است. در هر دو حالت `unexpected_type`، `unsafe_permissions`، `unreadable`، symlink، سرویس فعال ناشناخته یا عملیات معلق gate توقف است. پیش از ادامه وضعیت را ثبت و بررسی کنید.

### نصب و آماده‌سازی Demo

پیش از نصب، نسخهٔ systemd را بررسی کنید؛ `LoadCredentialEncrypted` به systemd نسخهٔ 250 یا بالاتر نیاز دارد. CI نصب و اعتبارسنجی Unitها را روی Ubuntu 24.04 انجام می‌دهد. نسخهٔ پایین‌تر یا شکست `systemd-analyze verify` مانع نصب است. فقط پس از ثبت backup و تأیید A1:

```bash
clear
sudo /usr/bin/python3 -I deploy/accounts/install.py install --user linux-mt5 --display :97
sudo systemd-analyze verify /etc/systemd/system/linux-mt5-terminal-*.service
sudo mt5-account create personal
sudo mt5-account create prop
sudo mt5-account list
sudo mt5-account passwords all
sudo mt5-account list
```

رمزها فقط در prompt تعاملی وارد شوند؛ هرگز در argv، shell history، log یا فایل plaintext قرار نگیرند. در policy فقط هویت دقیق حساب‌های Demo مجاز باشد و مقدار `order_execution_authorized` حتماً `false` بماند. برای هر دو پروفایل، `enabled=true` و `dry_run=true` و `authentication=MASTER` را بررسی کنید. تغییر login/server نیازمند مجوز Demo identity تازه و ورود دوبارهٔ credential است.

### اعتبارسنجی credential و سرویس

ابتدا مسیر credential رمزگذاری‌شده و دسترسی systemd را بررسی کنید؛ سپس هر نقش را جداگانه بررسی کنید. فرمان‌های زیر فقط مشاهده و preflight هستند:

```bash
clear
sudo /usr/bin/python3 -I /usr/local/libexec/linux-mt5-accounts/check_systemd_credentials.py
sudo mt5-account diagnose personal
sudo mt5-account status personal
sudo mt5-account diagnose prop
sudo mt5-account status prop
sudo mt5-account preflight --prop-volume 0.01 --personal-volume 0.01
```

پس از تأیید هویت Demo و master access، ناظرها را جداگانه start کنید:

```bash
clear
sudo mt5-account start personal
sudo mt5-account start prop
sudo mt5-account list
```

### آزمون واقعی Start/Stop ترمینال

این تنها بخش عملیاتی این چک‌لیست است. با کاربر `linux-mt5` و در نشست دارای user systemd manager اجرا شود؛ آن را با `sudo` اجرا نکنید. ابتدا فقط یک نقش را آزمایش کنید، وضعیت process/receipt و exposure را قبل و بعد ثبت کنید و هیچ سفارش جدیدی نفرستید.

```bash
clear
systemctl --user start linux-mt5-terminal@PROP.service
systemctl --user status linux-mt5-terminal@PROP.service
systemctl --user stop linux-mt5-terminal@PROP.service
systemctl --user status linux-mt5-terminal@PROP.service
sudo systemctl status linux-mt5-terminal-start-PROP.service linux-mt5-terminal-stop-PROP.service
```

پس از موفقیت و بررسی عدم اثر روی نقش دیگر، همین آزمون را برای `PERSONAL` تکرار کنید. سپس هر دو نقش را در وضعیت مورد انتظار نگه دارید. اگر start/stop نامعلوم، timeout، identity mismatch یا exposure نامعتبر بود، آزمون را متوقف کنید؛ فرمان را خودکار تکرار نکنید.

### UTC، Recovery و معیار تحویل

- `timedatectl show -p NTPSynchronized -p TimeUSec -p Timezone` را ثبت کنید و زمان را با یک منبع مستقل UTC و timestamp تازه مقایسه کنید؛ صرفاً موفقیت NTP یا ساعت سیستم کافی نیست.
- برای هر نقش، وضعیت ناظر، ترمینال، boot enablement، credential presence، process identity، Bridge identity و exposure را جداگانه ثبت کنید.
- در شکست، ابتدا user terminal unit را متوقف کنید، وضعیت helperها را با `systemctl --system status` و `journalctl` بررسی کنید، و فقط کدهای خطای پاک‌سازی‌شده را در گزارش بیاورید. رمز، credential payload، account login و محتوای خصوصی را در log یا گزارش کپی نکنید.
- برای Recovery، وضعیت قبل از تغییر و backup را حفظ کنید؛ اگر نتیجهٔ عملیات نامعلوم است، هیچ start مجدد، credential rotation یا حذف receipt انجام ندهید. ابتدا وضعیت واقعی process و exposure را reconcile کنید. Rollback فقط با توقف کنترل‌شدهٔ observerها، بازگرداندن backup و `systemctl daemon-reload` طبق پنجرهٔ نگهداری انجام شود.
- تحویل A3 باید شامل SHA دقیق، خروجی دستورات، UTC evidence مستقل، تأیید چهار حالت start/stop دو نقش، عدم ارسال سفارش، نتیجهٔ recovery و تأیید حفظ استقلال PROP/PERSONAL باشد.
- Stable tag، VPS production deployment و فعال‌سازی order execution تا تأیید عملیاتی A3 و مجوز جداگانهٔ A1 ممنوع است.


## A2-0014 — START ownership، Restart و upgrade متوالی

### START و managed readiness

روی systemd 250+، پس از install باید تمام چهار helper unit با systemd-analyze verify بررسی شوند. START helper فقط زمانی READY اعلام می‌کند که CLI نتیجهٔ START صریح را به‌صورت running و managed تأیید کند و یک فراخوانی مستقل status نیز همان process identity را با lifecycle_status=running_managed ببیند. پاسخ skipped، process inventory نامعلوم یا بیش از یک process، شکست است. پس از خروج helper، START Unit باید همچنان active باشد تا زمانی که child در cgroup همان نقش وجود دارد.

### Restart در همان boot

systemctl --user restart linux-mt5-terminal@PROP.service
systemctl --user status linux-mt5-terminal@PROP.service
systemctl --system is-active linux-mt5-terminal-start-PROP.service
trade --backend mt5 mt5 terminal status PROP

برای PERSONAL نیز همین چهار فرمان با نام PERSONAL اجرا شوند. STOP helper ابتدا stop کنترل‌شده با exposure check را اجرا می‌کند، سپس START Unit همان نقش را متوقف می‌کند. ExecStart بعدی یک START صریح managed است و hold موقت shutdown همان boot را resume می‌کند. خروجی status باید running و managed باشد و systemd START Unit باید active بماند.

توقف دائمی اپراتور (receipt با phase=stopped و action=stop و desired_running=false) با systemd restart پاک نمی‌شود. در این حالت START/Restart باید fail-closed متوقف شود؛ برای تغییر تصمیم دائمی، ابتدا receipt و وضعیت process/exposure را با مسیر رسمی ownership reset بررسی کنید. از حذف دستی receipt یا تغییر مستقیم SQLite استفاده نکنید.

### Sequential upgrade و حفظ Recovery evidence

از A2-0014 به بعد، هر SHA مسیر مستقل زیر را دارد:

/var/lib/linux-mt5-deployment/runs/<SOURCE_SHA>/
    journal.json
    staging/
    backup/
    installed-manifest.json
    maintenance-evidence.json

اگر نصب قدیمی journal تک‌مسیره در ریشهٔ /var/lib/linux-mt5-deployment داشته باشد، journal کامل‌شده و متعلق به SHA قبلی فقط خوانده و حفظ می‌شود؛ اجرای SHA جدید در runs/<NEW_SHA> آغاز می‌شود. journal قدیمی، backup، manifest و evidence حذف یا overwrite نمی‌شوند. اگر journal قدیمی ناقص، inflight یا نامعتبر باشد، اجرای SHA جدید با LEGACY_DEPLOYMENT_REVIEW_REQUIRED یا خطای اعتبارسنجی متوقف می‌شود. ابتدا recovery همان اجرای قبلی باید با A1/A3 بررسی شود؛ journal را دستی تغییر ندهید.

پس از checkout SHA جدید و تأیید working tree پاک، plan و recover را فقط برای همان SHA اجرا کنید؛ سپس advance طبق پنجرهٔ نگهداری و مجوز جداگانه ادامه می‌یابد. مسیر run جدید فقط متعلق به SHA جدید است و backup قبلی همچنان immutable باقی می‌ماند.
