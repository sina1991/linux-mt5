# ورود مشترک 30nA برای داشبورد

Shared Login 42 · Fresh interactive installs use one mt5-linux identity selected by the root-owned /etc/30na-mt5-linux marker. Existing hosts retain linux-mt5. Both verified live balances are required. VPS acceptance pending.

نسخه توسعه 2.3.0a1 از v2.2.0 با SHA 419c61c57d8b4efee514b42eb2cd04741b7aec94 جدا شده است. این تغییر فقط مسیر ورود را اضافه می‌کند. ظاهر اصلی، Core و مجوز اجرای حساب‌ها تغییر نکرده‌اند. نصب پیش‌فرض تگ ۲٫۲ هنوز این قابلیت را ندارد.

- مخزن [login](https://github.com/sina1991/login/tree/develop/linux-mt5) و [راهنما](https://github.com/sina1991/login/blob/develop/linux-mt5/docs/linux-mt5.md) روی شاخه develop/linux-mt5 قرار دارند. مبنای پورتال feat/hpr-workflow-projects است. کد ورود را در Linux-MT5 کپی نکنید.
- در مسیر /linux-mt5/ هر درخواست توسط Nginx و OAuth2 Proxy بررسی می‌شود. از کوکی یا توکن سمت مرورگر برای احراز هویت مستقیم در پایتون استفاده نمی‌شود. Nginx هدرهای ورودی را عبور نمی‌دهد. هویت از پاسخ auth_request روی سوکت خصوصی systemd می‌رسد و در هر درخواست با MT5_LOGIN_SUBJECT بررسی می‌شود.
- سوکت فقط به www-data تعلق دارد. امنیت این مسیر به اعتماد به Nginx، فرایندهای همان کاربر و برنامه‌های هم‌مبدأ وابسته است. سوکت را عمومی نکنید. برای داده‌های حساس جداسازی دامنه و کاربر پردازه را پیش از گسترش دسترسی بررسی کنید.
- گزینهٔ `--shared-login` فقط از systemd با سوکت مشخص و مالک تعیین‌شده اجرا می‌شود. بدون `--manage-accounts` خواندنی است. داشبورد محلی روی loopback همچنان از Bearer تصادفی استفاده می‌کند. هدر دریافتی در پورت محلی هیچ دسترسی نمی‌دهد. حساب‌های معاملاتی، رمزها و مجوزهای هر بوت از ورود وب جدا هستند.
- برای آزمون محلی از tests/test_dashboard.py و tests/dashboard_dom_check.js --shared استفاده کنید. آزمون ورود واقعی، انقضای نشست، تغییر مالک، بوت، حفاظت از سایر پروژه‌ها و اتصال OAuth2 در محیط نصب‌شده باقی است. پس از تغییر هویت مالک سرویس را restart کنید.

## مدیریت مالک در Shared Login

در شاخهٔ `develop/dashboard` سرویس پس از فعال‌سازی صریح `--shared-login --manage-accounts`، قابلیت `account_management` را در پاسخ `GET /api/status` اعلام می‌کند. مسیر `GET/POST /api/accounts` همان projection و dispatcher مورد استفاده در داشبورد محلی است. فهرست مجاز عملیات شامل مدیریت کاتالوگ، Slot، فاز و برنامهٔ زنجیره، Start/Release محافظت‌شدهٔ ترمینال و Pause یا Start/Resume اجرای قبلاً مسلح‌شده است. مسیر سفارش، تغییر Dry Run یا صدور مجوز معامله در API وب وجود ندارد. `engine-launch` فقط revision یک‌بارمصرف اجرای مسلح‌شدهٔ مالک را مصرف می‌کند. `arm-web`، مجوز ورود حساب و تأییدهای بک‌اند از مسیر مالک باقی می‌مانند.

### پیکربندی سرویس و پورتال

این حالت به بستهٔ داشبورد همان SHA، پورتال موجود و مجوز جداگانهٔ استقرار از مالک نیاز دارد. قبل از فعال‌سازی، یکپارچگی HTTPS و اعتماد به همهٔ برنامه‌های هم‌مبدأ با داشبورد را بررسی کنید. اگر برنامه‌های هم‌مبدأ قابل اعتماد نیستند، ابتدا داشبورد را روی origin جداگانه با احراز هویت 30nA مستقر کنید.

1. در drop-in واحد `linux-mt5-dashboard.service`، `ExecStart` قبلی را reset و همان مسیر نصب‌شدهٔ `mt5-dashboard` را با `--shared-login --manage-accounts` اجرا کنید. `MT5_DASHBOARD_ORIGIN` باید برابر origin واقعی HTTPS مرورگر، مانند `https://dashboard.example.test`، بدون slash پایانی و بدون مسیر باشد. `MT5_LOGIN_SUBJECT`، کاربر runtime، سوکت خصوصی، و سایر محدودیت‌های سرویس را حفظ کنید.
2. سرویس خواندنی موجود با `NoNewPrivileges=yes` اجرا می‌شود. حالت مدیریتی برای استفاده از sudo موجود به `NoNewPrivileges=no` و همان allowlist دقیق `/usr/local/sbin/mt5-account --machine catalogue-v2` برای **کاربر runtime نصب‌شده** نیاز دارد. با حفظ `ProtectSystem=strict` و `ProtectHome=read-only`، نوشتن helper را به مسیرهای موجود و تحت مالکیت root یعنی `/etc/linux-mt5/account-book`، `/run/linux-mt5-account-admin` و `/run/linux-mt5-profile-control` محدود کنید. وجود دایرکتوری‌ها و مالکیت و mode تعریف‌شده در helper را پیش از اضافه کردن `ReadWritePaths` تأیید کنید. این اختیار به تمام پردازه‌های دارای همان runtime UID مربوط است. به فرایند Nginx یا کاربر `www-data` مجوز sudo ندهید.
3. زیر همان سرور HTTPS پورتال، فقط برای مسیر دقیق حساب‌ها location زیر را اضافه کنید. location خواندنی موجود و auth subrequest آن برای سایر مسیرها به کار خود ادامه می‌دهند. هویت از پاسخ 30nA گرفته می‌شود. هدرهای ورودی مرورگر برای هویت کاربر استفاده نمی‌شوند.

```nginx
location = /linux-mt5/api/accounts {
    auth_request /oauth2/auth;
    error_page 401 =302 /login/;
    auth_request_set $mt5_subject $upstream_http_x_30na_dashboard_binding;
    limit_except GET POST { deny all; }
    client_max_body_size 16k;
    proxy_pass_request_headers off;
    proxy_pass_request_body on;
    proxy_set_header Host localhost;
    proxy_set_header X-MT5-Subject $mt5_subject;
    proxy_set_header Origin $http_origin;
    proxy_set_header Sec-Fetch-Site $http_sec_fetch_site;
    proxy_set_header Content-Type $content_type;
    proxy_pass http://unix:/run/linux-mt5-dashboard.sock:/api/accounts;
}
```

POST افزون بر binding مالک و Host داخلی، به Origin دقیق HTTPS نیاز دارد. درخواست cross-origin، origin مفقود، و عملیات خارج از allowlist پیش از helper رد می‌شوند. بدنه به 16 KiB محدود است و دادهٔ حساس نباید در لاگ Nginx یا سرویس نوشته شود. قبل از reload، `nginx -t` و اعتبار واحد systemd را بررسی کنید.

### پذیرش و بازگشت

ابتدا با Trading Authorization خاموش و حساب‌ها در Dry Run، در مرورگر مالک وجود قابلیت مدیریت و دادهٔ کاتالوگ را بررسی کنید. با کاربر غیرمالک، دسترسی به همان صفحه و endpoint مدیریتی باید رد شود. برای آزمایش تغییر واقعی فقط از دادهٔ آزمایشی داخلی مورد تأیید مالک استفاده کنید. Start/Resume متصل تنها در صورتی آزمون شود که مالک ticket مناسب را آماده کرده و مجوز ورود بروکر خاموش باشد. هیچ ticket بروکر مجاز به ارسال برای تست مسلح نمی‌شود.

برای بازگشت به مشاهده، location دقیق مدیریتی و override مدیریتی unit را با نسخه‌های پشتیبان‌شده بازگردانید، Nginx و unit را طبق روال میزبان reload کنید و استثنای sudo را در صورت نبود مصرف‌کنندهٔ مجاز دیگری حذف کنید. سوکت و مسیر خواندنی قبلی را دوباره بررسی کنید.

### گزارش پیش‌بررسی VPS برای نامزد 2abbc5b

مالک پیش‌بررسی را PASS گزارش کرد. manifest نسخهٔ `7344ce4` تطبیق داشت، checkout نامزد تأیید شد، Dry Run روشن و Trading Authorization خاموش بود و سوکت فعال بود. Nginx پیکربندی معتبر داشت، مسیر اختصاصی مدیریت حاضر نبود، `NoNewPrivileges=YES` و مجوز محدود sudo برای helper غایب بود. مسیر قفل account-admin حاضر بود و مسیر profile-control نیاز به بررسی داشت. نصب، توقف سرویس‌ها یا فعال‌سازی دسترسی مدیر در این گزارش انجام نشده‌اند. مبدأ HTTPS مسیر مدیریت هنوز توسط مالک اعلام نشده است.
