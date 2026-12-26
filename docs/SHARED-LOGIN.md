# ورود مشترک 30nA برای داشبورد

Shared Login 42 · Fresh interactive installs use one mt5-linux identity selected by the root-owned /etc/30na-mt5-linux marker. Existing hosts retain linux-mt5. Both verified live balances are required. VPS acceptance pending.

نسخه توسعه 2.3.0a1 از v2.2.0 با SHA 419c61c57d8b4efee514b42eb2cd04741b7aec94 جدا شده است. این تغییر فقط مسیر ورود را اضافه می‌کند. ظاهر اصلی، Core و مجوز اجرای حساب‌ها تغییر نکرده‌اند. نصب پیش‌فرض تگ ۲٫۲ هنوز این قابلیت را ندارد.

- مخزن [login](https://github.com/sina1991/login/tree/develop/linux-mt5) و [راهنما](https://github.com/sina1991/login/blob/develop/linux-mt5/docs/linux-mt5.md) روی شاخه develop/linux-mt5 قرار دارند. مبنای پورتال feat/hpr-workflow-projects است. کد ورود را در Linux-MT5 کپی نکنید.
- در مسیر /linux-mt5/ هر درخواست توسط Nginx و OAuth2 Proxy بررسی می‌شود. از کوکی یا توکن سمت مرورگر برای احراز هویت مستقیم در پایتون استفاده نمی‌شود. Nginx هدرهای ورودی را عبور نمی‌دهد. هویت از پاسخ auth_request روی سوکت خصوصی systemd می‌رسد و در هر درخواست با MT5_LOGIN_SUBJECT بررسی می‌شود.
- سوکت فقط به www-data تعلق دارد. امنیت این مسیر به اعتماد به Nginx، فرایندهای همان کاربر و برنامه‌های هم‌مبدأ وابسته است. سوکت را عمومی نکنید. برای داده‌های حساس جداسازی دامنه و کاربر پردازه را پیش از گسترش دسترسی بررسی کنید.
- گزینه --shared-login فقط از systemd با سوکت مشخص، مالک تعیین‌شده و بدون --manage-accounts اجرا می‌شود. داشبورد محلی روی loopback همچنان از Bearer تصادفی استفاده می‌کند. هدر دریافتی در پورت محلی هیچ دسترسی نمی‌دهد. حساب‌های معاملاتی، رمزها و مجوزهای هر بوت از ورود وب جدا هستند.
- برای آزمون محلی از tests/test_dashboard.py و tests/dashboard_dom_check.js --shared استفاده کنید. آزمون ورود واقعی، انقضای نشست، تغییر مالک، بوت، حفاظت از سایر پروژه‌ها و اتصال OAuth2 در محیط نصب‌شده باقی است. پس از تغییر هویت مالک سرویس را restart کنید.
