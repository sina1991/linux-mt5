# نصب و مهاجرت هماهنگ Linux-MT5 — A2-0010 / Stage 10.1.12

وضعیت: **تحویل شاخه آزمایشی، بدون مجوز نصب یا ادغام نهایی**. مرجع توسعه پس از ادغام مصوب Time Manager:
`07f7ce844eae6226fd8d1835de88eefe39edbd9d`.
شاخه `feat/coordinated-deployment` مستقل است. هیچ عملیات VPS، معامله یا انتشار Stable توسط A2 مجاز نیست.

## دامنه و مرزهای ایمنی

- `ops/deployment_policy.py`: خواندن SQLite با `mode=ro`، کنترل وضعیت رزروها، درخواست‌ها، جفت‌ها، موقعیت‌ها، Broker jobs و lifecycle. وجود هر مورد مشکوک موجب توقف است. صرف نبود پوزیشن در دفتر محلی، اثبات نبود exposure در بروکر **نیست**.
- `ops/deployment_journal.py`: ثبت پایدار با `fsync` و lock مستقل؛ هر مرحله دارای `inflight` است. در خطا یا قطع، اجرای مجدد خودکار ممنوع است. rollback نیز نباید بدون تأیید سازگاری انجام شود.
- `ops/coordinated.py`: منبع Git باید دقیقاً SHA مورد تأیید و working tree پاک داشته باشد؛ در عملیات میزبان پوشهٔ منبع باید تحت مالکیت مدیر و بدون قابلیت نوشتن گروه/دیگران باشد. `plan` فقط خواندنی است. `advance` هر بار **یک** مرحله اجرا می‌کند. `staging` در ریشهٔ ایزوله، با renderer واقعی account adapter و قالب‌های unit ساخته می‌شود.
- هر دو حساب **PROP** و **PERSONAL** با مدرک مستقل exposure صفر و هویت احراز‌شده بررسی می‌شوند؛ این مدرک یک attestation اپراتوری است، نه اثبات رمزنگاری‌شدهٔ وضعیت Broker.
- `accounts/*.json`، `credentials/*.cred` (فقط ciphertext)، `bridge.json`، فایل‌های unit و ledgerها در backup محافظت‌شده می‌مانند. offset صفر یا غیرصفر، `dry_run`، `desired_running`، `autostart` و `watchdog_recovery` نباید با profile پیش‌فرض بازنویسی شوند.
- `safe_migration` فقط رکورد **مفقود** `terminal-desired:...` را با `desired_running=false` و `autostart=false` ایجاد می‌کند؛ policy موجود تغییر نمی‌کند، PID/UID/Boot ID و receipt دست‌نخورده هستند. این مهاجرت **adopt** یا `resume` انجام نمی‌دهد.
- حفاظت از protective exit، reconciliation، historical ledger و emergency مستقل باقی می‌ماند؛ هیچ operation معاملاتی در ابزار deployment وجود ندارد.
- مراحل در دو service manager و filesystem اتمیک نیستند؛ backup SQLite فقط snapshot سازگار **هر پایگاه به‌صورت مستقل** است، نه snapshot هم‌زمان چند پایگاه یا Broker. در فاصلهٔ مشاهده و تغییر نیز race بیرونی ممکن است؛ سرویس‌های نویسنده و Terminal user-unitها باید توسط A3 در پنجرهٔ نگهداری کنترل شوند؛ plan/advance در مرحلهٔ عملیاتی در صورت نبود شاهد معتبر inactive/failed بودن واحدهای معاملاتی متوقف می‌شوند.

## ترتیب مراحل پایدار

`staged → quiesced → backed_up → cli_installed → adapter_installed → units_installed → migrated → verified → complete`

`staged` فقط فایل‌های renderer و unitها را در workspace ایجاد می‌کند و مسیر میزبان را تغییر نمی‌دهد. `quiesced` فقط ناظرهای account و تایمرهای watchdog را متوقف می‌کند؛ Terminal process را stop یا kill نمی‌کند. `backed_up` با SQLite online backup و فایل‌های پیکربندی محافظت‌شده انجام می‌شود. `cli_installed` نسخهٔ برنامه را تحت کاربر runtime ارتقا می‌دهد؛ `adapter_installed` فقط از checkout تحت مالکیت مدیر اجرا می‌شود؛ `units_installed` قالب‌های user systemd را منتشر می‌کند. بازگرداندن خودکار monitor و terminal بعد از deployment **ممنوع** است؛ A3 برای هر نقش جداگانه health و policy را بازبینی می‌کند.

`installed-manifest.json` شامل `source_sha`، نسخه برنامه و SHA256 فایل‌های کد غیرحساس است؛ به جای credential، fingerprint منبع **کد** ثبت می‌شود. `journal.json` و backup در مسیر پیش‌فرض `/var/lib/linux-mt5-deployment`، تحت دسترسی محدود، قرار می‌گیرند. ابزار حساب‌های واقعی را شبیه‌سازی یا فعال نمی‌کند.

## Phase A و پیش‌نیازهای A3

پس از مجوز جداگانه A1 برای استقرار، A3 باید منبع را در checkout تحت مالکیت root **خارج از /root غیرقابل‌دسترسی runtime** آماده کند، SHA کامل را ثبت کند، absence of unresolved receipts و pending orders را از Broker به‌صورت read-only تأیید کند و Service/Timer enablement هر دو manager را ثبت کند. برای rollback حتماً نسخه قبل، schema و سازگاری gate زمان/Desired State ثبت شود.

در نمونه‌های زیر `APPROVED_SHA` فقط وقتی مقدار واقعی HEAD شاخه توسط A1 تأیید شد تنظیم شود؛ **کد شاخه جدید تا دریافت مجوز A1 نباید روی VPS نصب شود**.

### ۱. مشاهده بدون تغییر

```bash
clear
ADMIN_CHECKOUT=/opt/linux-mt5-reviewed
APPROVED_SHA="$(git -C "$ADMIN_CHECKOUT" rev-parse HEAD)"
git -C "$ADMIN_CHECKOUT" status --short
git -C "$ADMIN_CHECKOUT" rev-parse HEAD
sudo env PYTHONPATH="$ADMIN_CHECKOUT/src" python3 -m linux_mt5.ops.coordinated plan --source "$ADMIN_CHECKOUT" --sha "$APPROVED_SHA"
sudo systemctl show linux-mt5-account-prop.service linux-mt5-account-personal.service -p ActiveState -p UnitFileState
systemctl --user show linux-mt5-terminal@PROP.service linux-mt5-terminal@PERSONAL.service -p ActiveState -p UnitFileState
```

`plan` حتی اگر بدون ledgers باشد `fresh_install=true` می‌دهد، اما **این خروجی مجوز نصب نیست**. A3 باید وضعیت واقعی Broker و حساب‌های موجود را بررسی کند.

### ۲. مدرک مستقل دو حساب

A3 باید از probe خواندنی و تازهٔ **همان حساب** و terminal process احرازشده استفاده کند؛ صرف دادهٔ JSON یا عدد از ساعت VPS، شواهد قطعی نیست. نمونه ساختار (مقادیر زیر placeholder و غیرواقعی‌اند):

```json
{
  "schema": 1,
  "source_sha": "[APPROVED_FULL_SHA]",
  "captured_at": 0,
  "accounts": {
    "PROP": {"positions": 0, "orders": 0, "identity_verified": true, "fresh": true},
    "PERSONAL": {"positions": 0, "orders": 0, "identity_verified": true, "fresh": true}
  }
}
```

`captured_at` باید زمان واقعی capture با عدم‌قطعیت پذیرفتنی باشد؛ نمونه حداکثر ۶۰ ثانیه اعتبار قراردادی دارد. فایل حاوی هیچ رمز، login یا secret نباشد و فقط توسط administrator قابل خواندن باشد. جمع‌آوری آن باید مستقل از deployment و تحت مجوز A3 باشد. نبود تأیید معتبر یعنی **توقف عملیات**.

### ۳. اجرای مرحله‌ای، پس از مجوز مستقل A1

```bash
clear
ADMIN_CHECKOUT=/opt/linux-mt5-reviewed
APPROVED_SHA="$(git -C "$ADMIN_CHECKOUT" rev-parse HEAD)"
EVIDENCE=/run/linux-mt5-approved-exposure.json
sudo env PYTHONPATH="$ADMIN_CHECKOUT/src" python3 -m linux_mt5.ops.coordinated recover --source "$ADMIN_CHECKOUT" --sha "$APPROVED_SHA"
sudo env PYTHONPATH="$ADMIN_CHECKOUT/src" python3 -m linux_mt5.ops.coordinated advance --source "$ADMIN_CHECKOUT" --sha "$APPROVED_SHA" --evidence "$EVIDENCE" --authorize
```

هر invocation فقط یک گام را ثبت می‌کند. شاهد exposure تازه و مستقل برای هر دو نقش باید درست پیش از `quiesced` فراهم و بررسی شود؛ hash و زمان ثبت آن پیش از توقف observers در `maintenance-evidence.json` مهر می‌شود. در مراحل پس از quiesce، شاهد قبلی فقط گواهی لحظهٔ قبل از قرنطینه است، نه ادعای زندهٔ نبود معامله؛ از اپراتور تکرار غیرممکن جمع‌آوری شاهد با ناظر خاموش خواسته نمی‌شود. فعال شدن دوباره هر writer یا نامعلوم بودن وضعیت Broker مستلزم توقف و بازبینی A3 است؛ هنگام قطع یا خطا **اجرای تکراری کورکورانه ممنوع است**. مرحله `inflight` هرگز خودکار replay نمی‌شود. ابتدا `recover` را بدون تغییر اجرا کنید؛ سپس فقط وقتی A3 مستقلاً ثابت کرد همان مرحله **کامل** شده و گیت ایمنی برقرار است، با `--confirm-verified --authorize` همان مرحله از حیث فایل، hash، schema و وضعیت سرویس به‌طور مستقل اعتبارسنجی و در journal تکمیل می‌شود. در صورت هر اختلاف، مرحله بدون تغییر باقی می‌ماند و باید به A1 ارجاع شود. برای `inflight=rollback` هیچ تأیید خودکار فراهم نیست.

### بازیابی قطع‌شدن بعد از راستی‌آزمایی A1/A3

```bash
clear
ADMIN_CHECKOUT=/opt/linux-mt5-reviewed
APPROVED_SHA="$(git -C "$ADMIN_CHECKOUT" rev-parse HEAD)"
EVIDENCE=/run/linux-mt5-approved-exposure.json
sudo env PYTHONPATH="$ADMIN_CHECKOUT/src" python3 -m linux_mt5.ops.coordinated recover --source "$ADMIN_CHECKOUT" --sha "$APPROVED_SHA"
# فقط با شواهد کامل پایان همان مرحله و مجوز مجدد A1/A3:
sudo env PYTHONPATH="$ADMIN_CHECKOUT/src" python3 -m linux_mt5.ops.coordinated recover --source "$ADMIN_CHECKOUT" --sha "$APPROVED_SHA" --evidence "$EVIDENCE" --confirm-verified --authorize
```

این فرمان مرحله را مجدداً اجرا نمی‌کند؛ تنها اثبات پایان مرحلهٔ قبلاً آغازشده را کنترل می‌کند. برای دو مدیر systemd، نبود اتصال به bus یا ناتوانی تأیید به معنی **توقف** است. هیچ پاک‌سازی خودکار journal، تغییر account، جایگزینی credential، adopt یا reset مجاز نیست.

### ۴. بررسی پس از مهاجرت (هر حساب مستقل)

```bash
clear
export PATH="$HOME/.local/bin:$PATH"
trade --backend mt5 mt5 terminal status PROP
trade --backend mt5 mt5 terminal status PERSONAL
trade --backend mt5 mt5 terminal diagnose PROP
trade --backend mt5 mt5 terminal diagnose PERSONAL
trade --backend mt5 time show PROP
trade --backend mt5 time show PERSONAL
sudo mt5-account health prop
sudo mt5-account health personal
sudo mt5-account status prop
sudo mt5-account status personal
```

از status فقط ادعای سلامت سرویس یا clock مطلق استخراج نکنید. `connected` در گزارش آفلاین deployment عمداً `null` است؛ گواهی مدیریت فرایند، مشاهدهٔ exposure و اتصال Broker باید توسط A3 جدا تأیید شوند.

### ۵. Rollback هماهنگ

```bash
clear
ADMIN_CHECKOUT=/opt/linux-mt5-reviewed
APPROVED_SHA="$(git -C "$ADMIN_CHECKOUT" rev-parse HEAD)"
EVIDENCE=/run/linux-mt5-approved-exposure.json
sudo env PYTHONPATH="$ADMIN_CHECKOUT/src" python3 -m linux_mt5.ops.coordinated rollback --source "$ADMIN_CHECKOUT" --sha "$APPROVED_SHA" --evidence "$EVIDENCE" --authorize
```

Rollback قبل از هر تغییری journal، backup، schema، snapshot hash و وجود Time Manager و Desired State در نسخه قبلی را بررسی می‌کند. بازگرداندن یک نسخه فاقد گیت‌های ایمنی ممنوع است. **بازگشت خودکار فقط پس از تکمیل deployment، سلامت journal و backup، حفظ تطبیق SHA256 گیت‌های ایمنی Time Manager/Desired State در نسخه قبلی، وجود نسخهٔ قبلی همهٔ فایل‌های نصب‌شده و توقف قطعی ناظرها/تایمرها مجاز است.** هر عدم‌قطعیت یا قطع میان مرحله، rollback را fail-closed و نیازمند بررسی A1/A3 می‌کند؛ سرویس‌ها خودکار restart نمی‌شوند. این محدودیت به‌جای ادعای نادرست «rollback خودکار کامل» صریح ثبت شده است. هیچ دیتابیس زنده، credential یا تنظیم offset از snapshot قدیمی به‌صورت خودکار روی دادهٔ جدید overwrite نمی‌شود.

## Phase C — عملیات شواهد زمان

- مقدار پیش‌فرض `clock.evidence_ttl=300s` و `offset_ttl=180s` است. پس از انقضا، ورود Broker باید همچنان fail-closed بماند.
- پیشنهاد observer مستقل: سرویس کم‌اختیار و جدا از hot path که از مرجع UTC مستقل و قابل اعتبارسنجی، timestamp با uncertainty و capture delay دریافت می‌کند؛ در صورت موفقیت با `trade --backend mt5 time attest --reference-utc ... --uncertainty ... --source ...` اعلام می‌کند و برای هر حساب نمونه‌های ascending tick را به‌صورت read-only تازه می‌کند. میانگین‌گیری از ساعت محلی، offset پیکربندی یا صرف active بودن htpdate **هرگز** شواهد مستقل نیست.
- اگر منبع مورداعتماد قابل دسترس نیست یا کیفیت اندازه‌گیری کافی نیست، `CLOCK_EVIDENCE_INVALID/STALE` و `OFFSET_UNVERIFIED` باید مانع ورود باقی بمانند. Diagnostics، simulator، protective exits و reconciliation نباید با clock gate متوقف شوند.
- پیاده‌سازی observer عملیاتی مستقل نیازمند طراحی امنیتی، منبع زمان مشخص، آزمون قطع/اختلاف DST و مجوز جداگانه است؛ **در این مأموریت هیچ منبع UTC قابل‌اعتماد در VPS اثبات نشده است.**

## آزمون‌های آفلاین

```bash
clear
PYTHONPATH=src python3 -m unittest discover -s tests -p test_coordinated_deployment.py -v
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 -m unittest discover -s deploy/accounts -v
python3 scripts/update_handbook.py
python3 scripts/file_index.py
python3 scripts/update_handbook.py --check
python3 scripts/file_index.py --check
```

حساب‌های تست با ciphertext ساختگی و SQLite در temporary directory ساخته می‌شوند. CI آفلاین **جایگزین** آزمون متصل و reboot کنترل‌شدهٔ A3 نیست.

## A2-0009 — دستور کار عملی مهاجرت از RC9 نصب‌شده

**این دستورالعمل صرفاً برای A3 پس از مجوز جداگانه است؛ در مأموریت A2 اجرا نشده است.** مبنای گزارش‌شدهٔ نصب قدیمی RC9 برابر `52c02d2ab6d36076816bcf5736c52be42e89f439` است و باید روی خود VPS مجدداً اثبات شود. از نصب قدیمی مستقیم rollback خودکار به RC9 استفاده نکنید: نسخه‌ای بدون Time Manager و بدون gateهای UTC/Desired State با کد کنونی سازگار نیست و `ROLLBACK_SAFETY_GATES_INCOMPATIBLE` باید مانع بازگشت شود.

1. پیش از هر توقف، با حساب `linux-mt5` وضعیت نصب فعلی، `current/previous`، نسخه CLI، `bridge.json`، `tick_offset_minutes` مستقل هر حساب (از جمله صفر)، `dry_run`، desired state، receipt، reservation، ledgers، systemd `ActiveState` و `UnitFileState` را در یک گزارش محدوددسترسی ثبت کنید. از `/etc/linux-mt5`، `~linux-mt5/.config/linux-mt5`، SQLite از طریق backup API و ciphertext نسخهٔ محافظت‌شده بگیرید؛ رمز را decrypt یا در گزارش چاپ نکنید.
2. **قبل از خاموش‌کردن observer** از هر دو حساب با ابزار read-only مستقل و اتصال تأییدشدهٔ Broker، positions/orders و identity را مشاهده و به همراه زمان و عدم‌قطعیت واقعی در فایل evidence با دسترسی root ثبت کنید. در همان بازه باید writerهای خارجی، سفارش‌های در حال گذر و عملیات نامعلوم متوقف/رفع شوند. اگر حساب قابل مشاهده نیست، deployment متوقف می‌شود. بعد از quiesce دیگر جمع‌آوری evidence از observer خاموش ممکن نیست؛ فقط شاهد مهرشدهٔ قبل از quiesce و تضمین ایزوله‌بودن writers استفاده می‌شود، نه شاهد ساختگی.
3. از checkout ثابت و root-owned با HEAD و وضعیت Git تأییدشده، ابتدا `plan` را اجرا کنید. مرحلهٔ `staged` غیرمعاملاتی است. درست قبل از `quiesced` شاهد تازه (حداکثر ۶۰ ثانیه) بدهید؛ پس از آن مراحل با journal و hash شواهد ثبت‌شده قابل ادامه‌اند، به‌شرط آنکه سرویس‌های معاملاتی خاموش و ledgerها معتبر باشند. هر مرحله فقط یک بار با بررسی خروجی اجرا شود.
4. هنگام snapshot، symlinkهای فعال‌سازی systemd تحت `.wants/.requires` برای فایل‌های پروژه فقط با مقصد معتبرِ همان پوشه ثبت می‌شوند، تغییر یا dereference نمی‌شوند؛ لینک‌های سایر سرویس‌ها نادیده گرفته می‌شوند. هنگام rollback تغییر این لینک‌ها موجب توقف است. `UnitFileState` هر سرویس را قبل و بعد مقایسه کنید.
5. پیش از `units_installed` کاربر runtime باید bus فعال داشته باشد. `loginctl show-user linux-mt5 -p RuntimePath -p Linger` و `runuser -u linux-mt5 -- env XDG_RUNTIME_DIR=/run/user/$(id -u linux-mt5) DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$(id -u linux-mt5)/bus systemctl --user show-environment` باید موفق باشد؛ اگر نیست، متوقف شوید و از طریق تغییر خودکار linger یا راه‌اندازی سرویس عبور نکنید.
6. بعد از نصب، `health` باید hash تمام فایل‌های Python CLI، `trade`، `mt5-admin`، systemd unitها و account adapter واقعی را با سورس بررسی کند. `local_checks_passed=false` مانع تکمیل مرحلهٔ `verified` است. این آزمون اتصال Broker یا صحت UTC را تأیید نمی‌کند.
7. در پایان A3، `time show PROP` و `time show PERSONAL` را مستقل بخوانید؛ در صورت نبود UTC مستقل `clock_health=unknown` قابل قبول برای diagnostics/simulation است ولی **هیچ new entry** مجاز نیست. `time offset` را صرفاً بنا به تصمیم اپراتور و بدون تغییر خودکار استفاده کنید؛ `120` فقط candidate است.

**بازیابی ناسازگار RC9:** اگر ارتقای CLI یا adapter قطع شد، journal/backup را نگه دارید، سرویس‌های writer و ورود جدید را غیرفعال نگاه دارید و از `recover` برای تشخیص مرحلهٔ ناقص استفاده کنید. تنها در صورت اثبات نصب کامل همان مرحله، `--confirm-verified` مجاز است؛ در غیر این صورت A1/A3 باید با یک محیط بازیابی ایزوله، مسیر سازگار جدید یا بازسازی کنترل‌شدهٔ CLI و adapter را طراحی کند. بازگرداندن داده‌ها، receipt، credential، offset یا desired state به snapshot قدیمی و راه‌اندازی خودکار معامله ممنوع است. `rollback` مکانیکی به RC9 قبلی راه‌حل امن نیست.

```bash
# صرفاً مشاهده (در آینده، بعد از checkout و تأیید A1/A3)
git -C /opt/linux-mt5-reviewed rev-parse HEAD
git -C /opt/linux-mt5-reviewed status --short
id linux-mt5
loginctl show-user linux-mt5 -p RuntimePath -p Linger
sudo systemctl show linux-mt5-account-prop.service linux-mt5-account-personal.service -p ActiveState -p UnitFileState
```

## A2-0010 — سازگاری unit instance و اعتبار maintenance window

- قالب‌های systemd در پوشهٔ user systemd و system units ثابت می‌مانند. لینک فعال‌سازی `linux-mt5-terminal@PROP.service` یا `linux-mt5-terminal@PERSONAL.service` تنها زمانی پذیرفته می‌شود که در پوشهٔ `.wants`/`.requires` قرار گرفته و مستقیماً و نسبی به `../linux-mt5-terminal@.service` (فایل regular همان پوشه) اشاره کند. همین قاعده برای `linux-mt5-watchdog@PROP.timer` و `linux-mt5-watchdog@PERSONAL.timer` و template `linux-mt5-watchdog@.timer` اعمال می‌شود. هیچ link خارج از پروژه، مسیر مطلق، escaping، chain یا symlink target دنبال نمی‌شود؛ لینک‌های متعلق به سایر سرویس‌ها نادیده گرفته می‌شوند.
- manifest مقصد خام link را ثبت می‌کند. Snapshot هیچ enablement فعالی را حذف، disable یا بازنویسی نمی‌کند؛ rollback/recovery تغییرات غیرمنتظره در link را متوقف می‌کنند.
- هنگام `quiesced`، اعتبار evidence مستقل دو حساب با TTL حداکثر ۶۰ ثانیه، بعد از اخذ exclusive deployment journal lock و قبل از ثبت مرحلهٔ inflight و توقف observers مجدداً بررسی می‌شود؛ خطای شاهد منقضی یا نامعتبر مانع هرگونه توقف service است.
- seal ثبت‌شده با schema 2 دارای `source_sha`، `boot_id` واقعی Kernel، hash محتوای همان evidence، `captured_at`، `maintenance_started_at` و شناسهٔ مرحلهٔ journal است. ادامهٔ مراحل فقط در همان boot و پنجرهٔ نگهداری حداکثر ۲۴ ساعت مجاز است و وضعیت writerها در هر گام همچنان fail-closed بررسی می‌شود. مهر قدیمی schema 1 بدون Boot ID معتبر قابل قبول نیست. این مهر اثبات وضعیت Broker پس از خاموش‌شدن observers نیست.
- اگر reboot، گذشت زمان پنجره، قطع ارتباط، تغییر ابهام‌آمیز سرویس یا `inflight` حل‌نشده رخ دهد، ادامهٔ خودکار ممنوع است. `recover` فقط پس از شواهد مستقل جدید و تصمیم A1/A3 قابل پیگیری است؛ هیچ ساختگی‌کردن evidence یا ازسرگیری خودکار معاملات مجاز نیست.

**دامنه:** بدون طراحی تازهٔ Time Manager، اتصال Broker، استقرار VPS، merge و اجرای سفارش.
