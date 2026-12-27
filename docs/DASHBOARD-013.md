# 013 — بررسی حساب واقعی در داشبورد دسکتاپ

مرجع تصویری فایل مالک `013.html`، SHA-256:
`52b0c4dbf1e45ab625a15b2187dcc5b3f5ee73178c473ac37a4cd2b90359719e`.
مسیر مستقل `/linux-mt5/013.html` با همان ساختار، CSS و انتخاب‌گر تم و یک پروفایل Yellow (کلید داخلی سابق). برای CSP، CSS و JS خارجی شده‌اند. مسیرهای قبلی، login، core و helper خصوصی تغییر نکرده‌اند. مرحلهٔ فعلی فقط بررسی اتصال حساب است؛ نسخهٔ نهایی معاملاتی نیست.

## پذیرش مرحلهٔ اول

1. مالک در نامزد احراز هویت می‌کند و لینک بالا را باز می‌کند؛ `Account Review` باید دیده شود.
2. در Accounts روی + Add Broker کلیک کند. Name/Type/Server/Login و password را فقط در فرم HTTPS خصوصی وارد کند. POST موجود `/linux-mt5/api/accounts` با action=add، revision و فیلدهای فرم به helper فعلی می‌رود. نتیجهٔ ثبت، اتصال بروکر نیست.
3. از Full یا کشیدن کارت انتخاب شده روی PROP یا PERSONAL، دستور واقعی `mt5 account select <number> <role>` نمایش داده می‌شود. هیچ API rebinding در overlay فعلی وجود ندارد؛ مالک باید مسیر CLI و تمام تاییدهای موجود را اجرا کند. انتخاب CLI ترمینال/observer موجود را مدیریت می‌کند و سفارش ارسال نمی‌کند. اگر خطای writer/exposure/permission/account reference دریافت شد، توقف و بررسی؛ دور زدن ممنوع.
4. Refresh: فقط وقتی snapshot حساب و مالکیت ترمینال و هویت binding همگی verified/fresh باشند، Balance/Equity در کارت نمایش داده می‌شود. مبلغ نامعلوم جایگزین صفر نمی‌شود. نقش دیگر را مستقل بررسی کنید.
5. بدون Start Chain، Stop Engine، تغییر dry_run یا ارسال سفارش، نتیجه را با خود MT5 مقایسه کنید؛ فقط PASS/PENDING/BLOCKED، بدون شماره حساب، password یا داده مالی در گزارش عمومی.

کنترل‌های خارج از محدودهٔ اتصال حساب اجازهٔ POST ندارند؛ Planned Trades/Session sample و Simulator قرارداد عملیاتی موتور نیستند. هیچ پذیرش بصری/اتصال زنده ادعا نمی‌شود تا مالک آزمایش کند. در نسخهٔ مرورگر محلی تست synthetic در `tests/013_browser_check.js` قابل اجرا است؛ آزمون مرورگر به Chromium نصب‌شده نیاز دارد.

## نصب و برگشت

نامزد 013 از همان installer مستقل Login 27-15 استفاده می‌کند؛ برای تعویض overlay نصب‌شده ابتدا remove مطابق راهنمای Login (فقط با مالک و idle checks)، سپس plan و install با SHA کامل این نامزد. Projects را accept نکنید. اگر نصب یا بررسی ناموفق بود، remove و نصب مجدد نامزد قبلی با SHA کامل `4145f8dc8f2bebace5a95cb450fdceda18dea1c5`. Backend حساب و مجوزها بدون تغییر باقی می‌مانند.

تم پیش‌فرض 013: Old Style UI Kit Light. در صورت عدم مجوز مالک یا خرابی catalogue، Add Broker قابل مشاهده ولی غیرفعال است و علت مشخص در کارت و Retry account access نمایش داده می‌شود. نصب نسخهٔ اصلاحی با `review_013.py` در Login و accept صریح مالک، تنها اسلات Linux-MT5 013 را در Projects منتشر می‌کند.

## واگذاری محدود ثبت حساب بروکر

در Shared Login، مالک قبلی همچنان اختیار کامل API را با همان actor و Origin دارد. `MT5_ACCOUNT_DELEGATES` فقط از پیکربندی root-owned سرویس پذیرفته می‌شود. شناسهٔ واقعی احرازشدهٔ کاربر (یک header یکتا) باید مطابق allowlist باشد؛ داشتن نقش Admin به تنهایی کافی نیست. status فیلد `account_management_scope` را با owner/broker/none ارائه می‌کند. delegate تنها projection حساب‌های broker و assignmentهای آنها را می‌خواند، بدون internal ledger یا engine ticket. POST فقط add/edit/remove حساب خارجی با همان CAS و محدودیت‌های Backend مجاز است. هیچ حق Start/Stop/Resume، اختیار موتور، تغییر فاز، dry_run، terminal lifecycle یا حساب داخلی واگذار نمی‌شود. مجوز از طریق `repair_013_auth.py grant` در مخزن Login و تأیید مالک VPS نصب و با revoke لغو می‌شود؛ مستقل از نقش عمومی Admin. غیرفعال‌سازی نشست در Login همچنان مانع دسترسی است.

## 013 — Control jobs (Connect / Release)

نامزد بعدی به همان account-book selector موجود متصل می‌شود. هیچ حساب واقعی برای آزمون توسعه تغییر داده نشده است. کاربر مجاز با Connect یا Release و تأیید توقف همهٔ نویسنده‌های دستی/خارجی، فقط درخواست lifecycle را ثبت می‌کند. API: POST /api/accounts با action یکی از terminal-connect/terminal-release-job، role، number (شناسهٔ کاتالوگ)، expected_bound، UUID request_id و confirm_quiesced=true. GET /api/account-control وضعیت مستقل queued/running/verified/blocked/review_required را می‌دهد. دریافت queued موفقیت اتصال نیست. درخواست تکراری همان UUID دوباره اجرا نمی‌شود؛ رسیدها در فضای root-only حفظ می‌شوند.

Worker ثابت root-owned خارج از سرویس داشبورد و با socket مجزا، config_lock موجود را می‌گیرد، run فعال و تخصیص حساب و هویت binding و نویسنده‌ها را بررسی می‌کند. هنگام تعویض/آزادسازی، exposure مستقل و خالی لازم است. Connect همان account_book.select را با تأیید صریح کاربر اجرا می‌کند، نه مسیر جدید معاملاتی. Release observer و watchdog همان نقش را متوقف و از wrapper credential-backed موجود برای توقف ترمینال استفاده می‌کند. binding و رکورد حساب حفظ می‌شوند؛ Connect مجدد می‌تواند همان حساب را فعال کند. شکست بعد از شروع mutation یا قطعی worker به review_required می‌انجامد؛ تکرار خودکار ممنوع. فقط پس از بررسی دقیق دستی، مالک می‌تواند `python3 -I -B /opt/linux-mt5/013-broker-control/web_account_control.py acknowledge` را اجرا کند؛ selection ناقص یا run فعال مانع است.

مدیر مجاز broker علاوه بر add/edit/remove فقط این دو job محافظت‌شده را می‌تواند درخواست کند. همچنان هیچ مجوز engine، terminal-start/release قدیمی، تخصیص فاز، dry_run، استراتژی یا عملیات سفارش برای delegate اعطا نشده است. سرویس بدون job شروع می‌شود. نصب/بازگشت افزونه مطابق Login docs/REVIEW-013-CONTROL.md. آزمون زنده تنها با کاربر و حساب انتخاب‌شدهٔ مالک؛ توسعه‌دهنده سفارش یا درخواست عملیاتی نفرستاده است.
