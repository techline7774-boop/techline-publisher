# techline-publisher

نشر حملة تك لاين مباشرة عبر الـAPIs الرسمية، ويشتغل مجانًا على GitHub Actions.

الحسابات المعتمدة فقط (نفس المربوطة في Metricool)، والسكربت يرفض أي حساب غيرها:
- إنستقرام @techline777 (id 17841471385694241) عبر صفحة فيسبوك Tech Line (id 1544962822024920)
- تيك توك @techline7store
- يوتيوب القناة UC8r0YlxXAApm9BEfZ2eSVbA

## كيف يشتغل
- `posts.json` فيه كل منشور: المنصة، النوع، النص، الوقت، و`approved`.
- كل 15 دقيقة يشتغل `publish-instagram`: ينشر فقط المنشور اللي **وقته حان و`approved: true`**، ويكتب الرابط أو الخطأ في `posts.json`.
- يوتيوب وتيك توك مقفلين لين تنقبل مراجعة المنصتين: فعّلهم بمتغيرات المستودع `YOUTUBE_ENABLED=1` و`TIKTOK_ENABLED=1`.

## الأسرار (Settings ← Secrets and variables ← Actions)
| السر | من وين |
|---|---|
| `IG_ACCESS_TOKEN` | توكن مستخدم طويل المدى من Access Token Debugger (تطبيق Techline Publisher) |
| `YT_CLIENT_ID` / `YT_CLIENT_SECRET` / `YT_REFRESH_TOKEN` | مشروع Google Cloud |
| `TT_CLIENT_KEY` / `TT_CLIENT_SECRET` / `TT_REFRESH_TOKEN` | تطبيق TikTok for Developers |

لا تحط أي توكن في ملف أو محادثة. سجلات Actions عامة، والسكربتات ما تطبع التوكنات.

## التشغيل
1. Actions ← `check-token` ← Run workflow: يتأكد من الحساب وتاريخ انتهاء التوكن.
2. Actions ← `prepare-media` ← Run workflow: ينزل الوسائط ويحول PNG إلى JPEG.
3. بعد موافقة حسين على المواعيد: `approved: true` للمنشورات.
