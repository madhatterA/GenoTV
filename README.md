# GenoTV

**One app for movies and TV, built for the Iranian community.**

[Install](#install-genotv) · [Content policy](#content-policy-and-lawful-use) · [Build from source](#build-from-source) · [Roadmap](#roadmap) · [فارسی](#فارسی)

![GenoTV Home in fullscreen on macOS, with the navigation sidebar and trending movies and shows](.github/readme/genotv-home.jpg)

## Why GenoTV?

Iranian streaming services have different catalogs and strengths, but many only offer a website or an app for a few devices. Viewers end up juggling apps, and independent developers keep rebuilding the same player and device support. GenoTV gives viewers a shared search and playback interface for Iranian media providers.

## Watch with GenoTV

Browse and search for movies and series in English or Persian. Choose an available Iranian media provider and sign in with your existing account if required. Titles, streams, and subscription requirements depend on the provider. You can also play direct links and magnets, stream torrents while they download, and cast to compatible devices.

![Fullscreen demo browsing Home, Movies, TV Shows, and Genres, with a movie and a series opened along the way](.github/readme/genotv-browsing.gif)

<p align="center">
  <a href=".github/readme/genotv-movie.jpg"><img width="49%" src=".github/readme/genotv-movie.jpg" alt="Iron Man detail page with the synopsis, playback button, and cast"></a>
  <a href=".github/readme/genotv-series.jpg"><img width="49%" src=".github/readme/genotv-series.jpg" alt="New Girl detail page with the synopsis, seasons, and episodes"></a>
  <br>
  <sub>Movie and series pages · صفحهٔ فیلم و سریال</sub>
</p>

## Content policy and lawful use

GenoTV is a search and playback client for Iranian media providers. Each provider controls its catalog, media hosting, and access terms. A search result does not grant permission to watch, download, or share a work. Use only sources you are authorized to access.

**GenoTV and GenoMeta do not host third-party movies, TV episodes, or provider video streams and will never host them.** For DMCA takedown requests about a video hosted by a third party, contact the provider hosting that video directly. For concerns about material in this repository or a specific GenoTV search result, contact the GenoTV maintainers.

Movie and series descriptions and other title metadata are served by the separately hosted GenoMeta Title API. The metadata database includes data from TMDB and other credited sources. The populated database is separate from the source repositories.

## For streaming providers

**Bring your catalog to GenoTV.** Connect a public catalog or let subscribers sign in with the accounts they already use. Your catalog and account system can stay on your own servers. Smaller providers can reach more viewers without building and maintaining a separate app for every platform.

**Build an app under your own brand.** Fork GenoTV, reuse the playback engine, and make the interface and branding your own. If you improve something other providers or viewers could use, send a pull request so the main project can benefit too.

## Install GenoTV

Open **Releases** on the repository’s GitHub page. Once a build is published for your device, choose its file under **Assets**.

| Device | How to install |
| --- | --- |
| Windows | Run the setup EXE, or extract the ZIP if the release provides a portable build. |
| macOS | Open the DMG or extract the ZIP, then move **GenoTV.app** to **Applications**. |
| Android and Android TV | Choose the APK for your device. If the release offers separate TV builds, choose the 64-bit or 32-bit APK for your TV. Android may ask you to allow installation from the app you opened it with. |
| iPhone, iPad and Apple TV | The iOS and tvOS workflow produces unsigned IPAs. They need to be signed before installation on a device. |

## Build from source

1. Clone this repository and install the [Flutter SDK](https://docs.flutter.dev/install). Use the version pinned in the [release workflow](.github/workflows/release.yml).
2. Set up your target’s toolchain. Use Xcode and CocoaPods for Apple builds, the Android SDK and JDK 17 for Android, or Visual Studio with **Desktop development with C++** for Windows. Run `flutter doctor` to check your setup.
3. Prepare any missing native libraries using the matching job in the [release workflow](.github/workflows/release.yml). It lists the tools and build steps for the playback, downloading, torrent, and casting libraries.
4. Install the Dart and Flutter dependencies from [`app/pubspec.yaml`](app/pubspec.yaml). The app lockfile pins the resolved versions. From the repository root, run:

   ```bash
   cd app
   flutter pub get --enforce-lockfile
   flutter devices
   flutter run -d <device-id>
   ```

For a release build, follow the matching workflow job. Apple TV uses the [Flutter tvOS fork](https://github.com/fluttertv/flutter-tvos) and its `flutter-tvos` command. Use your own signing credentials when packaging for distribution.

## Roadmap

- [ ] Linux support
- [ ] Samsung TV support through Tizen
- [ ] More streaming providers
- [ ] Complete casting support
- [ ] Lightweight version for older devices

Issues and pull requests are welcome, including device compatibility reports, provider integrations, and improvements to Persian translations.

## License

GenoTV is licensed under the [GNU General Public License v3.0](LICENSE). You can use, modify, rebrand, and sell it. If you distribute a modified version, you must make its corresponding source code available to recipients under GPL-3.0. Bundled third-party components retain their respective licenses.

## Contributors

- **Project maintainer** — [madhatterA](https://github.com/madhatterA)
- **AI assistants** — Claude, Gemini, Codex, DeepSeek, GLM, and Kimi

## فارسی

<div dir="rtl">

<p><strong>یک برنامه برای تماشای فیلم و سریال، ساخته‌شده برای جامعهٔ ایرانی.</strong></p>

<h3>چرا گنو تیوی؟</h3>

<p>سرویس‌های پخش ایرانی هر کدام مجموعه و ویژگی‌های خودشان را دارند، اما خیلی از آن‌ها فقط وب‌سایت دارند یا برنامه‌شان روی چند دستگاه محدود اجرا می‌شود. کاربران مجبورند بین چند برنامه جابه‌جا شوند و توسعه‌دهندگان مستقل بارها پخش‌کننده و امکانات مشابهی می‌سازند. گنو تیوی رابطی برای جست‌وجو و پخش از طریق ارائه‌دهندگان ایرانی محتوا فراهم می‌کند.</p>

<h3>تماشا با گنو تیوی</h3>

<p>در رابط فارسی یا انگلیسی فیلم و سریال جست‌وجو کنید، یکی از ارائه‌دهندگان ایرانی محتوا را انتخاب کنید و در صورت نیاز با حساب فعلی‌تان وارد شوید. عناوین، گزینه‌های پخش و نیاز به اشتراک به ارائه‌دهنده بستگی دارند. می‌توانید لینک مستقیم یا مگنت را هم باز کنید، تورنت را هم‌زمان با دانلود تماشا کنید و تصویر را به دستگاه‌های سازگار بفرستید.</p>

<h3>سیاست محتوا و استفادهٔ قانونی</h3>

<p>گنو تیوی برنامه‌ای برای جست‌وجو و پخش از طریق ارائه‌دهندگان ایرانی محتوا است. هر ارائه‌دهنده فهرست آثار، میزبانی و شرایط دسترسی خودش را مدیریت می‌کند. نمایش یک عنوان در نتایج جست‌وجو مجوز تماشا، دانلود یا انتشار آن نیست. فقط از منابعی استفاده کنید که اجازهٔ دسترسی به آن‌ها را دارید.</p>

<p><strong>گنو تیوی و GenoMeta فیلم‌ها، قسمت‌های سریال و جریان‌های ویدیویی متعلق به ارائه‌دهندگان دیگر را میزبانی نمی‌کنند و هرگز این کار را نخواهند کرد.</strong> برای درخواست حذف تحت DMCA دربارهٔ ویدیویی که شخص ثالث میزبانی می‌کند، مستقیماً با ارائه‌دهندهٔ میزبان تماس بگیرید. اگر نگرانی شما مربوط به محتوای همین مخزن یا یکی از نتایج جست‌وجوی گنو تیوی است، با گردانندگان گنو تیوی تماس بگیرید.</p>

<p>توضیحات فیلم‌ها و سریال‌ها و سایر فرادادهٔ عناوین از طریق سرویس GenoMeta ارائه می‌شوند که جداگانه میزبانی می‌شود. پایگاه دادهٔ فراداده شامل داده‌های TMDB و دیگر منابع ذکرشده است و نسخهٔ حاوی داده جدا از مخازن کد منبع نگهداری می‌شود.</p>

<h3>برای سرویس‌های پخش</h3>

<p><strong>مجموعهٔ خود را به گنو تیوی اضافه کنید.</strong> می‌توانید فهرست عمومی فیلم‌ها و سریال‌هایتان را متصل کنید یا به مشترکان اجازه دهید با حسابی که از قبل دارند وارد شوند. فهرست محتوا و سامانهٔ حساب‌ها می‌تواند روی سرورهای خودتان بماند. این‌طوری سرویس‌های کوچک‌تر هم می‌توانند بدون ساخت و نگهداری یک برنامهٔ جداگانه برای هر سیستم‌عامل، به کاربران بیشتری دسترسی پیدا کنند.</p>

<p><strong>برنامه‌ای با نام و ظاهر خودتان بسازید.</strong> از گنو تیوی یک فورک بگیرید، موتور پخش آن را نگه دارید و لوگو و رابط کاربری خودتان را جایگزین کنید. اگر تغییری دادید که برای کاربران یا سرویس‌های دیگر هم مفید است، با یک پول ریکوئست آن را به پروژهٔ اصلی پیشنهاد دهید.</p>

<h3>نصب گنو تیوی</h3>

<p>در صفحهٔ گیت‌هاب پروژه بخش <bdi>Releases</bdi> را باز کنید. پس از انتشار نسخهٔ مناسب دستگاهتان، فایل آن را از قسمت <bdi>Assets</bdi> بگیرید.</p>

<ul>
<li><strong>ویندوز:</strong> فایل نصب EXE را اجرا کنید. اگر نسخهٔ قابل حمل ارائه شده، فایل ZIP را از حالت فشرده خارج کنید.</li>
<li><strong>مک:</strong> فایل DMG را باز کنید یا فایل ZIP را از حالت فشرده خارج کنید، سپس <bdi>GenoTV.app</bdi> را به پوشهٔ <bdi>Applications</bdi> ببرید.</li>
<li><strong>اندروید و اندروید تی‌وی:</strong> فایل APK مناسب دستگاهتان را انتخاب کنید. اگر نسخه‌های جداگانه برای تلویزیون وجود دارد، فایل ۶۴ یا ۳۲ بیتی متناسب با تلویزیونتان را بگیرید. ممکن است اندروید برای برنامه‌ای که فایل را با آن باز می‌کنید اجازهٔ نصب بخواهد.</li>
<li><strong>آیفون، آیپد و اپل تی‌وی:</strong> فرایند ساخت نسخه‌های iOS و tvOS فایل‌های IPA بدون امضا تولید می‌کند. این فایل‌ها برای نصب روی دستگاه باید امضا شوند.</li>
</ul>

<h3>ساخت از کد منبع</h3>

<ol>
<li>مخزن را کلون کنید و <a href="https://docs.flutter.dev/install">Flutter</a> را با نسخه‌ای که در <a href=".github/workflows/release.yml">گردش‌کار انتشار</a> مشخص شده، نصب کنید.</li>
<li>ابزارهای سیستم‌عامل مقصد را آماده کنید. برای اپل به Xcode و CocoaPods، برای اندروید به Android SDK و JDK 17 و برای ویندوز به Visual Studio با ابزارهای ساخت دسکتاپ C++ نیاز دارید. با <code>flutter doctor</code> وضعیت ابزارها را بررسی کنید.</li>
<li>اگر کتابخانه‌های بومی پخش، دانلود، تورنت یا ارسال تصویر به تلویزیون آماده نیستند، طبق مراحل سیستم‌عامل مقصد در گردش‌کار انتشار آن‌ها را بسازید.</li>
<li>وابستگی‌های Dart و Flutter در <a href="app/pubspec.yaml"><code>app/pubspec.yaml</code></a> تعریف شده‌اند و نسخه‌های دقیق در فایل قفل برنامه ثبت می‌شوند. از ریشهٔ مخزن این دستورها را اجرا کنید:</li>
</ol>

<pre dir="ltr"><code>cd app
flutter pub get --enforce-lockfile
flutter devices
flutter run -d &lt;device-id&gt;</code></pre>

<p>برای ساخت نسخهٔ انتشار، مراحل سیستم‌عامل مقصد را در گردش‌کار انتشار دنبال کنید. ساخت نسخهٔ اپل تی‌وی به <a href="https://github.com/fluttertv/flutter-tvos">فورک Flutter برای tvOS</a> و دستور <code>flutter-tvos</code> نیاز دارد. برای انتشار، از اطلاعات امضای خودتان استفاده کنید.</p>

<h3>نقشهٔ راه</h3>

<ul>
<li>پشتیبانی از لینوکس</li>
<li>پشتیبانی از تلویزیون‌های سامسونگ با Tizen</li>
<li>افزودن سرویس‌های پخش بیشتر</li>
<li>تکمیل قابلیت پخش روی دستگاه‌های دیگر</li>
<li>نسخهٔ سبک برای دستگاه‌های قدیمی‌تر</li>
</ul>

<p>از گزارش مشکلات سازگاری با دستگاه‌ها، پیشنهاد اتصال سرویس‌های جدید و پول ریکوئست برای بهبود ترجمهٔ فارسی استقبال می‌کنیم.</p>

<h3>مجوز</h3>

<p>گنو تیوی تحت مجوز <a href="LICENSE">GNU GPL نسخهٔ ۳</a> منتشر می‌شود. می‌توانید از آن استفاده کنید، تغییرش دهید، با نام خودتان عرضه کنید و بفروشید. اگر نسخهٔ تغییریافته‌ای را توزیع می‌کنید، باید کد منبع متناظر را با همین مجوز در اختیار دریافت‌کنندگان بگذارید. اجزای شخص ثالث با مجوزهای خودشان عرضه می‌شوند.</p>

</div>

## Acknowledgments · سپاسگزاری

- **App and interface / برنامه و رابط کاربری** — [Flutter](https://flutter.dev), [Dart](https://dart.dev), [Phosphor Icons](https://github.com/phosphor-icons/phosphor-flutter), [Thinking Orbs](https://pub.dev/packages/flutter_thinking_orbs), [Flutter Animate](https://pub.dev/packages/flutter_animate), [Animations](https://pub.dev/packages/animations), [Skeletonizer](https://pub.dev/packages/skeletonizer), [Drift](https://drift.simonbinder.eu), [Shamsi Date](https://pub.dev/packages/shamsi_date), [Intl](https://pub.dev/packages/intl), [qr_flutter](https://pub.dev/packages/qr_flutter), [file_selector](https://pub.dev/packages/file_selector), [url_launcher](https://pub.dev/packages/url_launcher), [wakelock_plus](https://pub.dev/packages/wakelock_plus), [path_provider](https://pub.dev/packages/path_provider), [Inter](https://rsms.me/inter/).
- **Playback and subtitles / پخش و زیرنویس** — [media_kit](https://github.com/media-kit/media-kit), [mpv](https://github.com/mpv-player/mpv), [FFmpeg](https://ffmpeg.org), [libass](https://github.com/libass/libass), [HarfBuzz](https://github.com/harfbuzz/harfbuzz), [FriBidi](https://github.com/fribidi/fribidi), [Mbed TLS](https://github.com/Mbed-TLS/mbedtls), [media_kit’s Darwin builds](https://github.com/media-kit/libmpv-darwin-build), [Android builds](https://github.com/media-kit/libmpv-android-video-build), [Android helper](https://github.com/media-kit/media-kit-android-helper), [fftools-ffi](https://github.com/moffatman/fftools-ffi), [Kodi](https://kodi.tv) (playback reference / مرجع پخش).
- **Transport, sources and casting / دریافت، منابع و ارسال تصویر** — [aria2](https://aria2.github.io), [libtorrent](https://libtorrent.org), [Boost](https://www.boost.org), [OpenSSL](https://www.openssl.org), [PlayTorrio V3](https://github.com/ayman708-UX/PlayTorrioV3), [Flyx](https://github.com/Vynx-Velvet/Flyx-main), [dart_cast](https://github.com/abdelaziz-mahdy/dart_cast), [TMDB](https://www.themoviedb.org), [OMDb](https://www.omdbapi.com).
