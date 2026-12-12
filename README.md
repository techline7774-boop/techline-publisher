# techline-publisher

نشر منشورات حملة تك لاين على إنستقرام مباشرة عبر Instagram API (بدون Metricool)، ويشتغل مجانًا على GitHub Actions.

## كيف يشتغل
- `posts.json` فيه كل منشور: النوع (صورة / كاروسيل / ريل)، النص، الوقت، و`approved`.
- كل 15 دقيقة يشتغل `publish-instagram`: ينشر أي منشور **وقته حان و`approved: true`** فقط، ويكتب الرابط أو الخطأ في `posts.json`.
- لا ينشر شي بدون `approved: true`.

## الإعداد (مرة وحدة)
1. حساب إنستقرام تك لاين لازم يكون احترافي (Business أو Creator).
2. developers.facebook.com ← My Apps ← Create app ← اختر حالة الاستخدام **Manage messaging & content on Instagram** ← نوع Business.
3. من Instagram ← **API setup with Instagram login**:
   - App roles ← Roles ← Add people ← **Instagram Tester** ← اكتب يوزر حساب تك لاين.
   - افتح إنستقرام (من الويب) ← الإعدادات ← Apps and websites ← Tester invites ← قبول.
   - ارجع لـ **Generate access tokens** ← Add account ← سجل دخول حساب تك لاين ← انسخ التوكن.
4. GitHub ← هذا المستودع ← Settings ← Secrets and variables ← Actions ← New secret:
   الاسم `IG_ACCESS_TOKEN` والقيمة التوكن. (لا تحطه في أي ملف أو محادثة)
5. Actions ← `check-token` ← Run workflow: يتأكد إن التوكن شغال ويعرض اسم الحساب.
6. Actions ← `prepare-media` ← Run workflow: ينزل الصور والفيديوهات ويحول PNG إلى JPEG.

## الصلاحيات والحدود
- التطبيق يبقى في وضع التطوير، ويكفي لحسابك بدون مراجعة Meta.
- التوكن صالح 60 يوم، و`check-token` يجدده أسبوعيًا.
- حد إنستقرام: 100 منشور كل 24 ساعة.
