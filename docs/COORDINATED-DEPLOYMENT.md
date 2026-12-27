# ارتقا و بازگشت هماهنگ Linux-MT5

> نسخه v2.1.0: health ابزار mt5 را بررسی می‌کند. ارتقای هماهنگ rc1، rc2 و rc3 با هر ۹ مرحله، بازگشت rc3 به rc2 و سلامت اتصال مجدد دو حساب DEMO در هر مرحله توسط مالک تأیید شد؛ نصب دقیق نسخه نهایی شاهد جداگانه می‌خواهد. rollback فقط helperهای افزوده‌شده model_book.py، catalogue_v2.py و profile_plan.py را در صورت نبود در backup و تطبیق hash فایل جاری با staging حذف می‌کند؛ داده مدل‌ها و حساب‌ها حفظ می‌شوند. در v2.2 پیش از rollback داشبورد را متوقف و مجوز اختیاری sudoers کاتالوگ را حذف کنید؛ فایل‌های dashboard-v2.json و profile-plans-v1.json حفظ می‌شوند. در بازگشت به نسخه a2 امکان تفسیر قفل زنجیره جدید وجود ندارد؛ تغییر حساب/Slot در نسخه قدیمی ممنوع تا بررسی مجدد. در نسخه قدیمی حساب‌های تخصیص‌یافته را حذف یا تغییر ندهید؛ بازگشت به v2.2 نیاز به بررسی تطابق دارد. اعتبارسنجی نامزد جاری و مجوز جداگانه مالک برای تغییر VPS لازم‌اند.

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

`installed-manifest.json` شامل `source_sha`، نسخه برنامه و SHA256 فایل‌های کد غیرحساس است؛ به جای credential، fingerprint منبع **کد** ثبت می‌شود. هر اجرای جدید از A2-0014 در مسیر SHA-namespaced یعنی `/var/lib/linux-mt5-deployment/runs/<SOURCE_SHA>/`، شامل journal، staging، backup و installed-manifest نگهداری می‌شود. journal/backup/manifest قدیمی در مسیر ریشه‌ای legacy حفظ می‌شوند و overwrite نمی‌شوند. ابزار حساب‌های واقعی را شبیه‌سازی یا فعال نمی‌کند.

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

در JSON فرمان `plan`، کلیدهای `roles` **`PROP` و `PERSONAL`** هستند. آرگومان
نقش فرمان‌های ناظر با حروف کوچک است. در VPS مالک، استفاده از `roles.prop`
در فیلتر گزارش باعث `KeyError` شد، درحالی‌که تولید طرح موفق بود. ابتدا schema
را در SHA مورد استفاده بررسی کنید.

پس از تعیین `ADMIN_CHECKOUT` و `APPROVED_SHA` در بلوک قبل، برای گزارش امن
وجود پروفایل و فایل اعتبارنامهٔ رمزگذاری‌شده، همین فیلتر را اجرا کنید.

```bash
clear
(
  set -euo pipefail
  sudo env PYTHONPATH="$ADMIN_CHECKOUT/src" python3 -B -m linux_mt5.ops.coordinated \
    plan --source "$ADMIN_CHECKOUT" --sha "$APPROVED_SHA" |
  python3 -c '
import json, sys
plan = json.load(sys.stdin)
assert plan["read_only"] is True and plan["fresh_install"] is False
for role in ("PROP", "PERSONAL"):
    info = plan["roles"][role]
    profile = info["profile_present"] is True
    credential = info["encrypted_credential_present"] is True
    print(f"{role}: profile={profile}, encrypted_credential={credential}")
    if not (profile and credential):
        sys.exit("Upgrade prerequisite is missing.")
print("Read-only preflight: PASS")
'
)
printf '\a'
printf '\a'
printf '\a'
```

این PASS فقط مربوط به فایل‌های محلی و حالت بررسی بدون تغییر است. برای
ارتقا، شاهد تازهٔ حساب‌ها و مجوز پنجرهٔ نگهداری در مراحل بعد بررسی می‌شوند.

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

## Time Manager upgrade and rollback

مبنای VPS برای این تغییر `10a665ec8d5af86f1a10eee951c5b1ecdf8c3ed6` است. پیش از نصب، با SHA کامل نامزد و checkout تمیز تحت مالکیت root، plan خواندنی همین راهنما را اجرا کنید. CI همان نامزد، تطبیق نسخهٔ نصب‌شده با manifest، نبود عملیات نامعلوم و writer بیرونی، شواهد تازهٔ exposure صفر برای هر دو نقش و مجوز جداگانهٔ مالک لازم‌اند. نصب و فعال‌سازی را از مسیر هماهنگ و با آداپتر همان SHA انجام دهید. ابزارهای VPS که SHA قبلی در آن‌ها ثابت است گزارش نامزد جدید تولید نمی‌کنند.

برای بازگشت، از فرمان هماهنگ بخش ۵ و checkout نامزد نصب‌شده استفاده کنید. در پیش‌بررسی، Coordinator جفت هش‌های مرورشدهٔ Time Manager و Worker از `10a665e` را برای نسخهٔ قبلی می‌پذیرد. سایر فایل‌های محافظت‌شده باید با منبع تطبیق داشته باشند. journal، manifest و hash پشتیبان، لینک‌های systemd، آداپتر، schema و نبود عملیات حل‌نشده باید تأیید شوند. Dry Run روشن و مجوز ورود خاموش بماند. نسخهٔ قبلی دوباره شرط شاهد مستقل UTC را برای ورود اعمال می‌کند. نمونه‌های tick نسخهٔ جدید در فضای جداگانهٔ SQLite باقی می‌مانند.

پس از ارتقا یا Rollback مجاز، manifest همان نسخه، واحدها، مالکیت ترمینال، اتصال و exposure هر دو حساب و Shared Login و داشبورد را بررسی کنید. پس از Reboot مجاز Boot ID تازه و بازگشت خودکار هر دو نقش را دوباره ثبت کنید. آزمون شرط جدید زمان فقط متعلق به نامزد جدید است و [با RPC مشاهده](VPS-STEP-CHECKS.md#time-manager-without-attestation) انجام می‌شود.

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

## A2-0011 — RC9 Migration Compatibility / رویهٔ عملی و کنترل‌شدهٔ A3

**مبنای شواهد:** این تغییرات از الزامات صریح مأموریت A2-0011 استخراج شده‌اند؛ گزارش کامل و raw از VPS مأموریت A3-0012 در این تحویل در دسترس نبود. وضعیت واقعی سرویس‌ها، receiptها، نام terminalها و layout لینک‌های VPS باید پیش از نصب با خروجی A3 تطبیق داده شوند؛ موارد زیر دادهٔ ساختگی از VPS نیستند.

### ۱. پیش‌بررسی بدون توقف

در checkout تأییدشدهٔ root-owned با SHA مجاز، ابتدا `plan` و `recover` را به‌صورت read-only اجرا کنید. `plan.legacy_terminal_receipts` تعداد رسیدهای فاقد `boot_id` یا `runtime_uid` و تعداد phaseهای نامعلوم را نشان می‌دهد، نه هویت تأییدشدهٔ فرایند. برای هر دو نقش، `terminal status` و `diagnose` را مستقل مشاهده کنید؛ عدد PID یا `phase=running` قدیمی مجوز مالکیت نیست:

```bash
ADMIN_CHECKOUT=/opt/linux-mt5-reviewed
APPROVED_SHA="$(git -C "$ADMIN_CHECKOUT" rev-parse HEAD)"
sudo env PYTHONPATH="$ADMIN_CHECKOUT/src" python3 -m linux_mt5.ops.coordinated plan --source "$ADMIN_CHECKOUT" --sha "$APPROVED_SHA"
sudo env PYTHONPATH="$ADMIN_CHECKOUT/src" python3 -m linux_mt5.ops.coordinated recover --source "$ADMIN_CHECKOUT" --sha "$APPROVED_SHA"
# فقط مشاهده از CLI موجود؛ با کاربر runtime:
trade --backend mt5 mt5 terminal status PROP
trade --backend mt5 mt5 terminal status PERSONAL
trade --backend mt5 mt5 terminal diagnose PROP
trade --backend mt5 mt5 terminal diagnose PERSONAL
```

A3 باید `LoadState` و `ActiveState` دقیق واحدهای `linux-mt5-watchdog@PROP.timer` و `@PERSONAL.timer` را با `systemctl --user show -p LoadState -p ActiveState` زیر bus کاربر runtime بسنجد. فقط `LoadState=not-found` همراه `ActiveState=inactive` و return code صفر، نبود معتبرِ timer اختیاری محسوب می‌شود؛ خطای DBus، خروجی ناقص یا وضعیت نامتعارف توقف است، نه «نبود سرویس».

پیش از `quiesced`، `backup_preflight()` زیر همان قفل journal اجرا می‌شود: نبود backup قبلی، سلامت و دسترس‌پذیری ledger، regular بودن فایل‌های configuration/credential، سالم بودن enablement linkهای پروژه، توان خواندن فایل‌های موجود، و فضای آزاد لازم بررسی می‌شود. در صورت شکست، هیچ account observer یا timer خاموش نمی‌شود. آزمون موفق preflight به‌معنی اثبات مستقل نبود exposure در Broker نیست؛ evidence تازهٔ هر دو حساب الزام جداگانه است.

لینک enablement معتبر می‌تواند `../linux-mt5-terminal@.service` یا مسیر مطلق دقیق همان فایل در trusted unit directory باشد؛ مشابه آن برای PROP/PERSONAL watchdog timer و واحدهای بدون instance برقرار است. `source` باید regular file باشد؛ link chain، لینک خارج از پوشهٔ trusted، traversal، نام instance نادرست و symlink در target رد می‌شوند. متن link در manifest بدون تغییر نگهداری می‌شود.

### ۲. رسید قدیمی RC9 بدون Boot ID / runtime UID

1. قبل از مهاجرت وضعیت `terminal status`، `diagnose`، هویت Windows process شامل PID و creation time، terminal path، runtime user، kernel Boot ID، ledger و broker exposure دو حساب را با شواهد مستقل ثبت کنید. نبود Boot ID یا UID در receipt قدیمی یعنی `managed=false`؛ **هرگز `boot_id` یا `runtime_uid` را دستی یا با مقدار حدسی در SQLite پر نکنید**.
2. اگر process در حال اجراست، deployment آن را خودکار adopt/stop/restart نمی‌کند. تا وقتی وضعیت exposure/ownership یا reservation نامعلوم است از تغییر receipt خودداری کنید. فقط پس از کنترل مستقل هویت و مجوز مجزای اپراتور، مسیر رسمی `terminal adopt` برای دقیقاً یک process مشاهده‌شده قابل بررسی است؛ این تصمیم **در این مأموریت نه اجرا و نه به‌صورت خودکار زمان‌بندی** می‌شود.
3. اگر هیچ process مشاهده نشد و ledger و Broker هر دو بی‌خطر بودند، مسیر رسمی `terminal reset` فقط پس از بازبینی A3/اپراتور و کنترل صف عملیات قابل استفاده است؛ reset نیز کار خودکار migration نیست.
4. مهاجرت `safe_migration` فقط `terminal-desired` مفقود را با `desired_running=false` و `autostart=false` ایجاد می‌کند. متن تمامی receiptهای `terminal_processes`، تنظیمات PROP/PERSONAL، رمزهای ciphertext، dry-run، الگوریتم chain و سیاست‌های قبلی بدون تغییر می‌ماند. تست آفلاین `test_legacy_rc9_receipt_inventory_and_migration_never_adopt` این قرارداد و idempotence را می‌سنجد.

### ۳. قطع در میانهٔ RC9 migration

1. **بدون replay خودکار** و بدون پاک‌کردن journal، `recover` را read-only اجرا و stage `inflight` را شناسایی کنید. نویسنده‌ها، ورود جدید و terminal autostart غیرفعال بمانند؛ امکان protective exit و reconciliation باید از مسیرهای ایمن مستقل سنجیده شود.
2. اگر `inflight=migrated` است، با snapshot معتبر مرحلهٔ `backed_up` و SQLite خواندنی، وجود desired-state مفقودِ تکمیل‌شده و **برابری بایت‌به‌بایت مقادیر `path,record` در `terminal_processes` میان backup و ledger فعلی** را بررسی کنید. اگر حتی یک receipt تغییر کرده، احتمال عملیات هم‌زمان یا دستکاری وجود دارد و `MIGRATION_RECEIPTS_CHANGED` مانع تأیید است. اگر تغییرات migration ناقص است، `MIGRATION_MISSING_DESIRED_STATE` مانع ادامه می‌شود.
3. فقط برای مرحله‌ای که پایانش از فایل‌ها/ledger/broker independently اثبات و از نظر A1/A3 تأیید شده است، `recover --confirm-verified --authorize` همان stage را در journal تکمیل می‌کند؛ دوباره اجرا نمی‌کند. این فراخوانی نیازمند maintenance window همان boot و کنترل inactivity است.
4. اگر یک مرحله ناقص، شاهد منقضی، boot تغییرکرده، backup ناسازگار، receipt تغییرکرده یا rollbackِ در حال اجراست، **متوقف** شوید و با A1/A3 مسیر ایزولهٔ بازیابی همان نسخه را بررسی کنید؛ `journal` را دستی ویرایش یا پاک نکنید و به RC9 فاقد safety gates rollback نکنید. هیچ دادهٔ اجرایی، credential، account config، offset، dry-run یا chain record را از backup قدیمی برنگردانید.

آزمون‌های رگرسیون این مسیر (فاقد اتصال Broker و فاقد سفارش):

```bash
python3 -m unittest discover -s tests -p test_coordinated_deployment.py -v
python3 -m unittest discover -s tests -v
python3 scripts/update_handbook.py --check
python3 scripts/file_index.py --check
```

**وضعیت:** این فصل راهنمای آزمایش و اجرای بعدی A3 است، نه گزارش موفقیت مهاجرت واقعی VPS؛ انتشار Stable و VPS deployment در A2-0011 انجام نمی‌شود.


## A2-0012 — backup of terminal credential helpers

The coordinated snapshot and preflight inventories include /etc/polkit-1/rules.d alongside systemd units and the root-managed account adapter. The credential-backed terminal helper units and their exact polkit allowlist are therefore included in maintenance backup/rollback validation; a newly installed allowlist is not silently left behind on rollback.


## A2-0014 — اجرای متوالی بر اساس SHA

هر deployment run مالکیت انحصاری مسیر runs/<SOURCE_SHA> را دارد. Journal، staging، backup، installed-manifest و maintenance-evidence بین دو SHA مشترک نیستند. مسیر legacy ریشه‌ای برای نصب‌های قدیمی حفظ شده است: اگر journal legacy متعلق به همان SHA باشد، همان مسیر قدیمی ادامه می‌یابد؛ اگر SHA متفاوت باشد، فقط در صورت کامل بودن تمام STEPS و خالی بودن inflight اجرای جدید مجاز است و در runs/<NEW_SHA> شروع می‌شود. journal legacy ناقص، inflight یا نامعتبر باعث LEGACY_DEPLOYMENT_REVIEW_REQUIRED یا خطای trust می‌شود؛ ابزار نباید آن را نادیده بگیرد.

برای مهاجرت متوالی، ابتدا plan/recover اجرای قدیمی را با SHA همان اجرا فقط خواندنی بررسی کنید. اگر آن اجرا کامل نیست، قبل از هر تغییر جدید recovery آن را با A1/A3 تعیین تکلیف کنید. اگر کامل است، source checkout جدید و clean را با SHA تازه ارائه کنید؛ Coordinator مسیر مستقل همان SHA را ایجاد می‌کند. فایل‌های قبلی هرگز حذف، جابه‌جا، truncate یا overwrite نمی‌شوند. هیچ دستور rm برای journal، manifest، backup یا evidence در این runbook مجاز نیست.

مسیر اجرای جاری:
- journal: /var/lib/linux-mt5-deployment/runs/<SOURCE_SHA>/journal.json
- backup manifest: /var/lib/linux-mt5-deployment/runs/<SOURCE_SHA>/backup/manifest.json
- installed manifest: /var/lib/linux-mt5-deployment/runs/<SOURCE_SHA>/installed-manifest.json
- maintenance evidence: /var/lib/linux-mt5-deployment/runs/<SOURCE_SHA>/maintenance-evidence.json

برای میزبان legacy، journal و backup قبلی در ریشهٔ /var/lib/linux-mt5-deployment همچنان منبع audit و recovery همان اجرای قبلی هستند.

### a4 execution fence

A coordinated change shares the owner profile supervisor lock. A held execution ticket (including interrupted/paused runs) blocks maintenance; an incomplete deployment journal blocks new execution. Local ledger under the runtime user's state/profile-local is backed up as an independent SQLite database. Its unresolved positions/pairs block the maintenance gate. Rollback to a pre-a4 build before the local ledger exists remains additive; rollback once this ledger exists is explicitly blocked until a compatible migration/rollback contract exists. Never remove the ledger or fence to bypass this gate.

نامزد a10: وجود `profile-broker-owner:` فعال در دفتر بروکر، حتی بین جفت‌معامله‌ها و هنگام خالی بودن exposure، با خطای `PROFILE_BROKER_RESERVED` مانع استقرار و rollback است. قفل را دستی حذف نکنید؛ مسیر عمومی اجرای بروکر هنوز فعال نشده است.

## Shared Login socket and staged-only supersession

نامزد c46dd87 در VPS مالک با BACKUP_SYMLINK_REJECTED متوقف شد. تشخیص دقیق، `/etc/systemd/system/sockets.target.wants/linux-mt5-dashboard.socket` با مقصد معتبر همان دایرکتوری بود. فقط برای همین Socket در پوشهٔ system systemd و parent برابر sockets.target.wants، مقصد نسبی مستقیم یا مطلق دقیق regular پذیرفته می‌شود. symlink chain و مقصد بیرونی و Socketهای دیگر همچنان ممنوع‌اند. Snapshot متن خام پیوند و فایل Socket را ثبت می‌کند. disable، حذف یا تغییر Shared Login انجام نمی‌شود.

رفع این نقص به SHA اجرایی جدید نیاز دارد. قبل از هر عمل روی VPS، مالک SHA جدید و CI و دامنهٔ عمل را تصویب کند. برای run قدیمی namespaced که **فقط staged** دارد، SHA جدید یک action رسمی `supersede-staged` با `--previous-source`، `--previous-sha` و `--authorize` فراهم می‌کند. ابزار با منبع و SHA جانشین اجرا می‌شود. فقط وقتی اجرای قبلی بدون inflight، Backup، مهر، manifest و rollback باشد، و جانشین workspace نداشته باشد، مرحلهٔ staged را با renderer همان منبع قدیمی تطبیق می‌دهد و پس از بررسی توقف سرویس‌ها، Ledger و قفل Profile، Journal قدیمی را با `abandoned_staged: <successor_sha>` ثبت می‌کند. فایل‌های staged و مسیر اجرای قدیمی حفظ می‌شوند. ابزار جانشین را شروع نمی‌کند. قبل از دستور، مالک inventory خالی هر دو نقش را جداگانه با ابزار قبلی احراز می‌کند. این دستور مخصوص حالت قبل از هر تغییر میزبان است. برای run قدیمی دارای مراحل بعدی یا inflight استفاده نمی‌شود.

نسخهٔ جدید Journal پیشروی run متروک را رد می‌کند. از کد قدیمی برای advance آن استفاده نکنید. گیت اجرای Profile نسخهٔ جدید تا ثبت کامل ژورنال همان جانشین و نبود rollback بسته می‌ماند. اگر Rollback به نسخهٔ قبلی انجام شود، اجرای Profile به‌دلیل عدم شناخت فیلد جدید یا نبود قرارداد سازگار همچنان fail-closed می‌ماند و باید جدا بررسی شود. این مسیر تأیید عملیات معاملاتی یا بازگشت خودکار نیست.

### پنجرهٔ Rollback پس از Reboot و نصب دوم همان SHA

برای آزمون نامزد 7344ce4 از Coordinator ابزار نگهداری به‌روز استفاده کنید. پارامترهای `--source` و `--sha` همچنان checkout و SHA نامزد تأییدشده‌اند. `rollback --fresh-rollback-window --evidence` پس از توقف بررسی‌شدهٔ نویسنده‌ها، ناظرها، تایمرها و ترمینال‌ها، شاهد مستقل تازهٔ هر دو حساب را زیر قفل می‌سنجد و مهر پنجرهٔ بازگشت را جداگانه با intent همان عملیات ثبت می‌کند. مهر نصب پیشین دست‌نخورده می‌ماند. سازگاری نسخهٔ قبلی، صحت پشتیبان و تطبیق نسخهٔ نصب‌شده همچنان بررسی می‌شوند.

پس از Rollback کامل و تأیید سلامت نسخهٔ بازگردانده‌شده، `archive-rolled-back --previous-source --previous-sha --authorize` دفتر و پشتیبان نخست را یکجا به `rolled-back/<sha>` منتقل می‌کند. این فرمان تنها با تطبیق نصب بازگردانده‌شده، نبود عملیات نیمه‌تمام و نبود وابستگی journal بازنشسته به این SHA مجاز است. سپس نصب دوم با پنجرهٔ تازه و دفتر جدید در مسیر معمول آغاز می‌شود. بازیابی یا بازنویسی دستی journal، backup و SQLite لازم نیست.

## ارتقای داشبورد تمرینی از 7344ce4

فقط برای نصب فعال `7344ce47c24e1a678b6ce0cb5e9cea76fdd7019d` و checkout مدیریتی پاک هر دو نسخه در `/opt/linux-mt5/review-<sha>`. در Bash ریشه پس از بررسی SHA مقصد، با متغیرهای SHA و SRC متناظر، از `PYTHONPATH="$SRC/src" python3 -B "$SRC/scripts/vps_time_upgrade.py" --approved-dashboard-install "$SHA"` استفاده کنید. شناسهٔ انتشار قبلی را به گزینه‌های قدیمی ندهید. حساب‌ها باید بدون مجوز ورود، با ترمینال مدیریت‌شده، بدون سفارش و موقعیت باشند.

در بازهٔ نگهداری، تمام نویسندگان خارجی را متوقف و دستگاه مستقل را آماده کنید. فقط در این شرایط PAUSE را وارد کنید. پس از توقف دو ترمینال READY را بزنید. برای هر نقش روی دستگاه مستقل حساب، سرور، اتصال و خالی بودن سفارش و موقعیت را تازه بررسی کنید. فقط در صورت تأیید YES بزنید. مجموع زمان بررسی دو نقش ۶۰ ثانیه است. تا پایان عملیات وضعیت را تغییر ندهید. معیار موفقیت ۹ مرحله و تأیید فعال‌سازی همان SHA است. گزارش خصوصی در /root/linux-mt5-reports ثبت می‌شود. در صورت توقف، گزارش و journal را بررسی کنید و فرمان تغییر را تکرار نکنید.

بازگشت فقط پس از نصب کامل و تأییدشده، در پنجرهٔ نگهداری جدید، پس از راه‌اندازی مجدد مجاز میزبان و بررسی مجدد دو حساب امکان بررسی دارد. با همان SRC و SHA مقصد از `PYTHONPATH="$SRC/src" python3 -B "$SRC/scripts/vps_time_upgrade.py" --approved-dashboard-rollback "$SHA"` استفاده کنید. اگر دفتر محلی پروفایل ایجاد شده یا وضعیت تغییر کرده، ادامه ندهید. این فرمان برای بازیابی نصب نیمه‌کاره نیست. داده یا journal را حذف نکنید.
