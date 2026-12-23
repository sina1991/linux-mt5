# مرحله ۶ — Replay آفلاین سه فاز (تحویل جزئی)

این نسخه فقط replay قطعی نتایج بسته‌شدهٔ صریح سناریو است؛ نه موتور قیمت، اجرای سفارش یا آزمون کامل سه فاز معاملاتی. هیچ Bridge، Worker، حساب واقعی یا دمو فراخوانی نمی‌شود. موتور موجود phase_policy برای normalize، quote، snapshot و assess مصرف می‌شود. حساب‌ها شناسهٔ ساختگی دارند. داده‌ها نه در دفتر اپراتور و نه در دفتر اجرای معاملات نوشته می‌شوند.

## اجرای آزمایشی

```bash
export SIM_HOME="$(mktemp -d)"
./trade --backend simulator --home "$SIM_HOME" phase simulate create sample --input tests/fixtures/simulation/loss-recovery.json
./trade --backend simulator --home "$SIM_HOME" phase simulate step sample
./trade --backend simulator --home "$SIM_HOME" phase simulate pause sample
./trade --backend simulator --home "$SIM_HOME" phase simulate resume sample
./trade --backend simulator --home "$SIM_HOME" phase simulate run sample
./trade --backend simulator --home "$SIM_HOME" phase simulate status sample
./trade --backend simulator --home "$SIM_HOME" phase simulate history sample
./trade --backend simulator --home "$SIM_HOME" phase simulate report sample
./trade --backend simulator --home "$SIM_HOME" phase simulate export-json sample
./trade --backend simulator --home "$SIM_HOME" phase simulate export-csv sample
```

خروجی JSON نسخه 1.0 است. export-csv رشتهٔ CSV در data.csv می‌دهد. گزارش فقط خواندنی است. SQLite مستقل در simulations-v1/ID.sqlite3 داخل HOME انتخابی قرار دارد. هر event و cursor در یک تراکنش ثبت می‌شوند؛ create همان ورودی را بازپخش می‌کند و ID با محتوای دیگر رد می‌شود. Pause بین دو event اثر می‌کند؛ Resume فقط Pause را رفع می‌کند و run/step باید صریح فراخوانی شود. Halt نهایی است. ورود با backend=mt5 رد می‌شود.

## قرارداد رویداد و مالی

سناریو schema_version=1.0 و events دارد. approve شامل phase، config مطابق phase-policy.md، accounts با دو شناسهٔ ساختگی جدید و daily_pairs صریح است. فاز بعد فقط بعد از passed و با approve صریح آغاز می‌شود. pair شامل pair_id یکتا و legs با gross_pnl، commission غیرمثبت و swap علامت‌دار است؛ net جمع سه مقدار است. day تاریخ ISO بعدی را اعلام می‌کند؛ halt فقط type دارد. هیچ دادهٔ مشاهده‌شده‌ای از Broker پذیرفته نمی‌شود. حجم و SL/TP نقدی نقل‌قول پیش از جفت هستند، نه fill واقعی. equity برابر balance بسته‌شده و drawdown فقط از قلهٔ ماندهٔ بسته‌شده است. ابتدا risk budget و حد زیان پیش‌بینی‌شدهٔ Phase بررسی می‌شود؛ Risk اجرایی حساب‌ها هنوز به replay متصل نیست. زمان، قیمت، spread، slippage و قرارداد نماد مدل نشده‌اند.

فایل‌های نمونه: first-win.json، loss-recovery.json و daily-limit.json در tests/fixtures/simulation. در سناریوی loss-recovery ورودی نخست gross=-123 و commission=-2 است، پس balance=5875 و TP باقی‌مانده 605؛ سودهای بعدی fixture هستند نه حاصل شبیه‌سازی بازار. اهداف پایهٔ 6000 برابر 6480/6300/6360 هستند. انتخاب پروفایل پنج جفت فقط برای نمونه است. legacy-selected فاز 1 تک‌جفتی است؛ پیش‌فرض کد تغییر نکرده است.

گزارش مانده‌های مستقل را جمع نمی‌زند. تغییر خالص Personal در صورت ارز یکسان قابل جمع است؛ previous_cost به صورت مستقل و hypothetical_payout مطابق سیاست موجود گزارش می‌شود. تجمیع هزینهٔ قبلی تا تعیین اینکه مقادیر 50/110/177.5 تجمعی یا افزایشی هستند، ارائه نمی‌شود. Payout دریافت واقعی نیست.

## موارد باز و تصمیم A1

- انتخاب پروفایل مرجع (five-pairs یا legacy-selected) و مبنای هزینهٔ تجمعی؛ سقف daily_pairs مستقل از daily_max_losses است.
- مدل قیمت و مشخصات نماد برای دو حساب، spread، slippage، commission/swap، زمان معاملاتی و Equity شناور. مدل بسته‌شدهٔ Phase و DailyGate بروکر مبنای یکسان ندارند.
- اجرای واقعی آفلاین دو leg با Risk و Pair Supervisor موجود، faultهای reject/unknown و جبران قطعی، کنترل چهار ترکیب مستقل dry_run، restart بین ورود و خروج، گزارش قیمت و زمان، و ماتریس کامل Regression.
- اجرای تست کامل و CI همان SHA لازم است. این تحویل جزئی را مرحله ۶ تکمیل‌شده یا شاهد دمو/بروکر ندانید.

بازگشت کد با revert کامیت این تحویل است؛ دفتر مصنوعی مستقل باقی می‌ماند. هیچ نصب یا restart میزبان لازم نیست.
