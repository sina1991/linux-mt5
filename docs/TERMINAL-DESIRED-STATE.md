# مدیریت مستقل وضعیت مطلوب ترمینال — A2-0006

این توسعه از SHA مصوب `1979cb37698f4338aa5798927d43e78bbaf7f871` روی `feat/terminal-desired-state` انجام شده است. ادغام در توسعه تا `bc09371` انجام شد. نصب VPS مجاز نیست. Stage 6 ناقص و محفوظ و Clock Health خارج از دامنه است.

## مدل و مرزها

برای هر مسیر executable نرمال‌شده، SQLite در جدول موجود states با کلید `terminal-desired:<path>` رکورد نسخه 1 را نگه می‌دارد. جدول `terminal_processes` همچنان فقط receipt فرایند و هویت runtime/UID/PID/creation time/boot/path است. سیاست‌ها به account.enabled، dry_run، monitor/autostart حساب یا enablement واحد systemd تبدیل نمی‌شوند. هیچ قفل مشترک PROP/PERSONAL نیست؛ ترتیب قفل همان executor سپس transport است. همه تغییرهای intent و dispatch lifecycle زیر همین دو قفل‌اند؛ تغییر سیاست با event durable ثبت می‌شود. هیچ معامله یا تغییر Chain انجام نمی‌شود.

| فیلد | معنا | پیش‌فرض رکورد جدید |
|---|---|---|
| enabled | مجاز بودن عملیات شروع و attach | true، به‌تنهایی مجوز شروع نیست |
| desired_running | قصد دائمی اپراتور برای اجرا | false |
| autostart | اجازه اجرای خودکار در بوت/شروع واحد | false |
| watchdog_recovery | اجازه بازیابی علاوه بر --recover و بودجه قبلی | true؛ بدون desired_running هیچ بازیابی مجاز نیست |
| hold_boot / hold_reason | منع موقت تا بوت بعدی یا resume صریح | null |
| status / managed / lifecycle_status | مشاهده واقعی فرایند و مالکیت، مستقل از intent | از inventory؛ نه اتصال Broker |

`source=unconfigured` یعنی سیاست ثبت نشده؛ `legacy_stop` یعنی receipt قدیمی صراحتاً stop ثبت کرده است؛ `persisted` رکورد مستقل موجود است. missing، legacy running، boot نامعتبر، identity نامعتبر و رسید نامعلوم هرگز مجوز شروع/attach خودکار نیستند. PID زنده یا Broker healthy جایگزین مجوز نیست. بررسی process و API attach-only همچنان محدودیت‌های STARTUP-COORDINATION.md را دارد.

## جدول انتقال

| رویداد/فرمان | enabled | desired_running | autostart | recovery | hold | عملیات فرایند |
|---|---|---|---|---|---|---|
| رکورد مفقود/legacy running | true پیش‌فرض | false | false | true ولی غیرمؤثر | ندارد | خودکار ممنوع؛ resume صریح پس از بررسی |
| legacy explicit stop | true پیش‌فرض | false | false | true ولی غیرمؤثر | ندارد | توقف محفوظ |
| start یا resume موفق و managed | باید true باشد | true | حفظ | حفظ | پاک | ایجاد قطعی یا اتصال به هویت managed موجود؛ adopt خودکار ممنوع |
| stop دائمی | حفظ | false | حفظ | حفظ | پاک | فقط پس از exposure و reservation checks؛ unknown رد |
| stop --temporary | حفظ | حفظ | حفظ | حفظ | Boot ID جاری / temporary | توقف امن؛ recovery و attach همان بوت ممنوع |
| stop --shutdown | حفظ | حفظ | حفظ | حفظ | Boot ID جاری / shutdown | توقف امن؛ stop قدیمی دستی بازنویسی نمی‌شود |
| restart صریح | باید true باشد | پس از موفقیت true | حفظ | حفظ | restart تا موفقیت | ابتدا توقف امن سپس شروع قطعی، در pending/unknown بدون شروع |
| enabled off | false | حفظ | حفظ | حفظ | حفظ | فقط inventory خالی و receipt قطعی؛ فرایند زنده خودکار کشته نمی‌شود |
| enabled on | true | حفظ | حفظ | حفظ | حفظ | هیچ ایجاد مستقیمی ندارد |
| autostart on/off | حفظ | حفظ | تغییر | حفظ | حفظ | هیچ ایجاد مستقیمی ندارد |
| recovery on/off | حفظ | حفظ | حفظ | تغییر | حفظ | هیچ ایجاد مستقیمی ندارد |
| reboot با Boot ID جدید | حفظ | حفظ | حفظ | حفظ | hold قبلی غیرمؤثر | شروع خودکار فقط اگر enabled + desired_running + autostart و lifecycle runtime معتبر و receipt قطعی |
| crash | حفظ | حفظ | حفظ | حفظ | حفظ | watchdog فقط current-boot managed receipt + enabled + desired_running + recovery + --recover + بودجه و بدون hold |
| unknown/ambiguous/unmanaged | حفظ | حفظ | حفظ | حفظ | حفظ | هیچ adopt/restart خودکار؛ receipt و reservation حفظ |
| adopt صریح | حفظ | حفظ | حفظ | حفظ | حفظ | فقط مالکیت فرایند موجود؛ مجوز resume مستقل |
| reset صریح | حفظ | false | حفظ | حفظ | پاک | فقط inventory خالی و local checks؛ نیاز به resume صریح |

توقف ناموفق به علت exposure یا reservation هیچ تغییر intent نمی‌دهد. intent پیش از dispatch توقف ولی پس از بررسی exposure ثبت می‌شود؛ اگر پاسخ توقف نامعلوم باشد، intent محفوظ، receipt نامعلوم و شروع خودکار ممنوع است. `--skip-exposure-check` همان override صریح قبلی است و هرگز reservation یا unknown محلی را دور نمی‌زند. هنگامی که ترمینال از قبل ناپدید شده، local checks بدون initialize انجام می‌شوند؛ نبود process دلیل نبود پوزیشن Broker نیست.

## CLI (فقط MT5؛ این‌ها مثال برای محیط مجاز هستند)

```bash
trade --backend mt5 mt5 terminal status PROP
trade --backend mt5 mt5 terminal diagnose PROP
trade --backend mt5 mt5 terminal enabled PROP show
trade --backend mt5 mt5 terminal autostart PROP show
trade --backend mt5 mt5 terminal recovery PROP show

# فقط با مجوز اپراتور و پس از بررسی exposure:
trade --backend mt5 mt5 terminal enabled PROP on
trade --backend mt5 mt5 terminal autostart PROP on
trade --backend mt5 mt5 terminal recovery PROP on
trade --backend mt5 mt5 terminal resume PROP
trade --backend mt5 mt5 terminal stop PROP --temporary
trade --backend mt5 mt5 terminal resume PROP
trade --backend mt5 mt5 terminal stop PROP
# terminal start PROP همچنان شروع صریح است؛ resume مالکیت managed را الزامی می‌کند.
```

برای PERSONAL مستقل تکرار شود. `enabled off` پس از توقف امن است، نه فرمان kill. `autostart off` یا `recovery off` فرایند جاری را نمی‌بندد. `watchdog PROP --recover` همچنان مجوز جداگانه اجرای recovery لازم دارد. systemctl enable/disable و mt5-admin service enable/disable فقط enablement unit را تغییر می‌دهند. Account monitor و dry_run بدون تغییر هستند.

فرمان `mt5 terminal release --role personal --confirm-quiesced` و دکمهٔ **Release terminal** در داشبورد محلی، توقف کنترل‌شدهٔ همان نقش را اجرا می‌کنند. این عمل binding حساب یا دادهٔ ثبت‌شده را تغییر نمی‌دهد. پیش از اجرا، نویسنده‌ها، ناظر و watchdog باید طبق روال نگهداری متوقف باشند.

## systemd و reboot

User manager: ExecStart اکنون `start %i --require-managed --autostart` و ExecStop اکنون `stop %i --shutdown` است. systemd start/restart از start policy عبور می‌کند؛ برای رفع hold در همان بوت یا stop دائمی، ابتدا resume صریح CLI لازم است. systemctl stop از دید lifecycle توقف service-scoped مانند shutdown است؛ برای توقف دائمی از CLI stop استفاده شود. systemd دلیل توقف واحد را به صورت قابل اتکا در ExecStop تعیین نمی‌کند؛ همه ExecStopها عمداً intent دائمی را حفظ می‌کنند. در همان بوت hold مانع watchdog/auto-start است. در بوت جدید، autostart همچنان باید روشن باشد و unit نیز باید طبق سیاست اپراتور enabled باشد. نتیجه skipped در ExecStart موفقیت command است، نه شاهد وجود فرایند؛ unit oneshot ممکن است active/exited باشد ولی process missing است. account monitor همان gate مشترک را دارد و receipt جاری managed لازم است. shutdown اجباری سیستم خارج از کنترل lifecycle است؛ هیچ تضمین توقف امن OS با exposure زنده ادعا نمی‌شود.

## مهاجرت و Rollback

1. پس از تأیید A1، از checkout دقیق و مورد تأیید استفاده کنید. پیش از هر نصب، از SQLite با `mt5-admin backup` و تنظیمات، نسخهٔ CLI، root adapter و unitهای user/system نسخه پشتیبان محافظت‌شده بگیرید. هیچ credential منتشر نشود.
2. diagnose هر نقش، وضعیت enablement، boot identity، exposure/pending، reservation/unknown و dry_run را ثبت کنید. اگر exposure یا ابهام وجود دارد، عملیات نگهداری را متوقف کنید. نمونه‌های راهنمای STARTUP-COORDINATION.md برای محیط مجاز معتبرند.
3. ناظرها و تایمرهای همان نقش را طبق مجوز متوقف کنید؛ terminal unit قدیمی ExecStop دائمی دارد و نباید کورکورانه stop شود. CLI، واحدها و adapter را هماهنگ از checkout مورد تأیید و root adapter را از checkout تحت مالکیت مدیر نصب کنید. هر دو manager daemon-reload و وضعیت unitها را بررسی کنید.
4. مهاجرت lazy و fail-closed است: ساخت رکورد با policy switches یا resume صریح؛ نبود داده یا legacy running را به desired_running=true تبدیل نمی‌کند. اگر فرایند قدیمی stale/unmanaged است، تنها پس از تایید جداگانه هویت می‌توان adopt کرد و سپس resume صریح. برای legacy stop، حتی روشن‌کردن autostart به تنهایی اجازهٔ شروع نمی‌دهد. هیچ lock یا receipt دستی پاک نشود. reset فقط پس از inventory خالی و رفع ابهام با مجوز.
5. برای هر نقش که اپراتور مجاز دانسته، policyها را صریح تنظیم کرده و resume انجام دهید؛ سپس systemd unit مربوطه و monitor و timer قبلاً مجاز را جداگانه فعال کنید. در همان بوت status/diagnose و health/status ناظر را جدا بررسی کنید. reboot فقط با مجوز A1؛ سه سناریوی persistent stop، temporary stop و shutdown معمول با دو نقش مستقل و بدون سفارش کنترل شود.
6. Rollback CLI به تنهایی کافی نیست. ناظرها و timerها را در پنجره مجاز متوقف و نسخه هماهنگ CLI، adapter و unitها را از backup برگردانید. نسخه قبلی desired-state را نمی‌خواند و systemd قدیمی می‌تواند stop دائمی را نادیده بگیرد؛ پیش از rollback، autostart واحدها و watchdog را طبق مجوز مسدود نگه دارید، وضعیت desired و receiptها را ثبت کنید و هیچ DB/lock/receipt را پاک نکنید. اگر exposure یا unknown وجود دارد، نسخه قدیمی را فعال نکنید تا A1 تصمیم بگیرد. rollback خودکار به سیاست قدیمی امن تلقی نمی‌شود.

## آزمون

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -p test_terminal_desired_state.py -v
PYTHONPATH=src python3 -m unittest discover -s tests -v
python3 scripts/update_handbook.py
python3 scripts/file_index.py
python3 scripts/update_handbook.py --check
python3 scripts/file_index.py --check
```

تست reboot با boot identity جدید و بازگشایی SQLite، تست concurrency با فرایندهای مستقل Linux، flock واقعی و inventory ساختگی انجام می‌شود. آزمون actual Wine/MT5 و reboot VPS در این مأموریت انجام نمی‌شود. نتیجه CI دقیق هر SHA در تحویل A2 گزارش شود.


## A2-0012 — Credential-backed user-unit lifecycle

The terminal user unit no longer receives either account password through PassEnvironment. Its ExecStart and ExecStop request one of four fixed root-managed system units (linux-mt5-terminal-{start,stop}-{PROP,PERSONAL}.service). A narrow polkit rule authorizes the linux-mt5 service user to start only those exact units; it does not grant arbitrary systemd management. Each system unit is root-owned, runs the credential adapter as the unprivileged account user, and receives exactly one host-encrypted account credential with LoadCredentialEncrypted. The adapter reads only CREDENTIALS_DIRECTORY, places the value in the short-lived CLI child environment, suppresses child output, and never puts the secret in arguments or logs.

Both start and stop still call the supported trade --backend mt5 mt5 terminal lifecycle commands. Start retains --require-managed --autostart; stop retains --shutdown. Therefore process identity, exposure checks, local reservation/unknown checks, persistent operator intent and current-Boot hold semantics remain owned by the existing lifecycle implementation. Missing credential, polkit authorization, display or CLI readiness fails the helper action; it does not bypass the exposure gate. The helper units are not enabled at boot and do not initiate broker orders.

The root installer renders the two helper units per role and the polkit allowlist, verifies destinations, and reloads the system manager. Offline tests cover rendering, exact polkit scope, credential-to-CLI separation and user-unit wiring. A3 must still verify the installed unit graph and actual stop/restart behavior on the target Ubuntu/systemd/polkit versions before installation is approved.
