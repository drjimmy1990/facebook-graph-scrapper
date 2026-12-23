(() => {
  const $ = (id) => document.getElementById(id);
  const STORAGE_API_KEY = "fb_gql_api_key";
  const STORAGE_LANG = "fb_gql_lang";

  const I18N = {
    en: {
      pageTitle: "FB GQL — Scraper Workbench & API",
      langBtn: "عربي",
      brandTitle: "Facebook GQL Workbench",
      brandSub: "Paste any Facebook link or query · stream GraphQL live · call via REST API",
      step1: "1. Target URL or Query",
      inputPlaceholder: "https://www.facebook.com/groups/... or search text",
      detectDefault: "Auto-detects Groups, Profiles, Posts, Reels, Marketplace, Search, Share links & Ad Library.",
      tryFast: "Try fast:",
      presetGroup: "Working Memes Group",
      presetProfile: "IShowSpeed Profile",
      presetPost: "Sample Post",
      presetSearch: "Search Groups",
      presetAds: "Ad Library",
      presetMarket: "Marketplace",
      step2: "2. Mode",
      step2Hint: "Override auto-detect if needed",
      modeAuto: "Auto",
      modeGroup: "Group",
      modeProfile: "Profile",
      modePost: "Post",
      modeSearch: "Search",
      modeAds: "Ads",
      modeMarket: "Market",
      step3: "3. Options",
      optFeedTab: "Feed Tab",
      optFeedPosts: "Posts (Timeline)",
      optFeedPhotos: "Photos",
      optFeedVideos: "Videos / Reels",
      optMembersLimit: "Members Limit",
      optFollowersLimit: "Followers Limit",
      optFolloweesLimit: "Followees Limit",
      optReactorsLimit: "Reactors Limit",
      optSearchFilter: "Search Filter",
      optSearchGroups: "Groups",
      optSearchProfiles: "Profiles",
      optSearchPages: "Pages",
      optSearchPosts: "Posts",
      optSearchAll: "All",
      optAdStatus: "Ad Status",
      optAdActive: "Active",
      optAdAll: "All",
      optAdInactive: "Inactive",
      optAdCountry: "Country (ISO)",
      optAdPageId: "Filter Page ID (optional, 0 = all)",
      optMarketCity: "City Preset",
      cityCairo: "Cairo, EG",
      cityAlex: "Alexandria, EG",
      cityRiyadh: "Riyadh, SA",
      cityDubai: "Dubai, AE",
      cityLondon: "London, UK",
      cityNY: "New York, US",
      cityCustom: "Custom Lat/Lng",
      optMarketRadius: "Radius (km)",
      optMarketLat: "Latitude",
      optMarketLng: "Longitude",
      optMarketPriceMin: "Min Price",
      optMarketPriceMax: "Max Price (blank = any)",
      anyPlaceholder: "Any",
      optMarketCondition: "Condition",
      condAny: "Any",
      condNew: "New",
      condLikeNew: "Used — Like New",
      condGood: "Used — Good",
      condFair: "Used — Fair",
      optMarketSort: "Sort By",
      sortDefault: "Default",
      sortNewest: "Newest First",
      sortPriceAsc: "Price: Low → High",
      sortPriceDesc: "Price: High → Low",
      sortNearest: "Nearest First",
      optMarketDays: "Listed in last N days (optional)",
      optIncludeReplies: "Include comment replies (up to 3 per comment)",
      optFullMeta: "Fetch full metadata per item (slower, extra call each)",
      optExactMatch: "Exact match query",
      optSafetySummary: "Safety & Network (Delay / Proxy)",
      optDelaySec: "Delay / req (sec ±35%)",
      optProxy: "Proxy URL (optional)",
      useCookiesTitle: "Use Saved Cookie Account",
      useCookiesDefaultHint: "Recommended — required for Groups, Members & private access.",
      manageAccounts: "Manage",
      savedAccountsTitle: "Saved Accounts",
      savedAccountsTitleCount: (n) => `Saved Accounts (${n})`,
      enableAutoRotate: "Enable Auto-Rotate",
      autoRotateEnabled: "Auto-Rotate Active ✓",
      autoRotateOption: (n) => `↻ Auto-Rotate (${n} accounts + failover)`,
      addAccountHeading: "Add or Update Account",
      accountLabelField: "Account Name (optional)",
      accountLabelPlaceholder: "e.g. Main Account 1",
      accountProxyField: "Account Proxy (optional)",
      saveAccount: "Add / Save Account",
      noAccountsYet: "No saved cookie accounts yet. Add your first Facebook account below.",
      btnUse: "Use",
      btnActive: "Active",
      btnVerify: "Verify",
      btnDelete: "Delete",
      confirmDeleteAccount: (label) => `Delete saved account "${label}"?`,
      statusLabels: {
        valid: "Valid ✓",
        expired: "Expired",
        checkpoint: "Checkpoint",
        rate_limited: "Rate Limited",
        unauthenticated: "Invalid",
        unknown: "Unchecked",
      },
      pillAccountsAuto: (n) => `Accounts: ${n} · Auto-Rotate`,
      pillAccountSingle: (label, n) => (n > 1 ? `${label} (${n} accts)` : `${label} · Accounts`),
      accountsHintAuto: (n) => `Auto-Rotate enabled across ${n} accounts with automatic failover.`,
      accountsHintActive: (label, n) =>
        n > 1
          ? `Active: ${label} (${n} accounts saved — switch below or click Manage).`
          : `Active: ${label} — click Manage to verify or add backup accounts.`,
      runScrape: "Run Scrape",
      stopScrape: "Stop Scrape",
      stopping: "Stopping…",
      liveActivity: "Live Activity",
      idle: "Idle",
      logWaiting: "Waiting to run. Cached GraphQL ops run in seconds; first-time ops auto-discover their doc_id.",
      updateCookies: "Update Cookies",
      emptyEyebrow: "WORKBENCH & DOCKER REST API",
      emptyTitle: "Paste any Facebook link on the left to test the GraphQL scraper.",
      emptyDesc: "Stream items live, filter results by keyword or phone/links, paginate deeper with Load More, export CSV/JSON, or copy the API cURL snippet to call this service from n8n or any backend.",
      capGroupTag: "GROUP",
      capGroupTitle: "Groups & Feeds",
      capGroupDesc: "Metadata, posts, photos, videos, comments, nested replies, and group members.",
      capProfileTag: "PROFILE",
      capProfileTitle: "Profiles, Contacts & Followers",
      capProfileDesc: "About info, phones, emails, WhatsApp, socials, posts, reels, followers & followees.",
      capMarketTag: "MARKETPLACE",
      capMarketTitle: "Listings & Local Search",
      capMarketDesc: "Scrape listing details or search by city, radius, price range, condition & sort order.",
      capApiTag: "REST API",
      capApiTitle: "Sync & Async Endpoints",
      capApiDesc: "Call POST /api/v1/scrape directly or inspect interactive OpenAPI docs at /docs.",
      itemsWord: "items",
      viewCards: "Cards",
      viewJson: "Raw JSON",
      copyJson: "Copy JSON",
      copied: "Copied!",
      copyFailed: "Copy failed",
      downloadJson: "JSON",
      downloadCsv: "CSV (Excel)",
      filterPlaceholder: "Filter results by keyword, author, location…",
      minReactPlaceholder: "Min 👍",
      filterLeadsOnly: "Phone / Link only",
      loadMore: "Load Next Batch →",
      cookiesModalTitle: "Facebook Accounts & Cookies Manager",
      cookiesModalDesc: 'Paste cookies from facebook.com in any format: Cookie-Editor JSON array, {"c_user":"...","xs":"..."}, or raw header c_user=...; xs=.... Saving cookies for the same Facebook UID updates that account; a new UID adds a new account.',
      cookiesPlaceholder: 'Paste JSON array, {"c_user":"...","xs":"..."}, or raw c_user=...; xs=...; datr=...; sb=...',
      clearCookies: "Clear Cookies",
      verifyLive: "Verify Live",
      verifying: "Verifying…",
      cancel: "Cancel",
      saveCookies: "Save Cookies",
      apiKeyModalTitle: "Server API Key",
      apiKeyModalDesc: "This deployment requires an API_KEY. It is stored only in your browser and sent via X-API-Key.",
      apiKeyPlaceholder: "Paste API key…",
      saveKey: "Save Key",
      curlModalTitle: "REST API Snippet (Current Settings)",
      curlModalDesc: "Call POST /api/v1/scrape synchronously from n8n, Python, Node, or curl (returns JSON + next_cursor_state). Full schema at /docs.",
      close: "Close",
      copyCurl: "Copy cURL",
      modeNames: {
        group: "Group",
        profile: "Profile / Page",
        post: "Post / Media",
        search: "Search",
        ads: "Ad Library",
        marketplace: "Marketplace",
      },
      optionsSuffix: (m) => `${m} options`,
      limitPosts: "Max Posts",
      limitResults: "Max Results",
      limitAds: "Max Ads",
      limitListings: "Max Listings",
      commentsPerPost: "Comments / Post",
      maxComments: "Max Comments",
      autoPrefix: "Auto → ",
      modePrefix: "Mode: ",
      cookiesReady: (n) => `Cookies Ready (${n}) · Edit`,
      cookiesIncomplete: "Cookies Incomplete · Fix",
      cookiesAdd: "+ Add Cookies",
      cookiesReadyHint: "Session cookies loaded — click 'Cookies Ready' anytime to verify or refresh.",
      cookiesIncompleteHint: "Missing c_user or xs cookies. Click topbar button to paste fresh cookies.",
      cookiesAddHint: "Add cookies for Groups/Members, or test public Profiles/Ads anonymously.",
      cachedOps: (n) => `Cached ops: ${n}`,
      statusRunning: "RUNNING",
      statusLoadingMore: "LOADING MORE",
      statusDone: "DONE",
      statusStopped: "STOPPED",
      statusError: "ERROR",
      statusDisconnected: "DISCONNECTED",
      openOnFb: "Open on Facebook ↗",
      openItem: "Open ↗",
      videoLink: "Video ↗",
      inspectJson: "{ } JSON",
      hideJson: "Hide JSON",
      noTextPlaceholder: "(No text — media or link attachment)",
      commentsHeading: (n) => `Comments (${n})`,
      shownCount: (v, t) => (v === t ? `${t} shown` : `Showing ${v} / ${t}`),
      runningTimer: (s) => `Running · ${s}s`,
      doneTimer: (s) => `Done · ${s}s`,
      stoppedTimer: (s) => `Stopped · ${s}s`,
      failedTimer: (s) => `Failed · ${s}s`,
    },
    ar: {
      pageTitle: "أداة سحب بيانات فيسبوك — FB GQL",
      langBtn: "EN",
      brandTitle: "أداة سحب بيانات فيسبوك",
      brandSub: "حط أي رابط فيسبوك أو كلمة بحث · اختار الإعدادات · وشوف النتائج لايف فوراً",
      step1: "١. رابط فيسبوك أو كلمة البحث",
      inputPlaceholder: "الصق رابط جروب أو صفحة أو بوست أو كلمة بحث…",
      detectDefault: "بتتعرف تلقائياً على: الجروبات، البروفايلات والصفحات، البوستات والريلز، الماركت بليس، البحث، والإعلانات.",
      tryFast: "جرّب بسرعة:",
      presetGroup: "جروب عام (تجربة)",
      presetProfile: "صفحة IShowSpeed",
      presetPost: "بوست تجريبي",
      presetSearch: "بحث عن جروبات",
      presetAds: "مكتبة الإعلانات",
      presetMarket: "الماركت بليس",
      step2: "٢. نوع السحب",
      step2Hint: "تقدر تغيّره يدوي لو حابب",
      modeAuto: "تلقائي",
      modeGroup: "جروب",
      modeProfile: "بروفايل",
      modePost: "بوست",
      modeSearch: "بحث",
      modeAds: "إعلانات",
      modeMarket: "السوق",
      step3: "٣. الخيارات",
      optFeedTab: "نوع المحتوى",
      optFeedPosts: "البوستات (الجدول الزمني)",
      optFeedPhotos: "الصور",
      optFeedVideos: "الفيديوهات / الريلز",
      optMembersLimit: "عدد الأعضاء",
      optFollowersLimit: "عدد المتابعين",
      optFolloweesLimit: "من يتابعهم",
      optReactorsLimit: "عدد المتفاعلين",
      optSearchFilter: "فلتر البحث",
      optSearchGroups: "جروبات",
      optSearchProfiles: "أشخاص",
      optSearchPages: "صفحات",
      optSearchPosts: "بوستات",
      optSearchAll: "الكل",
      optAdStatus: "حالة الإعلان",
      optAdActive: "نشط فقط",
      optAdAll: "الكل",
      optAdInactive: "غير نشط",
      optAdCountry: "الدولة (مثل EG / SA / ALL)",
      optAdPageId: "رقم الصفحة (اختياري، 0 = كل الصفحات)",
      optMarketCity: "المدينة",
      cityCairo: "القاهرة، مصر",
      cityAlex: "الإسكندرية، مصر",
      cityRiyadh: "الرياض، السعودية",
      cityDubai: "دبي، الإمارات",
      cityLondon: "لندن",
      cityNY: "نيويورك",
      cityCustom: "إحداثيات يدوية",
      optMarketRadius: "نطاق البحث (كم)",
      optMarketLat: "خط العرض (Lat)",
      optMarketLng: "خط الطول (Lng)",
      optMarketPriceMin: "أقل سعر",
      optMarketPriceMax: "أعلى سعر (فاضي = الكل)",
      anyPlaceholder: "أي قيمة",
      optMarketCondition: "حالة المنتج",
      condAny: "الكل",
      condNew: "جديد",
      condLikeNew: "مستعمل — كالجديد",
      condGood: "مستعمل — جيد",
      condFair: "مستعمل — مقبول",
      optMarketSort: "الترتيب حسب",
      sortDefault: "الافتراضي",
      sortNewest: "الأحدث أولاً",
      sortPriceAsc: "السعر: الأقل للأعلى",
      sortPriceDesc: "السعر: الأعلى للأقل",
      sortNearest: "الأقرب مسافة",
      optMarketDays: "منشور خلال آخر كام يوم (اختياري)",
      optIncludeReplies: "سحب الردود على التعليقات (حتى ٣ ردود لكل تعليق)",
      optFullMeta: "سحب التفاصيل الكاملة لكل عنصر (أبطأ شوية)",
      optExactMatch: "تطابق تام مع كلمة البحث",
      optSafetySummary: "إعدادات الأمان والشبكة (تأخير / بروكسي)",
      optDelaySec: "تأخير عشوائي بين الطلبات (ثانية)",
      optProxy: "رابط البروكسي (اختياري)",
      useCookiesTitle: "استخدام حساب كوكيز محفوظ",
      useCookiesDefaultHint: "مطلوبة للجروبات والأعضاء والحسابات الخاصة.",
      manageAccounts: "إدارة",
      savedAccountsTitle: "الحسابات المحفوظة",
      savedAccountsTitleCount: (n) => `الحسابات المحفوظة (${n})`,
      enableAutoRotate: "تفعيل التبديل التلقائي",
      autoRotateEnabled: "التبديل التلقائي مفعّل ✓",
      autoRotateOption: (n) => `↻ تبديل تلقائي (${n} حسابات + بديل تلقائي)`,
      addAccountHeading: "إضافة أو تحديث حساب",
      accountLabelField: "اسم الحساب (اختياري)",
      accountLabelPlaceholder: "مثلاً: حساب محمد ١",
      accountProxyField: "بروكسي خاص بالحساب (اختياري)",
      saveAccount: "إضافة / حفظ الحساب",
      noAccountsYet: "مفيش حسابات كوكيز محفوظة لسه. ضيف أول حساب فيسبوك تحت.",
      btnUse: "استخدم",
      btnActive: "شغال",
      btnVerify: "فحص",
      btnDelete: "حذف",
      confirmDeleteAccount: (label) => `حذف الحساب المحفوظ «${label}»؟`,
      statusLabels: {
        valid: "شغال ✓",
        expired: "منتهي",
        checkpoint: "Checkpoint",
        rate_limited: "حد سرعة",
        unauthenticated: "غير صالح",
        unknown: "لم يُفحص",
      },
      pillAccountsAuto: (n) => `الحسابات: ${n} · تبديل تلقائي`,
      pillAccountSingle: (label, n) => (n > 1 ? `${label} (${n} حسابات)` : `${label} · الحسابات`),
      accountsHintAuto: (n) => `التبديل التلقائي شغال بين ${n} حسابات مع تحويل تلقائي لو حساب وقع.`,
      accountsHintActive: (label, n) =>
        n > 1
          ? `الحساب النشط: ${label} (${n} حسابات محفوظة — بدّل من هنا أو اضغط إدارة).`
          : `الحساب النشط: ${label} — اضغط إدارة للفحص أو إضافة حسابات احتياطية.`,
      runScrape: "ابدأ السحب الآن",
      stopScrape: "إيقاف السحب",
      stopping: "جاري الإيقاف…",
      liveActivity: "النشاط المباشر",
      idle: "جاهز",
      logWaiting: "في انتظار التشغيل. العمليات المحفوظة بتشتغل في ثواني، وأول مرة بيتم اكتشافها تلقائياً.",
      updateCookies: "تحديث الكوكيز",
      emptyEyebrow: "لوحة التجربة السريعة",
      emptyTitle: "حط أي رابط من فيسبوك على اليمين واضغط «ابدأ السحب الآن».",
      emptyDesc: "النتائج بتظهر قدامك مباشرة أول بأول، وتقدر توقف في أي لحظة وتفلتر النتائج بالكلمات أو أرقام الموبايل، وتحملهم في ملف Excel (CSV) أو JSON بضغطة واحدة.",
      capGroupTag: "الجروبات",
      capGroupTitle: "الجروبات العامة والخاصة",
      capGroupDesc: "اسحب البوستات، الصور، الفيديوهات، التعليقات، الردود، وأعضاء الجروب.",
      capProfileTag: "الصفحات والبروفايلات",
      capProfileTitle: "بيانات الحساب والتواصل",
      capProfileDesc: "اسحب أرقام الموبايل، الإيميلات، واتساب، الروابط، البوستات، والمتابعين.",
      capMarketTag: "الماركت بليس",
      capMarketTitle: "إعلانات البيع والشراء",
      capMarketDesc: "ابحث بالمدينة، السعر، المسافة، وحالة المنتج، أو اسحب تفاصيل إعلان محدد.",
      capApiTag: "مكتبة الإعلانات والبحث",
      capApiTitle: "البحث وإعلانات المنافسين",
      capApiDesc: "ابحث في جروبات وصفحات فيسبوك أو راقب الإعلانات النشطة في أي دولة.",
      itemsWord: "نتيجة",
      viewCards: "بطاقات",
      viewJson: "كود JSON",
      copyJson: "نسخ JSON",
      copied: "تم النسخ!",
      copyFailed: "فشل النسخ",
      downloadJson: "تحميل JSON",
      downloadCsv: "تحميل Excel (CSV)",
      filterPlaceholder: "ابحث جوا النتائج بكلمة أو اسم أو مكان…",
      minReactPlaceholder: "أقل 👍",
      filterLeadsOnly: "أرقام موبايل / روابط فقط",
      loadMore: "تحميل المزيد من النتائج ←",
      cookiesModalTitle: "إدارة حسابات وكوكيز فيسبوك",
      cookiesModalDesc: 'الصق كوكيز حسابك من facebook.com بأي صيغة: ملف JSON من إضافة Cookie-Editor، أو {"c_user":"...","xs":"..."}، أو سطر Cookie عادي. نفس رقم الحساب بيحدّثه، وأي حساب جديد بيتضاف للقائمة.',
      cookiesPlaceholder: 'الصق JSON من Cookie-Editor أو c_user=...; xs=...; datr=...; sb=...',
      clearCookies: "مسح الكوكيز",
      verifyLive: "فحص الكوكيز لايف",
      verifying: "جاري الفحص…",
      cancel: "إلغاء",
      saveCookies: "حفظ الكوكيز",
      apiKeyModalTitle: "مفتاح الـ API",
      apiKeyModalDesc: "السيرفر ده محمي بمفتاح API. بيتحفظ في متصفحك بس.",
      apiKeyPlaceholder: "الصق مفتاح الـ API…",
      saveKey: "حفظ المفتاح",
      curlModalTitle: "كود الربط (API cURL)",
      curlModalDesc: "تقدر تستخدم الكود ده مباشرة من n8n أو أي سيرفر تاني على رابط POST /api/v1/scrape.",
      close: "إغلاق",
      copyCurl: "نسخ الكود",
      modeNames: {
        group: "جروب",
        profile: "بروفايل / صفحة",
        post: "بوست / ريل",
        search: "بحث",
        ads: "مكتبة الإعلانات",
        marketplace: "الماركت بليس",
      },
      optionsSuffix: (m) => `خيارات: ${m}`,
      limitPosts: "عدد البوستات",
      limitResults: "عدد النتائج",
      limitAds: "عدد الإعلانات",
      limitListings: "عدد المنتجات",
      commentsPerPost: "التعليقات لكل بوست",
      maxComments: "عدد التعليقات",
      autoPrefix: "تلقائي ← ",
      modePrefix: "الوضع: ",
      cookiesReady: (n) => `الكوكيز جاهزة (${n}) · تعديل`,
      cookiesIncomplete: "الكوكيز ناقصة · تعديل",
      cookiesAdd: "+ إضافة كوكيز",
      cookiesReadyHint: "الكوكيز محمّلة — اضغط على «الكوكيز جاهزة» فوق في أي وقت للفحص أو التحديث.",
      cookiesIncompleteHint: "ناقص c_user أو xs. اضغط فوق للصق كوكيز جديدة.",
      cookiesAddHint: "ضيف كوكيز لسحب الجروبات، أو جرّب الصفحات العامة والإعلانات بدون كوكيز.",
      cachedOps: (n) => `عمليات جاهزة: ${n}`,
      statusRunning: "جاري السحب",
      statusLoadingMore: "جاري تحميل المزيد",
      statusDone: "تم بنجاح",
      statusStopped: "تم الإيقاف",
      statusError: "حدث خطأ",
      statusDisconnected: "انقطع الاتصال",
      openOnFb: "فتح على فيسبوك ↗",
      openItem: "فتح ↗",
      videoLink: "فيديو ↗",
      inspectJson: "{ } JSON",
      hideJson: "إخفاء JSON",
      noTextPlaceholder: "(بدون نص — صورة أو فيديو أو رابط)",
      commentsHeading: (n) => `التعليقات (${n})`,
      shownCount: (v, t) => (v === t ? `معروض ${t}` : `معروض ${v} من ${t}`),
      runningTimer: (s) => `شغال · ${s}ث`,
      doneTimer: (s) => `خلص · ${s}ث`,
      stoppedTimer: (s) => `اتوقف · ${s}ث`,
      failedTimer: (s) => `خطأ · ${s}ث`,
    },
  };

  function detectInitialLang() {
    const qs = new URLSearchParams(window.location.search);
    if (window.location.pathname.startsWith("/ar") || qs.get("lang") === "ar") return "ar";
    if (qs.get("lang") === "en") return "en";
    return localStorage.getItem(STORAGE_LANG) === "ar" ? "ar" : "en";
  }

  const state = {
    lang: detectInitialLang(),
    modeOverride: "auto",
    detectedMode: "group",
    activeJobId: null,
    eventSource: null,
    timerHandle: null,
    startedAtMs: 0,
    viewMode: "cards",
    metadata: null,
    items: [],
    parsed: null,
    runStatus: "idle",
    nextCursorState: null,
    lastPayload: null,
    apiKeyRequired: false,
    apiKey: localStorage.getItem(STORAGE_API_KEY) || "",
    accounts: [],
    activeAccountId: null,
    autoRotate: false,
  };

  function t(key) {
    return (I18N[state.lang] && I18N[state.lang][key]) ?? I18N.en[key] ?? key;
  }

  // Elements
  const langToggleBtn = $("langToggleBtn");
  const form = $("scrapeForm");
  const targetInput = $("targetInput");
  const clearInputBtn = $("clearInputBtn");
  const detectBadge = $("detectBadge");
  const detectCaption = $("detectCaption");
  const modeTabs = $("modeTabs");
  const optionsModeLabel = $("optionsModeLabel");
  const limitLabel = $("limitLabel");
  const commentsLabel = $("commentsLabel");
  const commentsLimit = $("commentsLimit");
  const useCookies = $("useCookies");
  const authHint = $("authHint");
  const accountPickerRow = $("accountPickerRow");
  const accountSelect = $("accountSelect");
  const manageAccountsBtn = $("manageAccountsBtn");
  const startBtn = $("startBtn");
  const stopBtn = $("stopBtn");

  const cookiePill = $("cookiePill");
  const apiKeyPill = $("apiKeyPill");
  const cachePill = $("cachePill");
  const versionPill = $("versionPill");
  const curlModalBtn = $("curlModalBtn");

  const liveTimer = $("liveTimer");
  const discoveryBar = $("discoveryBar");
  const discoveryLabel = $("discoveryLabel");
  const discoveryPct = $("discoveryPct");
  const discoveryFill = $("discoveryFill");
  const logStream = $("logStream");

  const errorBanner = $("errorBanner");
  const errorCode = $("errorCode");
  const errorMessage = $("errorMessage");
  const errorHint = $("errorHint");
  const errorCookiesBtn = $("errorCookiesBtn");
  const errorClose = $("errorClose");

  const emptyState = $("emptyState");
  const resultsWorkspace = $("resultsWorkspace");
  const runStatusBadge = $("runStatusBadge");
  const itemCount = $("itemCount");
  const toolbarElapsed = $("toolbarElapsed");
  const metadataCard = $("metadataCard");
  const filterBar = $("filterBar");
  const filterQuery = $("filterQuery");
  const filterMinReactions = $("filterMinReactions");
  const filterLeadsOnly = $("filterLeadsOnly");
  const filterCount = $("filterCount");
  const cardsView = $("cardsView");
  const loadMoreWrap = $("loadMoreWrap");
  const loadMoreBtn = $("loadMoreBtn");
  const rawJsonView = $("rawJsonView");
  const copyJsonBtn = $("copyJsonBtn");
  const downloadJsonBtn = $("downloadJsonBtn");
  const downloadCsvBtn = $("downloadCsvBtn");

  // Modals
  const cookiesModal = $("cookiesModal");
  const accountsList = $("accountsList");
  const savedAccountsTitle = $("savedAccountsTitle");
  const enableAutoRotateBtn = $("enableAutoRotateBtn");
  const accountLabelInput = $("accountLabelInput");
  const accountProxyInput = $("accountProxyInput");
  const cookiesTextarea = $("cookiesTextarea");
  const cookiesFeedback = $("cookiesFeedback");
  const verifyCookiesBtn = $("verifyCookiesBtn");
  const saveCookiesBtn = $("saveCookiesBtn");

  const apiKeyModal = $("apiKeyModal");
  const apiKeyInput = $("apiKeyInput");
  const saveApiKeyBtn = $("saveApiKeyBtn");

  const curlModal = $("curlModal");
  const curlSnippetPre = $("curlSnippetPre");
  const copyCurlBtn = $("copyCurlBtn");

  const LEAD_REGEX = /(?:\+?\d[\d\s\-()]{7,}\d|https?:\/\/\S+|wa\.me\/\S+)/i;

  function applyLanguage() {
    const isAr = state.lang === "ar";
    document.documentElement.lang = state.lang;
    document.documentElement.dir = isAr ? "rtl" : "ltr";
    document.title = t("pageTitle");
    langToggleBtn.textContent = t("langBtn");

    document.querySelectorAll("[data-i18n]").forEach((el) => {
      const val = t(el.dataset.i18n);
      if (typeof val === "string") el.textContent = val;
    });
    document.querySelectorAll("[data-i18n-placeholder]").forEach((el) => {
      const val = t(el.dataset.i18nPlaceholder);
      if (typeof val === "string") el.placeholder = val;
    });

    syncOptionsVisibility();
    refreshParsePreview();
    loadWorkspaceStatus();
    if (state.metadata) renderMetadata(state.metadata);
    applyFilters();
  }

  function authHeaders(extra = {}) {
    const headers = { ...extra };
    if (state.apiKey) headers["X-API-Key"] = state.apiKey;
    return headers;
  }

  function withApiKeyQuery(url) {
    if (!state.apiKey) return url;
    const sep = url.includes("?") ? "&" : "?";
    return `${url}${sep}api_key=${encodeURIComponent(state.apiKey)}`;
  }

  async function apiFetch(url, options = {}) {
    const res = await fetch(url, {
      ...options,
      headers: authHeaders(options.headers || {}),
    });
    if (res.status === 401 && state.apiKeyRequired) {
      openModal("apiKeyModal");
    }
    return res;
  }

  function escapeHtml(value) {
    return String(value ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#39;");
  }

  function safeUrl(url) {
    if (!url || typeof url !== "string") return null;
    try {
      const u = new URL(url);
      return u.protocol === "http:" || u.protocol === "https:" ? u.href : null;
    } catch {
      return null;
    }
  }

  function formatUtc(iso) {
    if (!iso) return "";
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return iso;
    return d.toLocaleString(state.lang === "ar" ? "ar-EG" : undefined, {
      year: "numeric",
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  }

  function openModal(id) {
    const el = $(id);
    if (el) el.hidden = false;
  }

  function closeModal(id) {
    const el = $(id);
    if (el) el.hidden = true;
  }

  function currentEffectiveMode() {
    return state.modeOverride === "auto" ? state.detectedMode : state.modeOverride;
  }

  function modeLabel(mode) {
    const names = t("modeNames");
    return (names && names[mode]) || mode;
  }

  function syncOptionsVisibility() {
    const mode = currentEffectiveMode();
    optionsModeLabel.textContent = t("optionsSuffix")(modeLabel(mode));

    document.querySelectorAll(".options-grid [data-modes]").forEach((el) => {
      const allowed = el.dataset.modes.split(",");
      el.hidden = !allowed.includes(mode);
    });

    if (mode === "group" || mode === "profile") {
      limitLabel.textContent = t("limitPosts");
      commentsLabel.textContent = t("commentsPerPost");
    } else if (mode === "post") {
      commentsLabel.textContent = t("maxComments");
      if (Number(commentsLimit.value) === 0) commentsLimit.value = "15";
    } else if (mode === "search") {
      limitLabel.textContent = t("limitResults");
    } else if (mode === "ads") {
      limitLabel.textContent = t("limitAds");
    } else if (mode === "marketplace") {
      limitLabel.textContent = t("limitListings");
    }
  }

  function buildPayload(cursorState = null) {
    const priceMaxRaw = $("marketPriceMax").value.trim();
    const daysRaw = $("marketDays").value.trim();
    const payload = {
      input: targetInput.value.trim(),
      mode: state.modeOverride,
      use_cookies: useCookies.checked,
      account_id: useCookies.checked && accountSelect && accountSelect.value ? accountSelect.value : null,
      limit: Number($("limitInput").value) || 0,
      comments_limit: Number(commentsLimit.value) || 0,
      include_replies: $("includeReplies").checked,
      members_limit: Number($("membersLimit").value) || 0,
      reactors_limit: Number($("reactorsLimit").value) || 0,
      followers_limit: Number($("followersLimit").value) || 0,
      followees_limit: Number($("followeesLimit").value) || 0,
      full_metadata: $("fullMetadata").checked,
      feed_kind: $("feedKind").value,
      filter_type: $("filterType").value,
      exact_match: $("exactMatch").checked,
      country: ($("adCountry").value || "ALL").trim().toUpperCase(),
      status: $("adStatus").value,
      page_id: ($("adPageId").value || "0").trim() || "0",
      marketplace_lat: Number($("marketLat").value) || 30.0444,
      marketplace_lng: Number($("marketLng").value) || 31.2357,
      marketplace_radius_km: Number($("marketRadius").value) || 100,
      marketplace_price_min: Number($("marketPriceMin").value) || 0,
      marketplace_price_max: priceMaxRaw ? Number(priceMaxRaw) : null,
      marketplace_condition: $("marketCondition").value || null,
      marketplace_last_n_days: daysRaw ? Number(daysRaw) : null,
      marketplace_sort_by: $("marketSort").value || null,
      delay_sec: Number($("delaySec").value) || 0,
      proxy: $("proxyInput").value.trim() || null,
    };
    if (cursorState) payload.cursor_state = cursorState;
    return payload;
  }

  let parseDebounce = null;
  async function refreshParsePreview() {
    const raw = targetInput.value.trim();
    clearInputBtn.hidden = !raw;

    if (!raw) {
      detectBadge.textContent = state.modeOverride === "auto" ? t("modeAuto") : modeLabel(state.modeOverride);
      detectCaption.textContent = t("detectDefault");
      syncOptionsVisibility();
      return;
    }

    try {
      const res = await apiFetch("/api/v1/parse", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ input: raw, mode: state.modeOverride }),
      });
      if (!res.ok) return;
      const parsed = await res.json();
      state.detectedMode = parsed.mode || "group";
      const prefix = state.modeOverride === "auto" ? t("autoPrefix") : t("modePrefix");
      detectBadge.textContent = `${prefix}${modeLabel(parsed.mode)}`;
      detectCaption.textContent =
        state.lang === "ar"
          ? `${modeLabel(parsed.mode)}: ${parsed.target || parsed.label}`
          : parsed.hint
            ? `${parsed.label} — ${parsed.hint}`
            : parsed.label;

      if (parsed.extra) {
        if (parsed.extra.filter_type) $("filterType").value = parsed.extra.filter_type;
        if (parsed.extra.country) $("adCountry").value = parsed.extra.country;
        if (parsed.extra.status) $("adStatus").value = parsed.extra.status;
        if (parsed.extra.page_id) $("adPageId").value = parsed.extra.page_id;
        if (parsed.extra.price_min != null) $("marketPriceMin").value = parsed.extra.price_min;
        if (parsed.extra.price_max != null) $("marketPriceMax").value = parsed.extra.price_max;
        if (parsed.extra.last_n_days != null) $("marketDays").value = parsed.extra.last_n_days;
      }

      syncOptionsVisibility();
    } catch {
      // ignore transient errors while typing
    }
  }

  function accountStatusLabel(status) {
    const map = t("statusLabels") || {};
    return map[status] || status || map.unknown || "Unchecked";
  }

  function renderAccountPicker() {
    const accounts = state.accounts || [];
    if (!useCookies.checked || accounts.length === 0) {
      accountPickerRow.hidden = true;
      return;
    }
    accountPickerRow.hidden = false;
    const opts = [];
    if (accounts.length >= 2) {
      opts.push(`<option value="auto">${escapeHtml(t("autoRotateOption")(accounts.length))}</option>`);
    }
    for (const acc of accounts) {
      const st = accountStatusLabel(acc.status);
      const uidPart = acc.user_id ? ` · ${acc.user_id}` : "";
      opts.push(`<option value="${escapeHtml(acc.id)}">${escapeHtml(`${acc.label}${uidPart} [${st}]`)}</option>`);
    }
    accountSelect.innerHTML = opts.join("");
    const desired = state.autoRotate && accounts.length >= 2
      ? "auto"
      : (state.activeAccountId && accounts.some((a) => a.id === state.activeAccountId)
          ? state.activeAccountId
          : accounts[0].id);
    accountSelect.value = desired;
  }

  function renderAccountsList() {
    const accounts = state.accounts || [];
    savedAccountsTitle.textContent = accounts.length
      ? t("savedAccountsTitleCount")(accounts.length)
      : t("savedAccountsTitle");

    enableAutoRotateBtn.hidden = accounts.length < 2;
    if (accounts.length >= 2) {
      enableAutoRotateBtn.textContent = state.autoRotate ? t("autoRotateEnabled") : t("enableAutoRotate");
      enableAutoRotateBtn.disabled = state.autoRotate;
    }

    if (!accounts.length) {
      accountsList.innerHTML = `<div class="accounts-empty">${escapeHtml(t("noAccountsYet"))}</div>`;
      return;
    }

    accountsList.innerHTML = "";
    for (const acc of accounts) {
      const row = document.createElement("div");
      const isActiveRow = Boolean(acc.is_active) && !state.autoRotate;
      row.className = `account-row${isActiveRow ? " is-active" : ""}`;

      const statusKey = acc.status || "unknown";
      const statusText = accountStatusLabel(statusKey);
      const metaParts = [];
      if (acc.user_id) metaParts.push(`UID ${acc.user_id}`);
      metaParts.push(`${acc.cookie_count || 0} cookies`);
      if (acc.user_agent_matched) metaParts.push("UA ✓");
      if (acc.proxy_masked) metaParts.push(`Proxy: ${acc.proxy_masked}`);

      row.innerHTML = `
        <div class="account-info">
          <div class="account-title">
            <span dir="auto">${escapeHtml(acc.label)}</span>
            <span class="account-status st-${escapeHtml(statusKey)}" title="${escapeHtml(acc.status_message || "")}">${escapeHtml(statusText)}</span>
          </div>
          <div class="account-meta" dir="ltr">${metaParts.map((m) => `<span>${escapeHtml(m)}</span>`).join("")}</div>
        </div>
        <div class="account-actions">
          <button type="button" class="btn btn-outline btn-compact acc-use-btn" ${isActiveRow ? "disabled" : ""}>${escapeHtml(isActiveRow ? t("btnActive") : t("btnUse"))}</button>
          <button type="button" class="btn btn-outline btn-compact acc-verify-btn">${escapeHtml(t("btnVerify"))}</button>
          <button type="button" class="btn btn-outline btn-danger-outline btn-compact acc-del-btn">${escapeHtml(t("btnDelete"))}</button>
        </div>
      `;

      row.querySelector(".acc-use-btn").addEventListener("click", async () => {
        try {
          const res = await apiFetch("/api/v1/accounts/active", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ account_id: acc.id }),
          });
          if (!res.ok) {
            const err = await res.json().catch(() => ({}));
            throw new Error(err.detail || "Failed to switch account.");
          }
          useCookies.checked = true;
          cookiesFeedback.textContent =
            state.lang === "ar" ? `تم التبديل إلى «${acc.label}».` : `Switched active account to "${acc.label}".`;
          cookiesFeedback.className = "modal-feedback ok";
          cookiesFeedback.hidden = false;
          await loadWorkspaceStatus();
        } catch (err) {
          cookiesFeedback.textContent = err.message;
          cookiesFeedback.className = "modal-feedback err";
          cookiesFeedback.hidden = false;
        }
      });

      const verifyBtn = row.querySelector(".acc-verify-btn");
      verifyBtn.addEventListener("click", async () => {
        const prev = verifyBtn.textContent;
        verifyBtn.disabled = true;
        verifyBtn.textContent = t("verifying");
        try {
          const res = await apiFetch(`/api/v1/accounts/${encodeURIComponent(acc.id)}/verify`, {
            method: "POST",
          });
          const data = await res.json();
          if (!res.ok) throw new Error(data.detail || "Verification failed.");
          let msg = `${acc.label}: [${String(data.status || "status").toUpperCase()}] ${data.message}`;
          if (state.lang === "ar") {
            if (data.status === "valid") msg = `✓ ${acc.label}: الكوكيز شغالة ومفعّلة (${data.user_id}).`;
            else if (data.status === "expired") msg = `✗ ${acc.label}: الكوكيز منتهية — الصق كوكيز جديدة لتحديث الحساب.`;
            else if (data.status === "checkpoint") msg = `⚠ ${acc.label}: فيسبوك عامل Checkpoint على الحساب.`;
          }
          cookiesFeedback.textContent = msg;
          cookiesFeedback.className = `modal-feedback ${data.valid ? "ok" : "err"}`;
          cookiesFeedback.hidden = false;
          await loadWorkspaceStatus();
        } catch (err) {
          cookiesFeedback.textContent = err.message;
          cookiesFeedback.className = "modal-feedback err";
          cookiesFeedback.hidden = false;
        } finally {
          verifyBtn.disabled = false;
          verifyBtn.textContent = prev;
        }
      });

      row.querySelector(".acc-del-btn").addEventListener("click", async () => {
        if (!window.confirm(t("confirmDeleteAccount")(acc.label))) return;
        try {
          const res = await apiFetch(`/api/v1/accounts/${encodeURIComponent(acc.id)}`, {
            method: "DELETE",
          });
          if (!res.ok) {
            const err = await res.json().catch(() => ({}));
            throw new Error(err.detail || "Failed to delete account.");
          }
          cookiesFeedback.textContent =
            state.lang === "ar" ? `تم حذف الحساب «${acc.label}».` : `Deleted account "${acc.label}".`;
          cookiesFeedback.className = "modal-feedback ok";
          cookiesFeedback.hidden = false;
          await loadWorkspaceStatus();
        } catch (err) {
          cookiesFeedback.textContent = err.message;
          cookiesFeedback.className = "modal-feedback err";
          cookiesFeedback.hidden = false;
        }
      });

      accountsList.appendChild(row);
    }
  }

  async function loadWorkspaceStatus() {
    try {
      const hRes = await fetch("/health");
      if (hRes.ok) {
        const health = await hRes.json();
        state.apiKeyRequired = Boolean(health.api_key_required);
        apiKeyPill.hidden = !state.apiKeyRequired;
        if (state.apiKeyRequired) {
          apiKeyPill.textContent = state.apiKey
            ? (state.lang === "ar" ? "مفتاح API محفوظ" : "API Key Set")
            : (state.lang === "ar" ? "أدخل مفتاح API" : "Set API Key");
          apiKeyPill.className = `status-pill status-btn ${state.apiKey ? "status-ok" : "status-warn"}`;
        }
      }

      const res = await apiFetch("/api/v1/status");
      if (!res.ok) {
        if (res.status === 401) {
          cookiePill.textContent = state.lang === "ar" ? "مقفول (API Key)" : "Locked (API Key)";
          cookiePill.className = "status-pill status-btn status-warn";
        }
        return;
      }
      const data = await res.json();
      state.accounts = data.accounts || [];
      state.activeAccountId = data.active_account_id || null;
      state.autoRotate = Boolean(data.auto_rotate);

      const acctCount = state.accounts.length;
      const activeAcc = state.accounts.find((a) => a.id === state.activeAccountId) || state.accounts[0] || null;

      if (acctCount > 0 && data.has_session_cookies) {
        if (state.autoRotate && acctCount >= 2) {
          cookiePill.textContent = t("pillAccountsAuto")(acctCount);
          authHint.textContent = t("accountsHintAuto")(acctCount);
        } else {
          const label = (activeAcc && activeAcc.label) || data.active_account_label || "Account";
          cookiePill.textContent = t("pillAccountSingle")(label, acctCount);
          authHint.textContent = t("accountsHintActive")(label, acctCount);
        }
        cookiePill.className = "status-pill status-btn status-ok";
      } else if (data.has_session_cookies) {
        cookiePill.textContent = t("cookiesReady")(data.cookie_count);
        cookiePill.className = "status-pill status-btn status-ok";
        authHint.textContent = t("cookiesReadyHint");
      } else if (data.cookies_present) {
        cookiePill.textContent = t("cookiesIncomplete");
        cookiePill.className = "status-pill status-btn status-warn";
        authHint.textContent = t("cookiesIncompleteHint");
      } else {
        cookiePill.textContent = t("cookiesAdd");
        cookiePill.className = "status-pill status-btn status-warn";
        useCookies.checked = false;
        authHint.textContent = t("cookiesAddHint");
      }

      renderAccountPicker();
      renderAccountsList();

      const opCount = (data.cached_operations || []).length;
      cachePill.textContent = t("cachedOps")(opCount);
      cachePill.title = (data.cached_operations || []).join("\n") || "No operations cached yet";
      versionPill.textContent = `fgs v${data.scraper_version}`;
    } catch {
      cookiePill.textContent = state.lang === "ar" ? "السيرفر غير متصل" : "Server offline?";
      cookiePill.className = "status-pill status-btn status-warn";
    }
  }

  function appendLog(message, ts = null, level = "") {
    if (logStream.querySelector(".log-empty")) logStream.innerHTML = "";
    const line = document.createElement("div");
    line.className = `log-line ${level ? `log-${level}` : ""}`;
    const stamp = ts !== null ? `${Number(ts).toFixed(1)}s` : "0.0s";
    line.innerHTML = `<span class="log-ts">[${escapeHtml(stamp)}]</span><span class="log-msg">${escapeHtml(message)}</span>`;
    logStream.appendChild(line);
    logStream.scrollTop = logStream.scrollHeight;
  }

  function setRunningUI(running) {
    startBtn.hidden = running;
    stopBtn.hidden = !running;
    stopBtn.disabled = false;
    stopBtn.textContent = t("stopScrape");
    loadMoreBtn.disabled = running;

    if (running) {
      state.startedAtMs = Date.now();
      clearInterval(state.timerHandle);
      state.timerHandle = setInterval(() => {
        const secs = ((Date.now() - state.startedAtMs) / 1000).toFixed(1);
        liveTimer.textContent = t("runningTimer")(secs);
        toolbarElapsed.textContent = `${secs}s`;
      }, 200);
    } else {
      clearInterval(state.timerHandle);
      state.timerHandle = null;
    }
  }

  function setRunBadge(status, label) {
    state.runStatus = status;
    runStatusBadge.textContent = label || status.toUpperCase();
    runStatusBadge.className = `run-badge state-${status}`;
  }

  function showError(code, message, hint) {
    errorCode.textContent = code || "Error";
    errorMessage.textContent = message || "Something went wrong.";
    errorCookiesBtn.hidden = !["SessionExpiredError", "LoginRequiredError", "FileNotFoundError"].includes(code);
    let displayHint = hint;
    if (state.lang === "ar") {
      if (code === "SessionExpiredError") {
        displayHint = "انتهت صلاحية كوكيز فيسبوك — اضغط «تحديث الكوكيز» والصق كوكيز جديدة من حسابك.";
      } else if (code === "LoginRequiredError") {
        displayHint = "فيسبوك بيطلب تسجيل دخول للمحتوى ده — فعّل «استخدام الكوكيز المحفوظة» واضغط «تحديث الكوكيز».";
      } else if (code === "RateLimitExceededError") {
        displayHint = "فيسبوك عمل حظر مؤقت لسرعة الطلبات — استنى دقيقة أو زوّد التأخير بين الطلبات.";
      }
    }
    if (displayHint) {
      errorHint.textContent = displayHint;
      errorHint.hidden = false;
    } else {
      errorHint.hidden = true;
    }
    errorBanner.hidden = false;
  }

  function hideError() {
    errorBanner.hidden = true;
  }

  function extractContactChips(meta) {
    const chips = [];
    if (meta.current_location) chips.push(`📍 ${meta.current_location}`);
    if (meta.hometown && meta.hometown !== meta.current_location) chips.push(`🏠 ${meta.hometown}`);
    if (meta.business_address) chips.push(`🏢 ${meta.business_address}`);
    if (meta.business_rating) chips.push(`⭐ ${meta.business_rating}`);
    if (meta.business_hours) chips.push(`🕒 ${meta.business_hours}`);

    for (const c of meta.contacts || []) {
      if (!c || typeof c !== "object") continue;
      for (const p of c.phones || []) if (p.name) chips.push(`📞 ${p.name}`);
      for (const e of c.emails || []) if (e.name) chips.push(`✉️ ${e.name}`);
      for (const w of c.whatsapp_number || []) if (w.name) chips.push(`WhatsApp: ${w.name}`);
      for (const s of c.socials || []) if (s.name) chips.push(`${s.type || "Social"}: ${s.name}`);
    }
    for (const w of meta.works || []) {
      if (w && w.company) chips.push(`💼 ${w.company}`);
    }
    for (const l of meta.links || []) {
      if (l && l.link) chips.push(`🔗 ${l.link}`);
    }
    return chips;
  }

  function renderMetadata(meta) {
    state.metadata = meta;
    if (!meta) {
      metadataCard.hidden = true;
      return;
    }
    metadataCard.hidden = false;

    const avatarUrl = safeUrl(meta.profile_picture_url);
    const linkUrl = safeUrl(meta.url);
    const title =
      meta.display_name ||
      meta.query ||
      (meta.ad_id ? `Ad #${meta.ad_id}` : null) ||
      (meta.listing_id ? `Listing #${meta.listing_id}` : null) ||
      (meta.kind === "post" ? `Post #${meta.id}` : "Target");

    const chips = [];
    if (meta.id) chips.push(`ID: ${meta.id}`);
    if (meta.member_count) chips.push(meta.member_count);
    if (meta.privacy_info) chips.push(meta.privacy_info);
    if (meta.followers_count) chips.push(`${meta.followers_count} ${state.lang === "ar" ? "متابع" : "followers"}`);
    if (meta.followees_count) chips.push(`${meta.followees_count} ${state.lang === "ar" ? "يتابع" : "following"}`);
    if (meta.is_verified) chips.push(state.lang === "ar" ? "حساب موثّق ✓" : "Verified ✓");
    if (meta.category) chips.push(meta.category);
    if (meta.filter_type) chips.push(`Filter: ${meta.filter_type}`);
    if (meta.country) chips.push(`Country: ${meta.country}`);
    if (meta.status) chips.push(`Status: ${meta.status}`);
    if (meta.radius_km) chips.push(`${meta.radius_km}km`);
    if (meta.reaction_count != null) chips.push(`👍 ${meta.reaction_count}`);
    if (meta.comments_count != null) chips.push(`💬 ${meta.comments_count}`);
    if (meta.share_count != null) chips.push(`↗ ${meta.share_count}`);

    const desc = meta.description || meta.biography || meta.text || "";
    const contactChips = extractContactChips(meta);

    metadataCard.innerHTML = `
      <div class="meta-top">
        ${avatarUrl ? `<img class="meta-avatar" src="${escapeHtml(avatarUrl)}" alt="" referrerpolicy="no-referrer" onerror="this.hidden=true" />` : ""}
        <div style="min-width:0; flex:1;">
          <h3 class="meta-title" dir="auto">${escapeHtml(title)}</h3>
          <div class="meta-sub">
            ${chips.map((c) => `<span>${escapeHtml(c)}</span>`).join("")}
            ${linkUrl ? `<a class="meta-link" href="${escapeHtml(linkUrl)}" target="_blank" rel="noopener noreferrer">${escapeHtml(t("openOnFb"))}</a>` : ""}
          </div>
          ${desc ? `<p class="meta-desc" dir="auto">${escapeHtml(desc)}</p>` : ""}
          ${
            contactChips.length
              ? `<div class="meta-contacts">${contactChips
                  .map((c) => `<span class="contact-chip" dir="auto">${escapeHtml(c)}</span>`)
                  .join("")}</div>`
              : ""
          }
        </div>
      </div>
    `;
  }

  function renderCommentsHtml(comments) {
    if (!comments || !comments.length) return "";
    const rows = comments
      .map((c) => {
        const who = (c.owner && (c.owner.display_name || c.owner.username)) || "User";
        const repliesHtml = (c.replies || [])
          .map((r) => {
            const rWho = (r.owner && (r.owner.display_name || r.owner.username)) || "User";
            return `<div class="comment-reply" dir="auto"><strong>${escapeHtml(rWho)}:</strong> ${escapeHtml(r.text || "")}</div>`;
          })
          .join("");
        return `
          <div class="comment-item" dir="auto">
            <strong>${escapeHtml(who)}</strong>: ${escapeHtml(c.text || "")}
            ${repliesHtml}
          </div>
        `;
      })
      .join("");
    return `<div class="comments-box"><div class="comments-title">${escapeHtml(t("commentsHeading")(comments.length))}</div>${rows}</div>`;
  }

  function itemMatchesFilters(item) {
    const q = filterQuery.value.trim().toLowerCase();
    const minReact = Number(filterMinReactions.value) || 0;
    const leadsOnly = filterLeadsOnly.checked;

    if (minReact > 0 && (Number(item.reaction_count) || 0) < minReact) {
      return false;
    }

    const owner = item.owner || {};
    const commentsBlob = (item.comments || []).map((c) => c.text || "").join(" ");
    const searchable = [
      item.text,
      item.headline,
      item.title,
      item.description,
      item.location_text,
      item.display_name,
      owner.display_name,
      owner.username,
      commentsBlob,
    ]
      .filter(Boolean)
      .join(" ");

    if (q && !searchable.toLowerCase().includes(q)) return false;
    if (leadsOnly && !LEAD_REGEX.test(searchable)) return false;
    return true;
  }

  function applyFilters() {
    const total = state.items.length;
    filterBar.hidden = total === 0;
    if (total === 0) return;

    let visible = 0;
    cardsView.querySelectorAll(".item-card").forEach((card, idx) => {
      const item = state.items[idx];
      const match = item ? itemMatchesFilters(item) : true;
      card.hidden = !match;
      if (match) visible += 1;
    });

    filterCount.textContent = t("shownCount")(visible, total);
  }

  function createItemCard(item, index) {
    const card = document.createElement("article");
    card.className = "item-card";

    const owner = item.owner || {};
    const authorLabel =
      item.kind === "listing"
        ? item.title || `Listing #${item.id}`
        : owner.display_name || owner.username || item.display_name || (item.id ? `ID ${item.id}` : `#${index}`);
    const authorHref = safeUrl(item.kind === "listing" ? item.url : owner.url || item.url);
    const postHref = safeUrl(item.url || item.link_url);
    const timestamp = formatUtc(item.created_at_utc || item.start_date_utc);
    const modelTag = item.model || item.kind || "Item";

    let priceHtml = "";
    if (item.price != null) {
      const curr = item.currency ? `${item.currency} ` : "";
      priceHtml = `<span class="price-badge">${escapeHtml(curr + item.price)}</span>`;
      if (item.strikethrough_price != null) {
        priceHtml += `<span class="price-strike">${escapeHtml(curr + item.strikethrough_price)}</span>`;
      }
    }

    let bodyText = item.text || "";
    if (!bodyText && item.headline) bodyText = item.headline;
    if (!bodyText && item.join_status) bodyText = item.join_status;
    if (!bodyText && item.reaction_type) bodyText = item.reaction_type;
    if (!bodyText && item.member_count) {
      bodyText = [item.member_count, item.privacy_info, item.category].filter(Boolean).join(" · ");
    }

    const images = (item.images || []).map(safeUrl).filter(Boolean);
    if (!images.length && item.profile_picture_url) {
      const pic = safeUrl(item.profile_picture_url);
      if (pic) images.push(pic);
    }

    const videos = (item.videos || [])
      .map((v) => ({ ...v, video_url: safeUrl(v.video_url) }))
      .filter((v) => v.video_url);

    const metrics = [];
    if (item.location_text) metrics.push(`📍 ${item.location_text}`);
    if (item.kind === "listing" && owner.display_name) metrics.push(owner.display_name);
    if (item.is_sold) metrics.push("SOLD");
    if (item.reaction_count != null) metrics.push(`👍 ${item.reaction_count}`);
    if (item.comments_count != null) metrics.push(`💬 ${item.comments_count}`);
    if (item.share_count != null) metrics.push(`↗ ${item.share_count}`);
    if (item.reply_count != null) metrics.push(`↳ ${item.reply_count}`);
    if (item.contribution_score != null) metrics.push(`Score: ${item.contribution_score}`);
    if (item.is_active != null) metrics.push(item.is_active ? "● Active" : "○ Inactive");
    if (item.cta_text) metrics.push(`CTA: ${item.cta_text}`);
    if (item.publisher_platforms && item.publisher_platforms.length) {
      metrics.push(item.publisher_platforms.join(", "));
    }

    const mediaHtml = images.length
      ? `<div class="card-media">${images
          .slice(0, 4)
          .map(
            (src) =>
              `<a href="${escapeHtml(src)}" target="_blank" rel="noopener noreferrer"><img src="${escapeHtml(
                src
              )}" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.parentElement.remove()" /></a>`
          )
          .join("")}</div>`
      : "";

    const videoHtml = videos.length
      ? `<div class="card-video">
          <video controls preload="metadata" referrerpolicy="no-referrer" src="${escapeHtml(videos[0].video_url)}"></video>
        </div>`
      : "";

    const jsonStr = JSON.stringify(item, null, 2);

    card.innerHTML = `
      <div class="card-head">
        <div class="card-author">
          <span class="card-index">#${index}</span>
          ${
            authorHref
              ? `<a class="author-name" href="${escapeHtml(authorHref)}" target="_blank" rel="noopener noreferrer" dir="auto">${escapeHtml(authorLabel)}</a>`
              : `<span class="author-name" dir="auto">${escapeHtml(authorLabel)}</span>`
          }
          <span class="model-chip">${escapeHtml(modelTag)}</span>
          ${priceHtml}
        </div>
        ${timestamp ? `<span class="card-time">${escapeHtml(timestamp)}</span>` : ""}
      </div>
      ${
        bodyText
          ? `<p class="card-text" dir="auto">${escapeHtml(bodyText)}</p>`
          : `<p class="card-text empty-text">${escapeHtml(t("noTextPlaceholder"))}</p>`
      }
      ${mediaHtml}
      ${videoHtml}
      ${renderCommentsHtml(item.comments)}
      <div class="card-footer">
        <div class="metrics">
          ${metrics.map((m) => `<span class="metric-chip">${escapeHtml(m)}</span>`).join("")}
        </div>
        <div class="card-links">
          ${videos.length ? `<a class="text-btn" href="${escapeHtml(videos[0].video_url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(t("videoLink"))}</a>` : ""}
          ${postHref ? `<a class="text-btn" href="${escapeHtml(postHref)}" target="_blank" rel="noopener noreferrer">${escapeHtml(t("openItem"))}</a>` : ""}
          <button type="button" class="text-btn inspect-btn">${escapeHtml(t("inspectJson"))}</button>
        </div>
      </div>
      <pre class="item-json" dir="ltr" hidden>${escapeHtml(jsonStr)}</pre>
    `;

    const inspectBtn = card.querySelector(".inspect-btn");
    const jsonPre = card.querySelector(".item-json");
    inspectBtn.addEventListener("click", () => {
      const nextHidden = !jsonPre.hidden;
      jsonPre.hidden = nextHidden;
      inspectBtn.textContent = nextHidden ? t("inspectJson") : t("hideJson");
    });

    return card;
  }

  function updateRawJsonView() {
    if (state.viewMode !== "json") return;
    rawJsonView.textContent = JSON.stringify(
      {
        job_id: state.activeJobId,
        status: state.runStatus,
        parsed: state.parsed,
        metadata: state.metadata,
        items_count: state.items.length,
        has_more: Boolean(state.nextCursorState),
        items: state.items,
      },
      null,
      2
    );
  }

  function closeStream() {
    if (state.eventSource) {
      state.eventSource.close();
      state.eventSource = null;
    }
  }

  async function launchScrape({ append = false, cursorState = null } = {}) {
    hideError();
    const rawInput = targetInput.value.trim();
    if (!rawInput) {
      targetInput.focus();
      return;
    }

    closeStream();

    if (!append) {
      state.metadata = null;
      state.items = [];
      state.parsed = null;
      state.nextCursorState = null;
      emptyState.hidden = true;
      resultsWorkspace.hidden = false;
      metadataCard.hidden = true;
      filterBar.hidden = true;
      cardsView.innerHTML = "";
      rawJsonView.textContent = "";
      itemCount.textContent = "0";
      logStream.innerHTML = "";
    }

    loadMoreWrap.hidden = true;
    downloadJsonBtn.hidden = true;
    downloadCsvBtn.hidden = true;
    discoveryBar.hidden = true;

    setRunBadge("running", append ? t("statusLoadingMore") : t("statusRunning"));
    setRunningUI(true);

    const payload = buildPayload(cursorState);
    state.lastPayload = payload;

    try {
      const res = await apiFetch("/api/v1/jobs", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: res.statusText }));
        throw new Error(err.detail || "Failed to start scrape job.");
      }

      const { job_id, parsed } = await res.json();
      state.activeJobId = job_id;
      state.parsed = parsed;

      downloadJsonBtn.href = withApiKeyQuery(`/api/v1/jobs/${job_id}/export?format=json`);
      downloadCsvBtn.href = withApiKeyQuery(`/api/v1/jobs/${job_id}/export?format=csv`);
      downloadJsonBtn.hidden = false;
      downloadCsvBtn.hidden = false;

      const es = new EventSource(withApiKeyQuery(`/api/v1/jobs/${job_id}/stream`));
      state.eventSource = es;

      es.addEventListener("log", (e) => {
        const ev = JSON.parse(e.data);
        appendLog(ev.message, ev.ts);
      });

      es.addEventListener("discovery", (e) => {
        const ev = JSON.parse(e.data);
        discoveryBar.hidden = false;
        const pct = ev.total ? Math.round((ev.scanned / ev.total) * 100) : 100;
        discoveryLabel.textContent = ev.message || `Discovering ${ev.operation}…`;
        discoveryPct.textContent = ev.stage === "evaluating" ? "V8…" : `${pct}%`;
        discoveryFill.style.width = `${ev.stage === "cached" ? 100 : pct}%`;
        if (ev.stage === "cached") {
          appendLog(ev.message, ev.ts, "ok");
          setTimeout(() => {
            discoveryBar.hidden = true;
          }, 1200);
          loadWorkspaceStatus();
        }
      });

      es.addEventListener("metadata", (e) => {
        const ev = JSON.parse(e.data);
        if (!append || !state.metadata) renderMetadata(ev.metadata);
        updateRawJsonView();
      });

      es.addEventListener("item", (e) => {
        const ev = JSON.parse(e.data);
        state.items.push(ev.item);
        const globalIdx = state.items.length;
        itemCount.textContent = String(globalIdx);
        cardsView.appendChild(createItemCard(ev.item, globalIdx));
        applyFilters();
        updateRawJsonView();
      });

      es.addEventListener("done", (e) => {
        const ev = JSON.parse(e.data);
        appendLog(ev.message, ev.ts, "ok");
        setRunBadge("done", t("statusDone"));
        liveTimer.textContent = t("doneTimer")(ev.elapsed_sec);
        toolbarElapsed.textContent = `${ev.elapsed_sec}s`;
        discoveryBar.hidden = true;
        state.nextCursorState = ev.next_cursor_state || null;
        loadMoreWrap.hidden = !state.nextCursorState;
        setRunningUI(false);
        closeStream();
        updateRawJsonView();
        loadWorkspaceStatus();
      });

      es.addEventListener("stopped", (e) => {
        const ev = JSON.parse(e.data);
        appendLog(ev.message, ev.ts, "warn");
        setRunBadge("stopped", t("statusStopped"));
        liveTimer.textContent = t("stoppedTimer")(ev.elapsed_sec);
        toolbarElapsed.textContent = `${ev.elapsed_sec}s`;
        discoveryBar.hidden = true;
        state.nextCursorState = ev.next_cursor_state || null;
        loadMoreWrap.hidden = !state.nextCursorState;
        setRunningUI(false);
        closeStream();
        updateRawJsonView();
      });

      es.addEventListener("error", (e) => {
        if (!e.data) {
          if (state.runStatus === "running") {
            appendLog("Stream connection closed.", null, "err");
            setRunBadge("error", t("statusDisconnected"));
            setRunningUI(false);
            closeStream();
          }
          return;
        }
        const ev = JSON.parse(e.data);
        appendLog(`${ev.code}: ${ev.message}`, ev.ts, "err");
        showError(ev.code, ev.message, ev.hint);
        setRunBadge("error", t("statusError"));
        liveTimer.textContent = t("failedTimer")(ev.elapsed_sec);
        toolbarElapsed.textContent = `${ev.elapsed_sec}s`;
        discoveryBar.hidden = true;
        setRunningUI(false);
        closeStream();
        updateRawJsonView();
      });
    } catch (err) {
      appendLog(err.message, 0, "err");
      showError("RequestError", err.message, null);
      setRunBadge("error", t("statusError"));
      setRunningUI(false);
    }
  }

  async function stopScrape() {
    if (!state.activeJobId) return;
    stopBtn.disabled = true;
    stopBtn.textContent = t("stopping");
    try {
      await apiFetch(`/api/v1/jobs/${state.activeJobId}/stop`, { method: "POST" });
    } catch {
      stopBtn.disabled = false;
      stopBtn.textContent = t("stopScrape");
    }
  }

  function renderCurlSnippet() {
    const payload = buildPayload();
    if (!payload.input) payload.input = "https://www.facebook.com/groups/2781022932139267";
    const clean = { input: payload.input, mode: payload.mode, limit: payload.limit, use_cookies: payload.use_cookies };
    if (payload.account_id) clean.account_id = payload.account_id;
    if (payload.comments_limit > 0) clean.comments_limit = payload.comments_limit;
    if (payload.include_replies) clean.include_replies = true;
    if (payload.members_limit > 0) clean.members_limit = payload.members_limit;
    if (payload.followers_limit > 0) clean.followers_limit = payload.followers_limit;
    if (payload.followees_limit > 0) clean.followees_limit = payload.followees_limit;
    if (payload.reactors_limit > 0) clean.reactors_limit = payload.reactors_limit;
    if (payload.feed_kind !== "posts") clean.feed_kind = payload.feed_kind;
    if (payload.full_metadata) clean.full_metadata = true;
    if (currentEffectiveMode() === "search") {
      clean.filter_type = payload.filter_type;
      if (payload.exact_match) clean.exact_match = true;
    }
    if (currentEffectiveMode() === "ads") {
      clean.country = payload.country;
      clean.status = payload.status;
      if (payload.page_id !== "0") clean.page_id = payload.page_id;
    }
    if (currentEffectiveMode() === "marketplace") {
      clean.marketplace_lat = payload.marketplace_lat;
      clean.marketplace_lng = payload.marketplace_lng;
      clean.marketplace_radius_km = payload.marketplace_radius_km;
      if (payload.marketplace_price_min > 0) clean.marketplace_price_min = payload.marketplace_price_min;
      if (payload.marketplace_price_max != null) clean.marketplace_price_max = payload.marketplace_price_max;
      if (payload.marketplace_condition) clean.marketplace_condition = payload.marketplace_condition;
      if (payload.marketplace_sort_by) clean.marketplace_sort_by = payload.marketplace_sort_by;
    }
    if (payload.delay_sec > 0) clean.delay_sec = payload.delay_sec;
    if (payload.proxy) clean.proxy = payload.proxy;

    const origin = window.location.origin;
    const keyHeader = state.apiKeyRequired ? ` \\\n  -H "X-API-Key: ${state.apiKey || "YOUR_API_KEY"}"` : "";
    curlSnippetPre.textContent = `curl -X POST "${origin}/api/v1/scrape" \\\n  -H "Content-Type: application/json"${keyHeader} \\\n  -d '${JSON.stringify(clean, null, 2)}'`;
  }

  function parseCookiesInputForApi(rawText) {
    const trimmed = rawText.trim();
    if (!trimmed) return null;
    if (trimmed.startsWith("[") || trimmed.startsWith("{")) {
      return JSON.parse(trimmed);
    }
    return trimmed;
  }

  // Bindings
  langToggleBtn.addEventListener("click", () => {
    state.lang = state.lang === "ar" ? "en" : "ar";
    localStorage.setItem(STORAGE_LANG, state.lang);
    applyLanguage();
  });

  targetInput.addEventListener("input", () => {
    clearTimeout(parseDebounce);
    parseDebounce = setTimeout(refreshParsePreview, 140);
  });

  clearInputBtn.addEventListener("click", () => {
    targetInput.value = "";
    targetInput.focus();
    refreshParsePreview();
  });

  modeTabs.addEventListener("click", (e) => {
    const btn = e.target.closest(".mode-tab");
    if (!btn) return;
    state.modeOverride = btn.dataset.mode;
    modeTabs.querySelectorAll(".mode-tab").forEach((tEl) => tEl.classList.toggle("active", tEl === btn));
    refreshParsePreview();
  });

  document.querySelectorAll(".preset-chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      targetInput.value = chip.dataset.presetInput;
      const presetMode = chip.dataset.presetMode || "auto";
      state.modeOverride = presetMode;
      modeTabs.querySelectorAll(".mode-tab").forEach((tEl) => {
        tEl.classList.toggle("active", tEl.dataset.mode === presetMode);
      });
      refreshParsePreview();
      targetInput.focus();
    });
  });

  $("marketCity").addEventListener("change", (e) => {
    const val = e.target.value;
    if (val === "custom") return;
    const [lat, lng] = val.split(",");
    $("marketLat").value = lat;
    $("marketLng").value = lng;
  });

  document.querySelectorAll(".seg-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.viewMode = btn.dataset.view;
      document.querySelectorAll(".seg-btn").forEach((b) => b.classList.toggle("active", b === btn));
      cardsView.hidden = state.viewMode !== "cards";
      rawJsonView.hidden = state.viewMode !== "json";
      updateRawJsonView();
    });
  });

  [filterQuery, filterMinReactions, filterLeadsOnly].forEach((el) => {
    el.addEventListener("input", applyFilters);
    el.addEventListener("change", applyFilters);
  });

  copyJsonBtn.addEventListener("click", async () => {
    const text = JSON.stringify(
      {
        job_id: state.activeJobId,
        status: state.runStatus,
        parsed: state.parsed,
        metadata: state.metadata,
        items_count: state.items.length,
        items: state.items,
      },
      null,
      2
    );
    try {
      await navigator.clipboard.writeText(text);
      const prev = copyJsonBtn.textContent;
      copyJsonBtn.textContent = t("copied");
      setTimeout(() => (copyJsonBtn.textContent = prev), 1200);
    } catch {
      copyJsonBtn.textContent = t("copyFailed");
    }
  });

  document.querySelectorAll("[data-close-modal]").forEach((btn) => {
    btn.addEventListener("click", () => closeModal(btn.dataset.closeModal));
  });
  [cookiesModal, apiKeyModal, curlModal].forEach((backdrop) => {
    backdrop.addEventListener("click", (e) => {
      if (e.target === backdrop) backdrop.hidden = true;
    });
  });

  function openAccountsModal() {
    cookiesFeedback.hidden = true;
    renderAccountsList();
    openModal("cookiesModal");
    cookiesTextarea.focus();
  }

  cookiePill.addEventListener("click", openAccountsModal);
  errorCookiesBtn.addEventListener("click", openAccountsModal);
  manageAccountsBtn.addEventListener("click", openAccountsModal);

  useCookies.addEventListener("change", () => {
    renderAccountPicker();
  });

  accountSelect.addEventListener("change", async () => {
    const nextId = accountSelect.value;
    if (!nextId) return;
    try {
      await apiFetch("/api/v1/accounts/active", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ account_id: nextId }),
      });
      await loadWorkspaceStatus();
    } catch {
      // ignore transient switch error
    }
  });

  enableAutoRotateBtn.addEventListener("click", async () => {
    try {
      const res = await apiFetch("/api/v1/accounts/active", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ account_id: "auto" }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "Failed to enable Auto-Rotate.");
      }
      cookiesFeedback.textContent =
        state.lang === "ar"
          ? "تم تفعيل التبديل التلقائي مع التحويل التلقائي للحساب البديل ✓"
          : "Auto-Rotate enabled with automatic failover ✓";
      cookiesFeedback.className = "modal-feedback ok";
      cookiesFeedback.hidden = false;
      await loadWorkspaceStatus();
    } catch (err) {
      cookiesFeedback.textContent = err.message;
      cookiesFeedback.className = "modal-feedback err";
      cookiesFeedback.hidden = false;
    }
  });

  verifyCookiesBtn.addEventListener("click", async () => {
    const raw = cookiesTextarea.value.trim();
    let cookiesValue = null;
    if (raw) {
      try {
        cookiesValue = parseCookiesInputForApi(raw);
      } catch (err) {
        cookiesFeedback.textContent = `Invalid JSON: ${err.message}`;
        cookiesFeedback.className = "modal-feedback err";
        cookiesFeedback.hidden = false;
        return;
      }
    }
    const prevLabel = verifyCookiesBtn.textContent;
    verifyCookiesBtn.disabled = true;
    verifyCookiesBtn.textContent = t("verifying");
    cookiesFeedback.hidden = true;
    try {
      const body = { user_agent: navigator.userAgent };
      if (cookiesValue !== null) body.cookies = cookiesValue;
      const proxyVal = accountProxyInput.value.trim() || $("proxyInput").value.trim();
      if (proxyVal) body.proxy = proxyVal;

      const res = await apiFetch("/api/v1/cookies/verify", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Verification failed.");

      const warnText = (data.warnings || []).length ? ` (${data.warnings.join(" ")})` : "";
      let msg = `[${String(data.status || "status").toUpperCase()}] ${data.message}${warnText}`;
      if (state.lang === "ar") {
        if (data.status === "valid") msg = `✓ الكوكيز شغالة ومفعّلة (حساب رقم ${data.user_id}).${warnText}`;
        else if (data.status === "expired") msg = `✗ الكوكيز منتهية الصلاحية — صدّر كوكيز جديدة من فيسبوك.`;
        else if (data.status === "checkpoint") msg = `⚠ فيسبوك عامل Checkpoint (تأكيد أمان) على الحساب — افتح فيسبوك وأكّد الحساب الأول.`;
        else if (data.status === "missing") msg = `مفيش كوكيز محفوظة حالياً — الصق الكوكيز في المربع فوق.`;
      }
      cookiesFeedback.textContent = msg;
      cookiesFeedback.className = `modal-feedback ${data.valid ? "ok" : "err"}`;
      cookiesFeedback.hidden = false;
      if (cookiesValue === null) {
        await loadWorkspaceStatus();
      }
    } catch (err) {
      cookiesFeedback.textContent = err.message;
      cookiesFeedback.className = "modal-feedback err";
      cookiesFeedback.hidden = false;
    } finally {
      verifyCookiesBtn.disabled = false;
      verifyCookiesBtn.textContent = prevLabel;
    }
  });

  saveCookiesBtn.addEventListener("click", async () => {
    const raw = cookiesTextarea.value.trim();
    if (!raw) {
      cookiesFeedback.textContent =
        state.lang === "ar"
          ? "الصق الكوكيز في المربع الأول."
          : "Paste cookies (JSON array, JSON object, or raw Cookie header) first.";
      cookiesFeedback.className = "modal-feedback err";
      cookiesFeedback.hidden = false;
      return;
    }
    let parsed;
    try {
      parsed = parseCookiesInputForApi(raw);
    } catch (err) {
      cookiesFeedback.textContent = `Invalid JSON: ${err.message}`;
      cookiesFeedback.className = "modal-feedback err";
      cookiesFeedback.hidden = false;
      return;
    }
    try {
      const payload = {
        cookies: parsed,
        user_agent: navigator.userAgent,
        set_active: true,
      };
      const labelVal = accountLabelInput.value.trim();
      if (labelVal) payload.label = labelVal;
      const proxyVal = accountProxyInput.value.trim();
      if (proxyVal) payload.proxy = proxyVal;

      const res = await apiFetch("/api/v1/accounts", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Failed to save account.");

      const acc = data.account || {};
      const warnText = (data.warnings || []).length ? ` (${data.warnings.join(" ")})` : "";
      const uaTag = acc.user_agent_matched
        ? (state.lang === "ar" ? " · تم مطابقة بصمة المتصفح ✓" : " · Browser User-Agent matched ✓")
        : "";
      const actionWord = data.created
        ? (state.lang === "ar" ? "تمت إضافة الحساب" : "Added account")
        : (state.lang === "ar" ? "تم تحديث الحساب" : "Updated account");
      cookiesFeedback.textContent =
        state.lang === "ar"
          ? `${actionWord} «${acc.label}» (${acc.cookie_count} كوكيز · UID ${acc.user_id})${uaTag}.${warnText}`
          : `${actionWord} "${acc.label}" (${acc.cookie_count} cookies [${data.format_detected}] · UID ${acc.user_id})${uaTag}.${warnText}`;
      cookiesFeedback.className = "modal-feedback ok";
      cookiesFeedback.hidden = false;
      cookiesTextarea.value = "";
      accountLabelInput.value = "";
      accountProxyInput.value = "";
      useCookies.checked = true;
      await loadWorkspaceStatus();
    } catch (err) {
      cookiesFeedback.textContent = err.message;
      cookiesFeedback.className = "modal-feedback err";
      cookiesFeedback.hidden = false;
    }
  });

  apiKeyPill.addEventListener("click", () => {
    apiKeyInput.value = state.apiKey;
    openModal("apiKeyModal");
    apiKeyInput.focus();
  });

  saveApiKeyBtn.addEventListener("click", () => {
    state.apiKey = apiKeyInput.value.trim();
    if (state.apiKey) localStorage.setItem(STORAGE_API_KEY, state.apiKey);
    else localStorage.removeItem(STORAGE_API_KEY);
    closeModal("apiKeyModal");
    loadWorkspaceStatus();
  });

  curlModalBtn.addEventListener("click", () => {
    renderCurlSnippet();
    openModal("curlModal");
  });

  copyCurlBtn.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(curlSnippetPre.textContent);
      const prev = copyCurlBtn.textContent;
      copyCurlBtn.textContent = t("copied");
      setTimeout(() => (copyCurlBtn.textContent = prev), 1200);
    } catch {
      copyCurlBtn.textContent = t("copyFailed");
    }
  });

  loadMoreBtn.addEventListener("click", () => {
    if (!state.nextCursorState) return;
    launchScrape({ append: true, cursorState: state.nextCursorState });
  });

  errorClose.addEventListener("click", hideError);
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    launchScrape({ append: false, cursorState: null });
  });
  stopBtn.addEventListener("click", stopScrape);

  // Init
  applyLanguage();
})();
