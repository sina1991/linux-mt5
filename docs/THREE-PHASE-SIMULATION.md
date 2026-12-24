# مرحله ۶ — Replay سه‌فاز آفلاین (schema 1.0 و مدل قیمت‌محور 2.0)

## Schema 1.0 — replay قطعی رویدادهای بسته‌شده

این schema فقط replay قطعی نتایج بسته‌شدهٔ صریح سناریو است؛ موتور قیمت یا اجرای سفارش نیست. هیچ Bridge، Worker، حساب واقعی یا دمو فراخوانی نمی‌شود. موتور موجود phase_policy برای normalize، quote، snapshot و assess مصرف می‌شود. حساب‌ها شناسهٔ ساختگی دارند. داده‌ها نه در دفتر اپراتور و نه در دفتر اجرای معاملات نوشته می‌شوند.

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

سناریو schema_version=1.0 و events دارد. approve شامل phase، config مطابق phase-policy.md، accounts با دو شناسهٔ ساختگی جدید و daily_pairs صریح است. فاز بعد فقط بعد از passed و با approve صریح آغاز می‌شود. pair شامل pair_id یکتا و legs با gross_pnl، commission غیرمثبت و swap علامت‌دار است؛ net جمع سه مقدار است. day تاریخ ISO بعدی را اعلام می‌کند؛ halt فقط type دارد. هیچ دادهٔ مشاهده‌شده‌ای از Broker پذیرفته نمی‌شود. حجم و SL/TP نقدی نقل‌قول پیش از جفت هستند، نه fill واقعی. equity برابر balance بسته‌شده و drawdown فقط از قلهٔ ماندهٔ بسته‌شده است. ابتدا risk budget و حد زیان پیش‌بینی‌شدهٔ Phase بررسی می‌شود؛ Risk اجرایی حساب‌ها هنوز به replay متصل نیست. این محدودیت‌ها مربوط به schema 1.0 هستند؛ schema 2.0 در ادامه مدل قیمت‌محور، spread/slippage و قرارداد نماد را در حالت replay آفلاین اضافه می‌کند.

فایل‌های نمونه: first-win.json، loss-recovery.json و daily-limit.json در tests/fixtures/simulation. در سناریوی loss-recovery ورودی نخست gross=-123 و commission=-2 است، پس balance=5875 و TP باقی‌مانده 605؛ سودهای بعدی fixture هستند نه حاصل شبیه‌سازی بازار. اهداف پایهٔ 6000 برابر 6480/6300/6360 هستند. انتخاب پروفایل پنج جفت فقط برای نمونه است. legacy-selected فاز 1 تک‌جفتی است؛ پیش‌فرض کد تغییر نکرده است.

گزارش مانده‌های مستقل را جمع نمی‌زند. تغییر خالص Personal در صورت ارز یکسان قابل جمع است؛ previous_cost به صورت مستقل و hypothetical_payout مطابق سیاست موجود گزارش می‌شود. تجمیع هزینهٔ قبلی تا تعیین اینکه مقادیر 50/110/177.5 تجمعی یا افزایشی هستند، ارائه نمی‌شود. Payout دریافت واقعی نیست.

## موارد باز و تصمیم A1

- انتخاب پروفایل مرجع (five-pairs یا legacy-selected) و مبنای هزینهٔ تجمعی؛ سقف daily_pairs مستقل از daily_max_losses است.
- مدل قیمت و مشخصات نماد برای دو حساب، spread، slippage، commission/swap، زمان معاملاتی و Equity شناور. مدل بسته‌شدهٔ Phase و DailyGate بروکر مبنای یکسان ندارند.
- اجرای واقعی آفلاین دو leg با Risk و Pair Supervisor موجود، faultهای reject/unknown و جبران قطعی، کنترل چهار ترکیب مستقل dry_run، restart بین ورود و خروج، گزارش قیمت و زمان، و ماتریس کامل Regression.
- Regression کامل و CI روی SHA `4145e356934b676d0d3a69d7329f7ffda55aaa18` موفق‌اند (486 تست در هر نسخه Python 3.11–3.13). schema 2.0، مرحلهٔ offline replay را از نظر مدل قیمت/سناریو پوشش می‌دهد؛ آن را هرگز شاهد دمو، fill یا عملکرد بروکر زنده ندانید.

بازگشت کد با revert کامیت این تحویل است؛ دفتر مصنوعی مستقل باقی می‌ماند. هیچ نصب یا restart میزبان لازم نیست.


## مدل قیمت‌محور — schema 2.0

schema 1.0 و fixtureهای قبلی محفوظ‌اند. schema 2.0 مدل مستقل قیمت را برای همان `phase simulate` و SQLite ایزوله انتخاب می‌کند؛ پیش از ساخت Trading Store و Bridge، بدون Worker، Terminal، رمز، شبکه یا Broker.

ریشهٔ سند باید دقیقاً `schema_version`, `market`, `events` را داشته باشد. `market` تمام قراردادهای نماد را صریح می‌گیرد: `tick_size`, `contract_size`, `spread_ticks`, `slippage_ticks`, `commission_per_lot`, `swap_per_lot_per_day`. کمیسیون یک مقدار round-turn برای هر lot و swap مقدار علامت‌دار هر lot در هر روز نگهداری است؛ اندازهٔ قرارداد یا مشخصات نماد از کد حدس زده نمی‌شود.

اولین رویداد باید approve فاز ۱ با همان پیکربندی کامل schema 1.0 در [phase-policy.md](phase-policy.md) و شناسه‌های ساختگی مجزای PROP/PERSONAL باشد. فاز ۲ و ۳ تنها پس از pass فاز قبل و با approve صریح و حساب‌های ساختگی تازه آغاز می‌شوند.

نمونهٔ رویداد جفت:

```json
{
  "type": "pair",
  "pair_id": "p1",
  "day": "2026-12-24",
  "entry_price": "1.10000",
  "side": "buy",
  "bars": [{"open":"1.10000","high":"1.20000","low":"1.09000","close":"1.11000"}],
  "modes": {"prop": false, "personal": true},
  "execution": {"prop":{"status":"filled"},"personal":{"status":"partial","filled_ratio":"0.5"}}
}
```

قیمت ورود و OHLC ورودی از نوع Bid هستند. سمت Personal مستقل از PROP و مخالف آن است. شبیه‌ساز Ask را با spread صریح می‌سازد، slippage ورود و خروج را در جهت نامطلوب اعمال می‌کند، حجم را بر شبکهٔ tick/lot پیکربندی‌شدهٔ Phase می‌نشاند و PnL هر leg را با contract size، commission و swap محاسبه می‌کند. اگر یک کندل هم SL و هم TP را لمس کند، ترتیب نامعلوم است و مدل محافظه‌کارانه SL را اول فرض می‌کند. کندل پایانی بدون لمس bracket با قیمت mark بسته می‌شود و در گزارش `data_end_mark` مشخص است؛ آن را fill تأییدشدهٔ Broker ندانید.

`modes.prop` و `modes.personal` هرکدام Boolean و مستقل‌اند؛ چهار ترکیب ممکن است. `true` فقط leg را در گزارش با mode=`dry-run` مشخص می‌کند. `false` اجرای فرضی `simulated-submit` را انتخاب می‌کند. هر دو مسیر فقط در replay مدل قیمت هستند: `submitted=false`, `execution=false`, `broker_verified=false`. این گزینه‌ها dry-run واقعی Broker نیستند و هیچ فرمان اجرایی را فراخوانی نمی‌کنند.

برای خطای مصنوعی، status هر leg می‌تواند filled، partial، unknown یا rejected باشد. partial به `filled_ratio` نیاز دارد؛ فقط حجم پرشده PnL فرضی می‌سازد، اما جفت تسویه نمی‌شود و فاز در `review` متوقف می‌ماند. یک رد در برابر fill طرف دیگر نیز review است. رد قطعی هر دو طرف بدون تغییر مانده ثبت می‌شود. هیچ وضعیت partial/unknown به‌صورت خودکار دوباره ارسال نمی‌شود.

unknown فقط با رویداد recovery حاوی `receipt_id` ساختگی و status قطعی filled/partial/rejected قابل حل در همان سناریو است. این receipt صرفاً دادهٔ آزمون برای مسیر read-only reconciliation است. فقدان receipt یا وضعیت نامتقارن، review پایدار می‌سازد و step/run بعدی را متوقف می‌کند؛ تغییر سناریو یا تکرار خودکار سفارش مجاز نیست.

اجرای مدل و گزارش:

```bash
export SIM_HOME="$(mktemp -d)"
./trade --backend simulator --home "$SIM_HOME" phase simulate create market --input price-scenario.json
./trade --backend simulator --home "$SIM_HOME" phase simulate run market
./trade --backend simulator --home "$SIM_HOME" phase simulate report market
./trade --backend simulator --home "$SIM_HOME" phase simulate export-json market
./trade --backend simulator --home "$SIM_HOME" phase simulate export-csv market
```

گزارش schema 2.0 قیمت ورود/خروج، SL/TP، دلیل خروج، gross، کمیسیون، swap، net، حجم درخواستی/پرشده/باقی‌مانده، حالت dry-run، وضعیت execution و وضعیت recovery را جدا نگه می‌دارد. `step` و `pause/resume` همان cursor پایدار و تراکنش SQLite را به‌کار می‌برند. بررسی قیمت با OHLC داده‌شده است؛ مدل spread/slippage فرضی است و شکاف قیمت، ترتیب tick درون کندل، تأخیر شبکه، partial execution واقعی، margin و floating equity را بازسازی نمی‌کند. نتیجهٔ price-driven یک مدل پژوهشی آفلاین است، نه شاهد عملکرد استراتژی یا سازگاری مقررات Prop firm.