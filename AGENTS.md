# Linux MT5 — استاندارد توسعه

## ۱. مرجع
GitHub و تاریخچهٔ sina1991/linux-mt5 مرجع هستند. A1 مالک تصمیم است؛ A2 در همین محیط مسئول تحلیل، طراحی، کد، آزمون، CI، مستندات، ثبت و انتشار پس از تأیید است. A3/A4 مستقل نداریم؛ نصب و تأیید VPS با مالک است. ZIP فقط برای پشتیبان یا توزیع مستقل استفاده شود.

## ۲. شروع
ابتدا git remote -v، git branch --show-current، git status --short و git log -3 --oneline را بررسی کن. پس از این فایل، docs/PROJECT_STATE.md، فهرست docs/AGENT_HANDBOOK.md و فصل مرتبط، docs/TASKS.md و git diff را بخوان. وابستگی‌ها را از docs/MODULES.md پیدا کن. فقط مسیرهای مرتبط را باز کن. در تغییر حساس کد و آزمون را شخصاً بررسی و راهنمای قدیمی را اصلاح کن.

## ۳. اسناد
README.md نقطه ورود کاربر و docs/AGENT_HANDBOOK.md راهنمای فنی است. فهرست استاندارد در docs/FILE_INDEX.md و پیوندهای README قرار دارد. از ایجاد نسخه‌های موازی یک سند خودداری کن.

## ۴. دفترچه
فصل‌های هدف، معماری، کلاس‌ها و توابع، ورودی و خروجی، قرارداد، داده، CLI، تنظیمات، وابستگی، خطا، سیاست، نصب، تست، نسخه و کارهای باز را همگام نگه دار. زمان و SHA شواهد عملی را از HEAD جاری جدا کن.

## ۵. مصرف زمینه
از diff و جستجوی هدفمند استفاده کن. فایل بدون تغییر را دوباره نگیر. بخش مورد نیاز را ویرایش کن. از بارگذاری باینری، وابستگی، لاگ کامل و گزارش تکراری بپرهیز. دانش ماندگار را به سند منتقل کن. دامنهٔ آزمون و ایمنی را برای صرفه‌جویی کاهش نده.

## ۶. چرخه
۱ هدف و محدودیت، ۲ اسناد، ۳ دامنه و وابستگی، ۴ طراحی سازگار، ۵ پیاده‌سازی، ۶ تست مستقل و رگرسیون، ۷ اسناد و نمایه‌ها، ۸ کامیت روشن، ۹ دستور نصب و سلامت، ۱۰ تأیید پس از خروجی واقعی کاربر. آزمون اجرا‌نشده همراه دلیل و فرمان اجرای آن گزارش شود.

## ۷. Git
شاخهٔ مستقل برای تغییر عمده، PR در صورت نیاز و Tag فقط برای نسخهٔ پایدار تأییدشده. تغییر نامرتبط، حذف بی‌دلیل قابلیت، انتشار اسرار و بازنویسی بدون مجوز ممنوع. SHA واقعی را پس از ثبت بررسی کن. راه بازگشت را حفظ کن.

## ۸. VPS
docs/DEPLOYMENT.md را با نسخه منطبق کن. پیش از تغییر شاخه، وضعیت کار محلی و سرویس را ببین. وابستگی، پشتیبان، migration، restart محدود، سلامت و rollback را در صورت نیاز مستند کن. سرویس نامرتبط تغییر نکند.

## ۹. سازگاری
تأثیر تغییر قرارداد، پایگاه، مرز ماژول و حذف فایل را روی مصرف‌کنندگان بررسی کن. تغییرها کوچک، مستقل، قابل آزمون و برگشت‌پذیر باشند. CLI مستقل را حفظ کن.

## ۱۰. گزارش اجباری
وضعیت تکمیل/ناقص/مسدود، مخزن، شاخه، نسخه، SHA واقعی، تغییرات، مسیر فایل‌ها و دلیل، تست اجراشده و نشده، اسناد، محدودیت‌ها، فرمان دقیق نصب و سلامت، بازگشت و گام بعد را ارائه کن.

## ۱۱. شواهد
Codex و RTK اختیاری‌اند. اجرای واقعی VPS از CI و آزمایش محلی جداست. هیچ مرحله‌ای را بدون شاهد تأیید نکن.

## قواعد اختصاصی پروژه

- Communicate in Persian. Technical symbols and source code remain English.
- Read README.md, docs/ARCHITECTURE.md and docs/contracts.md before changes.
- Support simulator and MT5 bridge backends. Account type is user-selected and must not be an execution gate.
- Preserve identity, Terminal assignment and broker permissions for every account type.
- Developing broker I/O does not authorize executing trades in a user account or changing VPS services.
- Preserve the eight CLI units, versioned JSON contracts, account identity and unique assignment.
- Every entry must go through Risk, including direct CLI. Closing is a separate path.
- Preserve persistent request receipts. Unknown execution must never trigger automatic resend.
- Legacy signal provenance and immutable fixtures are documented in docs/legacy-signals.md. Preserve contrarian Prop direction for Immediate and momentum direction for Spike.
- Keep historical clock overrides in pure generation only. Dispatch must recheck current signal freshness and the entry session.
- Pair execution is non-atomic. Keep review/reservation state when either leg is uncertain.
- Keep operator-observed phase books separate from verified broker receipts. Phase Preview is a policy calculation and must never authorize orders by itself.
- Keep runtime dependencies standard-library-only for the simulator. No credentials in files, logs or arguments.
- Run PYTHONPATH=src python3 -m unittest discover -s tests -v after behavior changes.
- Update README, docs and CHANGELOG for changed behavior; report local tests separately from live MT5 tests.
- Source migration reference and remaining work are in docs/legacy-baseline.md and docs/roadmap.md.

- Update docs/AGENT_HANDBOOK.md on every release and behavior change; maintain the narrative and regenerate the API index with python3 scripts/update_handbook.py. CI checks the index with --check.
- Pair V2 is a release candidate. Keep v1 compatibility, and never describe fake broker tests as live MT5 verification.

## Mandatory modularity for every task
- Preserve independent responsibilities in every implementation, fix, test and documentation update. Keep orchestration, pure policy, accounting, reporting, storage and broker adapters separate.
- Exchange explicit contracts. Keep CLI routing thin. Never import an orchestration layer from a lower layer. Keep tracking read-only and usable with no trading runtime or credentials.
- Test each changed component independently and exercise affected integrations. Update the dependency map and tests/test_module_boundaries.py whenever the architecture changes.
- Keep strategy signal-only independent of all trade execution, reservation and phase mutations. Manual side selection is display-only.
- Respect per-account dry_run at the transport boundary. Default V2 previews both legs if either is protected. Only explicit chain account routing can dispatch to the unprotected leg. Preserve paper-only fail-closed checks and never promote simulated P&L to broker evidence. Keep saved previews and manual comparisons outside execution and settlement ledgers.
- Start with docs/REMAINING-STAGES.md and refresh it alongside the handbook on every update. Keep offline checks, Ubuntu deployment and connected demo evidence separate.
- Read docs/NEXT-AGENT.md and docs/RC6-OPERATIONS.md. Refresh the handoff on each update. Keep peer decisions in units/pair_supervisor.py outside both account controllers. Preserve native brackets, independent normal exits, durable emergency gates and explicit synchronized compatibility.
- Keep RC7 manual observation opt-in, read-only at the MT5 boundary and isolated from pair decisions and phase settlement. Update docs/RC7-MANUAL.md and tests/test_manual.py for changes.
- Keep timing outside receipt keys, preserve database durability and test old-ledger migration and recovery. Report simulator and connected measurements separately in docs/RC8-LATENCY.md.

- Terminal startup and account monitoring share per-terminal lifecycle coordination; observers must verify managed current-boot identity before initialize. Never adopt/reset stale or unknown records automatically. See docs/STARTUP-COORDINATION.md.

- Time Manager is an operational CLI outside the eight trading units. Preserve explicit tick offsets (including zero), distinguish source conventions, require independent current UTC evidence and validated per-symbol advancing ticks before new broker entries, and never time-gate protective exits or reconciliation. No network clock query on dispatch. See docs/TIME-MANAGER.md.
- Keep per-terminal desired state independent of process ownership, account switches and systemd enablement. Automatic launch requires explicit persisted intent; missing or uncertain state fails closed. Service shutdown must preserve persistent operator intent. See docs/TERMINAL-DESIRED-STATE.md.

- A2-0008: Time Manager integration is approved and fast-forwarded to development at 07f7ce844eae6226fd8d1835de88eefe39edbd9d. Coordinated deployment is a separate unmerged branch. Read docs/COORDINATED-DEPLOYMENT.md. Do not retry an interrupted phase automatically, do not overwrite explicit account offsets, preserve reservations/unknown receipts, and require independent PROP/PERSONAL exposure evidence before any host mutation. No VPS actions by A2.

- Terminal user units must use the fixed credential-backed system start/stop helpers. Keep host-encrypted LoadCredentialEncrypted, exact polkit unit allowlists, and the CLI lifecycle/exposure/boot-scope gates; never restore password PassEnvironment or plaintext credential files. Validate helper units and installer rendering offline.

- A2-0020: v1.0.0 immutable; develop/v1.0.1 fresh-install candidate. Read docs/FRESH-INSTALL.md. Do not tag stable before actual fresh VPS installation and reboot evidence.

- A2-0026: v2.0.0 Stable Core reference; do not rewrite stable tags. Develop v2.1.x unified CLI independently from existing management/execution; v2.2.x dashboard consumes the same contracts and must not enter the execution hot path. Benchmark P50/P95/P99/max, CPU/RSS and distinguish internal latency from broker/network. Keep entry authorization off and UTC gate closed until separate evidence and authorization.
