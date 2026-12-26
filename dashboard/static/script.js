/* RL-K6 — وظائف القائمة والتنقل واستقبال البيانات + أدوات الشموع والعدادات */
(() => { // تنفيذ خطوة ضمن الوظيفة
  "use strict"; // الوضع الصارم

  /* ═══════════════════════════════════════
     1) القائمة الجانبية والتنقل الأصلي
     ═══════════════════════════════════════ */
  const menuToggle = document.getElementById("menuToggle"); // جلب عنصر من الصفحة
  const drawer = document.getElementById("sideDrawer"); // جلب عنصر من الصفحة
  const backdrop = document.getElementById("drawerBackdrop"); // جلب عنصر من الصفحة
  const closeButton = document.getElementById("drawerClose"); // جلب عنصر من الصفحة
  const newsTrack = document.getElementById("newsTrack"); // جلب عنصر من الصفحة
  const fearValue = document.getElementById("gFearValue"); // جلب عنصر من الصفحة
  const fearStatus = document.getElementById("fearStatus"); // جلب عنصر من الصفحة
  const fearMeterFill = document.getElementById("fearMeterFill"); // جلب عنصر من الصفحة

  function openDrawer() { // فتح القائمة الجانبية
    if (!drawer || !backdrop || !menuToggle) return; // شرط التنفيذ
    backdrop.hidden = false; // إظهار أو إخفاء
    drawer.inert = false; // تنفيذ خطوة ضمن الوظيفة
    drawer.setAttribute("aria-hidden", "false"); // تغيير خاصية العنصر
    drawer.classList.add("is-open"); // تغيير شكل العنصر
    menuToggle.setAttribute("aria-expanded", "true"); // تغيير خاصية العنصر
    menuToggle.setAttribute("aria-label", "إغلاق القائمة الجانبية"); // تغيير خاصية العنصر
  } // نهاية الكتلة

  function closeDrawer() { // إغلاق القائمة الجانبية
    if (!drawer || !backdrop || !menuToggle) return; // شرط التنفيذ
    drawer.classList.remove("is-open"); // تغيير شكل العنصر
    drawer.inert = true; // تنفيذ خطوة ضمن الوظيفة
    drawer.setAttribute("aria-hidden", "true"); // تغيير خاصية العنصر
    menuToggle.setAttribute("aria-expanded", "false"); // تغيير خاصية العنصر
    menuToggle.setAttribute("aria-label", "فتح القائمة الجانبية"); // تغيير خاصية العنصر
    backdrop.hidden = true; // إظهار أو إخفاء
  } // نهاية الكتلة

  menuToggle?.addEventListener("click", () => { // عند وقوع الحدث نفّذ
    if (drawer?.classList.contains("is-open")) closeDrawer(); // شرط التنفيذ
    else openDrawer(); // الحالة الأخرى
  }); // نهاية الكتلة
  closeButton?.addEventListener("click", closeDrawer); // عند وقوع الحدث نفّذ
  backdrop?.addEventListener("click", closeDrawer); // عند وقوع الحدث نفّذ
  document.addEventListener("keydown", (event) => { // عند وقوع الحدث نفّذ
    if (event.key === "Escape") { // شرط التنفيذ
      closeDrawer(); // إغلاق القائمة
      closePairMenu(); // إغلاق القائمة
      closeIndicatorsPanel(); // إغلاق القائمة
      closeToolsMenu(); // إغلاق القائمة
    } // نهاية الكتلة
  }); // نهاية الكتلة

  function selectTab(tab) { // تفعيل القسم المختار
    document.querySelectorAll(".tab-btn[data-tab]").forEach((button) => { // اختيار عناصر من الصفحة
      const active = button.dataset.tab === tab; // تعريف متغير
      button.classList.toggle("is-active", active); // تغيير شكل العنصر
      button.setAttribute("aria-selected", String(active)); // تغيير خاصية العنصر
    }); // نهاية الكتلة
    document.dispatchEvent(new CustomEvent("rlk6:tab-change", { // إرسال حدث للمحرك
      detail: { tab } // قيمة ضمن البيانات
    })); // نهاية الكتلة
    closeDrawer(); // إغلاق القائمة
  } // نهاية الكتلة

  document.querySelectorAll("[data-tab]").forEach((button) => { // اختيار عناصر من الصفحة
    button.addEventListener("click", () => selectTab(button.dataset.tab)); // عند وقوع الحدث نفّذ
  }); // نهاية الكتلة

  /* شريط الأخبار: اتجاه حركة LTR مع إبقاء اتجاه قراءة كل عنوان RTL */
  const newsTicker = document.querySelector(".news-ticker");
  function updateNewsTickerMotion() {
    if (!newsTrack || !newsTicker || !newsTrack.childElementCount) return;
    const tickerWidth = newsTicker.clientWidth;
    const textWidth = newsTrack.scrollWidth;
    if (tickerWidth <= 0 || textWidth <= 0) return;
    newsTrack.style.setProperty("--news-ticker-width", tickerWidth + "px");
    /* سرعة ثابتة محسوبة من طول الأخبار والمسافة الكاملة */
    const duration = Math.max(45, (textWidth + tickerWidth) / 32);
    newsTrack.style.setProperty("--news-duration", duration.toFixed(1) + "s");
    /* إعادة بدء الحركة بعد إعادة القياس أو وصول عناوين جديدة */
    newsTrack.style.animation = "none";
    void newsTrack.offsetWidth;
    newsTrack.style.animation = "";
  }

  function renderNewsTicker(text) {
    if (!newsTrack || typeof text !== "string") return;
    const headlines = text.split(/\\s*(?:◈|•)\\s*/).map((item) => item.trim()).filter(Boolean);
    newsTrack.replaceChildren();
    let numberIndex = 0;
    const numberPattern = /[+\\-−]?\\s?(?:[$€£])?(?:\\d{1,3}(?:,\\d{3})+|\\d+)(?:\\.\\d+)?\\s?%?/gu;
    headlines.forEach((headline, index) => {
      const item = document.createElement("span");
      item.className = "news-item";
      item.dir = "auto";
      let cursor = 0;
      for (const match of headline.matchAll(numberPattern)) {
        const value = match[0];
        const start = match.index;
        if (start > cursor) item.appendChild(document.createTextNode(headline.slice(cursor, start)));
        const number = document.createElement("span");
        number.className = numberIndex % 4 === 3 ? "news-number-yellow" : "news-number-green";
        number.textContent = value;
        item.appendChild(number);
        numberIndex += 1;
        cursor = start + value.length;
      }
      if (cursor < headline.length) item.appendChild(document.createTextNode(headline.slice(cursor)));
      newsTrack.appendChild(item);
      if (index < headlines.length - 1) {
        const separator = document.createElement("span");
        separator.className = "news-separator";
        separator.textContent = "   ◈   ";
        newsTrack.appendChild(separator);
      }
    });
    if (!headlines.length) {
      const empty = document.createElement("span");
      empty.className = "news-item news-status";
      empty.dir = "rtl";
      empty.textContent = "لا توجد أخبار منشورة حالياً";
      newsTrack.appendChild(empty);
    }
    requestAnimationFrame(updateNewsTickerMotion); // قياس المسار وإعادة تشغيله بعد الرسم
  }

  if (newsTicker && typeof ResizeObserver !== "undefined") {
    new ResizeObserver(updateNewsTickerMotion).observe(newsTicker);
  }
  window.addEventListener("resize", updateNewsTickerMotion);

  /* استقبال نص الأخبار من محرك الأخبار الحقيقي */
  document.addEventListener("rlk6:news-update", (event) => {
    const text = event.detail?.text;
    if (typeof text === "string") renderNewsTicker(text);
  });

  /* جلب الأخبار المنشورة في لقطة السوق الدورية وعرضها في الشريط الرئيسي */
  const MARKET_SNAPSHOT_URLS = [
    "https://raw.githubusercontent.com/raefa43-dot/RL-k6/market-data/public/market_snapshot.json",
    "https://cdn.jsdelivr.net/gh/raefa43-dot/RL-k6@market-data/public/market_snapshot.json"
  ];
  let lastNewsSnapshot = "";

  function renderNewsStatus(message) {
    if (!newsTrack || newsTrack.childElementCount > 0) return;
    const status = document.createElement("span");
    status.className = "news-item news-status";
    status.dir = "rtl";
    status.textContent = message;
    newsTrack.replaceChildren(status);
    requestAnimationFrame(updateNewsTickerMotion);
  }

  async function fetchMarketSnapshot() {
    let lastError = null;
    for (const url of MARKET_SNAPSHOT_URLS) {
      try {
        const response = await fetch(url + "?v=" + Date.now(), {
          cache: "no-store",
          mode: "cors"
        });
        if (!response.ok) throw new Error("HTTP " + response.status);
        const snapshot = await response.json();
        if (
          String(snapshot.project || "").trim().toUpperCase() !== "RL-K6" ||
          snapshot.live_orders !== false ||
          !snapshot.news ||
          !Array.isArray(snapshot.news.items)
        ) {
          throw new Error("بيانات الأخبار غير صالحة");
        }
        return snapshot;
      } catch (error) {
        lastError = error;
      }
    }
    throw lastError || new Error("تعذر الوصول إلى مصادر الأخبار");
  }

  async function refreshNewsTicker() {
    if (!newsTrack) return;
    try {
      const snapshot = await fetchMarketSnapshot();
      if (snapshot.generated_at === lastNewsSnapshot && newsTrack.childElementCount > 0) return;
      const headlines = snapshot.news.items
        .filter(item => typeof item?.title === "string" && item.title.trim())
        .slice(0, 12)
        .map(item => item.title.trim());
      lastNewsSnapshot = snapshot.generated_at || "";
      if (headlines.length) {
        document.dispatchEvent(new CustomEvent("rlk6:news-update", {
          detail: { text: headlines.join("   •   ") }
        }));
      } else {
        newsTrack.replaceChildren();
        renderNewsStatus("لا توجد أخبار منشورة حالياً");
      }
    } catch (error) {
      console.warn("RL-K6 news update unavailable:", error);
      renderNewsStatus("تعذر جلب الأخبار حالياً — جارٍ إعادة المحاولة");
    }
  }

  refreshNewsTicker();
  window.setInterval(refreshNewsTicker, 60000);

  /* جلب مؤشر الخوف والطمع اليومي من Alternative.me مع إظهار مصدر البيانات */
  const FEAR_GREED_URL = "https://api.alternative.me/fng/?limit=1";
  const fearGreedLabels = {
    "Extreme Fear": "خوف شديد",
    "Fear": "خوف",
    "Neutral": "محايد",
    "Greed": "طمع",
    "Extreme Greed": "طمع شديد"
  };

  function publishFearGreed(item, sourceName) {
    const value = Number(item?.value);
    if (!Number.isFinite(value) || value < 0 || value > 100) {
      throw new Error("قراءة مؤشر الخوف والطمع غير صالحة");
    }
    const classification = item.value_classification || item.classification || "";
    const sourceLabel = fearGreedLabels[classification] || classification || "غير محدد";
    document.dispatchEvent(new CustomEvent("rlk6:fear-greed-update", {
      detail: {
        value,
        label: sourceLabel + " · " + sourceName,
        timestamp: item.timestamp
      }
    }));
  }

  async function refreshFearGreed() {
    try {
      const response = await fetch(FEAR_GREED_URL, { cache: "no-store" });
      if (!response.ok) throw new Error("HTTP " + response.status);
      const payload = await response.json();
      if (payload.metadata?.error || !payload.data?.[0]) {
        throw new Error("مصدر Alternative.me لم يرجع قراءة صالحة");
      }
      publishFearGreed(payload.data[0], "Alternative.me");
    } catch (directError) {
      console.warn("RL-K6 direct Fear & Greed update unavailable:", directError);
      try {
        const snapshot = await fetchMarketSnapshot();
        const item = snapshot.news?.fear_greed;
        if (item?.status && item.status !== "ok") {
          throw new Error("مؤشر الخوف والطمع غير متاح في لقطة السوق");
        }
        publishFearGreed(item, item?.source || "لقطة السوق");
      } catch (fallbackError) {
        console.warn("RL-K6 Fear & Greed fallback unavailable:", fallbackError);
      }
    }
  }

  refreshFearGreed();
  window.setInterval(refreshFearGreed, 1800000);

 // نهاية الكتلة

  /* استقبال قراءة الخوف والطمع من المحرك الحقيقي فقط */
  document.addEventListener("rlk6:fear-greed-update", (event) => { // عند وقوع الحدث نفّذ
    const detail = event.detail || {}; // تعريف متغير
    const value = Number(detail.value); // تعريف متغير
    if (!Number.isFinite(value) || value < 0 || value > 100) return; // شرط التنفيذ

    if (fearValue) fearValue.textContent = String(Math.round(value)); // شرط التنفيذ
    if (fearStatus) fearStatus.textContent = // شرط التنفيذ
      typeof detail.label === "string" ? detail.label : ""; // تنفيذ خطوة ضمن الوظيفة
    if (fearMeterFill) fearMeterFill.style.width = `${value}%`; // شرط التنفيذ
  }); // نهاية الكتلة

  /* ═══════════════════════════════════════
     2) شريط العدادات الكمية — استقبال البيانات
     ═══════════════════════════════════════ */

  /**
   * حدث: rlk6:gauges-update
   * detail = {
   *   selected?: { price, change, trend, strength },
   *   compare?:  { value, change, trend, strength },
   *   trend?:    { value, change, dir, power },
   *   rs?:       { value, change, trend, level }
   * }
   */
  document.addEventListener("rlk6:gauges-update", (event) => { // عند وقوع الحدث نفّذ
    const d = event.detail || {}; // تعريف متغير
    applyGauge(d.selected, { // تعبئة العداد
      price: "gaugeBtcPrice", // قيمة ضمن البيانات
      change: "gaugeBtcChange", // قيمة ضمن البيانات
      trend: "gaugeBtcTrend", // قيمة ضمن البيانات
      strength: "gaugeBtcStrength" // قيمة ضمن البيانات
    }); // نهاية الكتلة
    applyGauge(d.compare, { // تعبئة العداد
      price: "gaugeCompareValue", // قيمة ضمن البيانات
      change: "gaugeCompareChange", // قيمة ضمن البيانات
      trend: "gaugeCompareTrend", // قيمة ضمن البيانات
      strength: "gaugeCompareStrength" // قيمة ضمن البيانات
    }); // نهاية الكتلة
    applyGauge(d.trend, { // تعبئة العداد
      price: "gaugeTrendValue", // قيمة ضمن البيانات
      change: "gaugeTrendChange", // قيمة ضمن البيانات
      trend: "gaugeTrendDir", // قيمة ضمن البيانات
      strength: "gaugeTrendPower" // قيمة ضمن البيانات
    }); // نهاية الكتلة
    applyGauge(d.rs, { // تعبئة العداد
      price: "gaugeRsValue", // قيمة ضمن البيانات
      change: "gaugeRsChange", // قيمة ضمن البيانات
      trend: "gaugeRsTrend", // قيمة ضمن البيانات
      strength: "gaugeRsLevel" // قيمة ضمن البيانات
    }); // نهاية الكتلة
  }); // نهاية الكتلة

  function applyGauge(data, ids) { // تعبئة أرقام العداد
    if (!data || typeof data !== "object") return; // شرط التنفيذ
    const priceEl = document.getElementById(ids.price); // جلب عنصر من الصفحة
    const changeEl = document.getElementById(ids.change); // جلب عنصر من الصفحة
    const trendEl = document.getElementById(ids.trend); // جلب عنصر من الصفحة
    const strengthEl = document.getElementById(ids.strength); // جلب عنصر من الصفحة

    if (priceEl && data.price != null) priceEl.textContent = String(data.price); // شرط التنفيذ
    if (data.value != null && priceEl) priceEl.textContent = String(data.value); // شرط التنفيذ

    if (changeEl && data.change != null) { // شرط التنفيذ
      changeEl.textContent = String(data.change); // كتابة النص
      changeEl.classList.remove("is-up", "is-down"); // تغيير شكل العنصر
      const num = parseFloat(String(data.change).replace(/[^\d.-]/g, "")); // تعريف متغير
      if (Number.isFinite(num)) { // شرط التنفيذ
        changeEl.classList.add(num >= 0 ? "is-up" : "is-down"); // تغيير شكل العنصر
      } // نهاية الكتلة
    } // نهاية الكتلة

    if (trendEl) { // شرط التنفيذ
      const t = data.trend ?? data.dir; // تعريف متغير
      if (t != null) trendEl.textContent = String(t); // شرط التنفيذ
    } // نهاية الكتلة
    if (strengthEl) { // شرط التنفيذ
      const s = data.strength ?? data.power ?? data.level; // تعريف متغير
      if (s != null) strengthEl.textContent = String(s); // شرط التنفيذ
    } // نهاية الكتلة
  } // نهاية الكتلة

  /**
   * إضافة عداد جديد ديناميكياً
   * document.dispatchEvent(new CustomEvent("rlk6:gauge-add", {
   *   detail: { id, symbol, pair, price, change, trend, strength }
   * }));
   */
  document.addEventListener("rlk6:gauge-add", (event) => { // عند وقوع الحدث نفّذ
    const d = event.detail || {}; // تعريف متغير
    const extra = document.getElementById("gaugesExtra"); // جلب عنصر من الصفحة
    if (!extra || !d.id) return; // شرط التنفيذ
    if (document.getElementById("gauge-" + d.id)) return; // جلب عنصر من الصفحة

    const divider = document.createElement("div"); // إنشاء عنصر جديد
    divider.className = "gauge-divider"; // تنفيذ خطوة ضمن الوظيفة
    divider.setAttribute("aria-hidden", "true"); // تغيير خاصية العنصر

    const item = document.createElement("div"); // إنشاء عنصر جديد
    item.className = "gauge-item"; // تنفيذ خطوة ضمن الوظيفة
    item.dataset.gauge = d.id; // تنفيذ خطوة ضمن الوظيفة
    item.id = "gauge-" + d.id; // تنفيذ خطوة ضمن الوظيفة
    item.innerHTML = // بناء محتوى العنصر
      '<div class="gauge-head">' + // جزء من تصميم العداد
        '<span class="gauge-symbol">' + esc(d.symbol || d.id) + '</span>' + // جزء من تصميم العداد
        '<span class="gauge-pair">' + esc(d.pair || "") + '</span>' + // جزء من تصميم العداد
      '</div>' + // جزء من تصميم العداد
      '<div class="gauge-body">' + // جزء من تصميم العداد
        '<span class="gauge-price" id="gauge-' + d.id + '-price">' + esc(d.price ?? "--") + '</span>' + // جزء من تصميم العداد
        '<span class="gauge-change" id="gauge-' + d.id + '-change">' + esc(d.change ?? "--") + '</span>' + // جزء من تصميم العداد
      '</div>' + // جزء من تصميم العداد
      '<div class="gauge-meta">' + // جزء من تصميم العداد
        '<span class="gauge-trend" id="gauge-' + d.id + '-trend">' + esc(d.trend ?? "—") + '</span>' + // جزء من تصميم العداد
        '<span class="gauge-strength" id="gauge-' + d.id + '-strength">' + esc(d.strength ?? "—") + '</span>' + // جزء من تصميم العداد
      '</div>'; // جزء من تصميم العداد
    extra.appendChild(divider); // إضافة العنصر للصفحة
    extra.appendChild(item); // إضافة العنصر للصفحة
  }); // نهاية الكتلة

  function esc(str) { // تنظيف النص قبل عرضه
    const el = document.createElement("span"); // إنشاء عنصر جديد
    el.textContent = String(str); // كتابة النص
    return el.innerHTML; // إرجاع النتيجة
  } // نهاية الكتلة


  /* ربط العدادات بمحرك القياس، مع لقطة السوق كبديل عند تشغيل GitHub Pages */
  let gaugePair = "BTC/USDT";
  let gaugeTimeframe = "15m";
  let gaugeRequestId = 0;

  /* قراءة لقطة حديثة في كل تحديث حتى لا تبقى العدادات على بيانات قديمة */
  async function loadGaugeSnapshot() {
    let lastError = null;
    for (const url of MARKET_SNAPSHOT_URLS) {
      try {
        const response = await fetch(url + "?v=" + Date.now(), {
          cache: "no-store",
          mode: "cors"
        });
        if (!response.ok) throw new Error("HTTP " + response.status);
        const snapshot = await response.json();
        if (
          String(snapshot.project || "").trim().toUpperCase() !== "RL-K6" ||
          snapshot.live_orders !== false ||
          !Array.isArray(snapshot.results)
        ) {
          throw new Error("لقطة بيانات السوق غير صالحة");
        }
        return snapshot;
      } catch (error) {
        lastError = error;
      }
    }
    throw lastError || new Error("تعذر الوصول إلى لقطة بيانات السوق");
  }

  function gaugeFromSnapshot(record) {
    const candles = Array.isArray(record.candles) ? record.candles : [];
    const last = candles[candles.length - 1];
    const prior = candles.length >= 21 ? candles[candles.length - 21] : null;
    const change = last && prior && Number(prior.close) > 0
      ? (Number(last.close) / Number(prior.close) - 1) * 100 : null;
    return {
      price: last && Number.isFinite(Number(last.close))
        ? Number(last.close).toLocaleString("en-US", { maximumFractionDigits: 4 })
        : "غير متاح",
      change: change == null ? "غير متاح" : (change >= 0 ? "+" : "") + change.toFixed(2) + "%",
      trend: ({ UPTREND: "صاعد", DOWNTREND: "هابط", RANGE: "عرضي" })[record.trend_regime] || "غير متاح",
      strength: record.trend_strength != null && Number.isFinite(Number(record.trend_strength))
        ? (Number(record.trend_strength) >= 1.5 ? "قوي" : Number(record.trend_strength) >= 1 ? "متوسط" : "ضعيف")
        : "غير متاح",
      rawChange: change
    };
  }

  async function refreshMarketGauges() {
    const requestId = ++gaugeRequestId;
    const query = new URLSearchParams({
      symbol: gaugePair,
      timeframe: gaugeTimeframe
    });
    try {
      let payload;
      try {
        const response = await fetch("/api/gauges?" + query.toString(), {
          cache: "no-store"
        });
        if (!response.ok) throw new Error("HTTP " + response.status);
        payload = await response.json();
        if (payload.project !== "RL-k6" || payload.live_orders !== false ||
            payload.status !== "ok") {
          throw new Error(payload.message || "استجابة واجهة العدادات غير صالحة");
        }
      } catch (apiError) {
        console.warn("RL-K6 /api/gauges unavailable; using market snapshot:", apiError);
        const snapshot = await loadGaugeSnapshot();
        const selectedRecord = snapshot.results.find(x =>
          x.symbol === gaugePair && x.timeframe === gaugeTimeframe && x.status === "ok"
        );
        const btcRecord = snapshot.results.find(x =>
          x.symbol === "BTC/USDT" && x.timeframe === gaugeTimeframe && x.status === "ok"
        );
        if (!selectedRecord || !btcRecord) throw new Error("بيانات العدادات غير متاحة في اللقطة");
        const selected = gaugeFromSnapshot(selectedRecord);
        const btc = gaugeFromSnapshot(btcRecord);
        const relative = selected.rawChange == null || btc.rawChange == null
          ? null : selected.rawChange - btc.rawChange;
        const pct = value => value == null ? "غير متاح" : (value >= 0 ? "+" : "") + value.toFixed(2) + "%";
        const relativeLabel = relative == null ? "غير متاح" :
          relative > 0.05 ? "يتفوق على BTC" : relative < -0.05 ? "أضعف من BTC" : "قريب من BTC";
        payload = {
          project: "RL-k6", status: "ok", live_orders: false,
          selected,
          compare: { value: pct(relative), change: pct(selected.rawChange), trend: relativeLabel, strength: "مقارنة 20 شمعة" },
          trend: { value: selected.trend, change: pct(selected.rawChange), dir: selected.trend, power: selected.strength },
          rs: { value: pct(relative), change: pct(selected.rawChange), trend: relativeLabel,
            level: relative == null ? "غير متاح" : relative > 0.05 ? "تفوق" : relative < -0.05 ? "تراجع" : "متوازن" }
        };
      }
      if (requestId !== gaugeRequestId) return;
      if (payload.project !== "RL-k6" || payload.live_orders !== false ||
          payload.status !== "ok") {
        throw new Error(payload.message || "تعذر تحديث العدادات");
      }
      document.dispatchEvent(new CustomEvent("rlk6:gauges-update", {
        detail: {
          selected: payload.selected,
          compare: payload.compare,
          trend: payload.trend,
          rs: payload.rs
        }
      }));
    } catch (error) {
      if (requestId !== gaugeRequestId) return;
      console.warn("RL-K6 market gauges unavailable:", error);
      ["gaugeBtcPrice", "gaugeBtcChange", "gaugeBtcTrend", "gaugeBtcStrength",
       "gaugeCompareValue", "gaugeCompareChange", "gaugeCompareTrend", "gaugeCompareStrength",
       "gaugeTrendValue", "gaugeTrendChange", "gaugeTrendDir", "gaugeTrendPower",
       "gaugeRsValue", "gaugeRsChange", "gaugeRsTrend", "gaugeRsLevel"]
        .forEach(id => setText(id, "غير متاح"));
    }
  }

  document.addEventListener("rlk6:pair-change", (event) => {
    const raw = String(event.detail?.pair || "");
    const normalized = raw.includes("/") ? raw : raw.replace(/(USDT)$/, "/$1");
    if (!normalized) return;
    gaugePair = normalized;
    refreshMarketGauges();
  });

  document.addEventListener("rlk6:timeframe-change", (event) => {
    const timeframe = String(event.detail?.timeframe || "");
    if (!["15m", "30m", "1h", "4h"].includes(timeframe)) return;
    gaugeTimeframe = timeframe;
    refreshMarketGauges();
  });

  refreshMarketGauges();
  window.setInterval(refreshMarketGauges, 60000);

  /* ═══════════════════════════════════════
     3) شاشة الشموع — الأدوات والجدول
     ═══════════════════════════════════════ */

  /* اختيار الزوج */
  const pairSelect = document.getElementById("pairSelect"); // جلب عنصر من الصفحة
  const pairMenu = document.getElementById("pairMenu"); // جلب عنصر من الصفحة
  const pairText = document.getElementById("pairText"); // جلب عنصر من الصفحة

  function positionMenu(menu, anchor) { // تحديد مكان القائمة المنسدلة
    if (!menu || !anchor) return; // شرط التنفيذ
    const r = anchor.getBoundingClientRect(); // تعريف متغير
    menu.style.position = "fixed"; // تعديل التنسيق
    menu.style.top = Math.round(r.bottom + 4) + "px"; // تعديل التنسيق
    menu.style.zIndex = "9999"; // تعديل التنسيق
    /* افتح القائمة باتجاه المساحة المتاحة */
    const spaceRight = window.innerWidth - r.left; // تعريف متغير
    if (spaceRight < 160) { // شرط التنفيذ
      menu.style.right = Math.round(window.innerWidth - r.right) + "px"; // تعديل التنسيق
      menu.style.left = "auto"; // تعديل التنسيق
    } else { // تنفيذ خطوة ضمن الوظيفة
      menu.style.left = Math.round(r.left) + "px"; // تعديل التنسيق
      menu.style.right = "auto"; // تعديل التنسيق
    } // نهاية الكتلة
  } // نهاية الكتلة

  function closePairMenu() { // إغلاق قائمة العملات
    if (!pairMenu || !pairSelect) return; // شرط التنفيذ
    pairMenu.hidden = true; // إظهار أو إخفاء
    pairSelect.setAttribute("aria-expanded", "false"); // تغيير خاصية العنصر
  } // نهاية الكتلة

  function openPairMenu() { // فتح قائمة العملات
    if (!pairMenu || !pairSelect) return; // شرط التنفيذ
    pairMenu.hidden = false; // إظهار أو إخفاء
    pairSelect.setAttribute("aria-expanded", "true"); // تغيير خاصية العنصر
    positionMenu(pairMenu, pairSelect); // تنفيذ خطوة ضمن الوظيفة
  } // نهاية الكتلة

  /* فتح/إغلاق قائمة العملات */
  pairSelect?.addEventListener("click", (e) => { // عند وقوع الحدث نفّذ
    e.preventDefault(); // منع السلوك الافتراضي
    e.stopPropagation(); // منع انتقال الضغطة
    if (!pairMenu) return; // شرط التنفيذ
    if (pairMenu.hidden) openPairMenu(); // شرط التنفيذ
    else closePairMenu(); // الحالة الأخرى
  }); // نهاية الكتلة

  /* اختيار عملة → تحديث النص وإغلاق القائمة فوراً */
  pairMenu?.querySelectorAll("[data-pair]").forEach((btn) => { // اختيار عناصر من الصفحة
    btn.addEventListener("click", (e) => { // عند وقوع الحدث نفّذ
      e.stopPropagation(); // منع انتقال الضغطة
      const pair = btn.dataset.pair; // تعريف متغير
      const label = btn.dataset.label || pair; // تعريف متغير
      if (!pair) return; // شرط التنفيذ
      if (pairText) pairText.textContent = label; // شرط التنفيذ
      closePairMenu(); // إغلاق القائمة
      document.dispatchEvent(new CustomEvent("rlk6:pair-change", { // إرسال حدث للمحرك
        detail: { pair } // قيمة ضمن البيانات
      })); // نهاية الكتلة
    }); // نهاية الكتلة
  }); // نهاية الكتلة

  /* قائمة الأدوات داخل صف الفريمات */
  const toolsMenuBtn = document.getElementById("toolsMenuBtn"); // جلب عنصر من الصفحة
  const toolsMenu = document.getElementById("toolsMenu"); // جلب عنصر من الصفحة

  function closeToolsMenu() { // إغلاق قائمة الأدوات
    if (!toolsMenu || !toolsMenuBtn) return; // شرط التنفيذ
    toolsMenu.hidden = true; // إظهار أو إخفاء
    toolsMenuBtn.setAttribute("aria-expanded", "false"); // تغيير خاصية العنصر
    toolsMenuBtn.classList.remove("is-active"); // تغيير شكل العنصر
  } // نهاية الكتلة

  function openToolsMenu() { // فتح قائمة الأدوات
    if (!toolsMenu || !toolsMenuBtn) return; // شرط التنفيذ
    toolsMenu.hidden = false; // إظهار أو إخفاء
    toolsMenuBtn.setAttribute("aria-expanded", "true"); // تغيير خاصية العنصر
    toolsMenuBtn.classList.add("is-active"); // تغيير شكل العنصر
    positionMenu(toolsMenu, toolsMenuBtn); // تنفيذ خطوة ضمن الوظيفة
  } // نهاية الكتلة

  toolsMenuBtn?.addEventListener("click", (e) => { // عند وقوع الحدث نفّذ
    e.preventDefault(); // منع السلوك الافتراضي
    e.stopPropagation(); // منع انتقال الضغطة
    if (!toolsMenu) return; // شرط التنفيذ
    if (toolsMenu.hidden) openToolsMenu(); // شرط التنفيذ
    else closeToolsMenu(); // الحالة الأخرى
  }); // نهاية الكتلة

  toolsMenu?.addEventListener("click", (e) => { // عند وقوع الحدث نفّذ
    e.stopPropagation(); // منع انتقال الضغطة
  }); // نهاية الكتلة

  /* إغلاق القوائم عند الضغط خارجها */
  document.addEventListener("click", (e) => { // عند وقوع الحدث نفّذ
    const t = e.target; // تعريف متغير
    if (pairMenu && !pairMenu.hidden) { // شرط التنفيذ
      if (!pairSelect?.contains(t) && !pairMenu.contains(t)) closePairMenu(); // شرط التنفيذ
    } // نهاية الكتلة
    if (toolsMenu && !toolsMenu.hidden) { // شرط التنفيذ
      if (!toolsMenuBtn?.contains(t) && !toolsMenu.contains(t)) closeToolsMenu(); // شرط التنفيذ
    } // نهاية الكتلة
  }); // نهاية الكتلة

  /* الفريمات الزمنية */
  document.querySelectorAll(".tf-btn[data-tf]").forEach((btn) => { // اختيار عناصر من الصفحة
    btn.addEventListener("click", () => { // عند وقوع الحدث نفّذ
      document.querySelectorAll(".tf-btn[data-tf]").forEach((b) => { // اختيار عناصر من الصفحة
        b.classList.toggle("is-active", b === btn); // تغيير شكل العنصر
      }); // نهاية الكتلة
      document.dispatchEvent(new CustomEvent("rlk6:timeframe-change", { // إرسال حدث للمحرك
        detail: { timeframe: btn.dataset.tf } // قيمة ضمن البيانات
      })); // نهاية الكتلة
    }); // نهاية الكتلة
  }); // نهاية الكتلة

  /* لوحة المؤشرات */
  const btnIndicators = document.getElementById("btnIndicators"); // جلب عنصر من الصفحة
  const indicatorsPanel = document.getElementById("indicatorsPanel"); // جلب عنصر من الصفحة

  function closeIndicatorsPanel() { // إغلاق لوحة المؤشرات
    if (!indicatorsPanel || !btnIndicators) return; // شرط التنفيذ
    indicatorsPanel.hidden = true; // إظهار أو إخفاء
    btnIndicators.classList.remove("is-active"); // تغيير شكل العنصر
  } // نهاية الكتلة

  btnIndicators?.addEventListener("click", () => { // عند وقوع الحدث نفّذ
    if (!indicatorsPanel) return; // شرط التنفيذ
    const open = indicatorsPanel.hidden; // تعريف متغير
    indicatorsPanel.hidden = !open; // إظهار أو إخفاء
    btnIndicators.classList.toggle("is-active", open); // تغيير شكل العنصر
  }); // نهاية الكتلة

  document.getElementById("indicatorsList")?.addEventListener("change", (e) => { // عند وقوع الحدث نفّذ
    const input = e.target; // تعريف متغير
    if (!(input instanceof HTMLInputElement) || !input.dataset.ind) return; // شرط التنفيذ
    document.dispatchEvent(new CustomEvent("rlk6:indicator-toggle", { // إرسال حدث للمحرك
      detail: { // قيمة ضمن البيانات
        indicator: input.dataset.ind, // قيمة ضمن البيانات
        enabled: input.checked // قيمة ضمن البيانات
      } // نهاية الكتلة
    })); // نهاية الكتلة
  }); // نهاية الكتلة

  /* طي/إظهار الجدول الكمي */
  const quantPanel = document.getElementById("quantPanel"); // جلب عنصر من الصفحة
  const btnToggleTable = document.getElementById("btnToggleTable"); // جلب عنصر من الصفحة
  const quantCollapse = document.getElementById("quantCollapse"); // جلب عنصر من الصفحة

  function toggleQuantPanel() { // طي أو إظهار الجدول
    if (!quantPanel) return; // شرط التنفيذ
    const collapsed = quantPanel.classList.toggle("is-collapsed"); // تغيير شكل العنصر
    btnToggleTable?.setAttribute("aria-pressed", String(!collapsed)); // تغيير خاصية العنصر
    btnToggleTable?.classList.toggle("is-active", !collapsed); // تغيير شكل العنصر
  } // نهاية الكتلة

  btnToggleTable?.addEventListener("click", toggleQuantPanel); // عند وقوع الحدث نفّذ
  quantCollapse?.addEventListener("click", toggleQuantPanel); // عند وقوع الحدث نفّذ

  /* أزرار الرسم والإعدادات — إرسال أحداث للمحرك */
  document.getElementById("btnDrawing")?.addEventListener("click", () => { // عند وقوع الحدث نفّذ
    document.dispatchEvent(new CustomEvent("rlk6:drawing-toggle")); // إرسال حدث للمحرك
  }); // نهاية الكتلة
  document.getElementById("btnSettings")?.addEventListener("click", () => { // عند وقوع الحدث نفّذ
    document.dispatchEvent(new CustomEvent("rlk6:chart-settings")); // إرسال حدث للمحرك
  }); // نهاية الكتلة

  /* ═══════════════════════════════════════
     4) استقبال بيانات الشموع والجدول الكمي
     ═══════════════════════════════════════ */

  /**
   * حدث: rlk6:ohlc-update
   * detail = { open, high, low, close, volume }
   */
  document.addEventListener("rlk6:ohlc-update", (event) => { // عند وقوع الحدث نفّذ
    const d = event.detail || {}; // تعريف متغير
    setText("ohlcOpen", d.open); // كتابة القيمة في خانتها
    setText("ohlcHigh", d.high); // كتابة القيمة في خانتها
    setText("ohlcLow", d.low); // كتابة القيمة في خانتها
    setText("ohlcClose", d.close); // كتابة القيمة في خانتها
    setText("ohlcVol", d.volume); // كتابة القيمة في خانتها
    setText("qOpen", d.open); // كتابة القيمة في خانتها
    setText("qHigh", d.high); // كتابة القيمة في خانتها
    setText("qLow", d.low); // كتابة القيمة في خانتها
    setText("qClose", d.close); // كتابة القيمة في خانتها
    setText("qVolume", d.volume); // كتابة القيمة في خانتها
  }); // نهاية الكتلة

  /**
   * حدث: rlk6:quant-update
   * detail = {
   *   rsi, macd, ema, sma, atr,
   *   trend, volatility, regime,
   *   signal, forecast, confidence
   * }
   */
  document.addEventListener("rlk6:quant-update", (event) => { // عند وقوع الحدث نفّذ
    const d = event.detail || {}; // تعريف متغير
    setText("qRsi", d.rsi); // كتابة القيمة في خانتها
    setText("qMacd", d.macd); // كتابة القيمة في خانتها
    setText("qEma", d.ema); // كتابة القيمة في خانتها
    setText("qSma", d.sma); // كتابة القيمة في خانتها
    setText("qAtr", d.atr); // كتابة القيمة في خانتها
    setText("qTrend", d.trend); // كتابة القيمة في خانتها
    setText("qVolat", d.volatility); // كتابة القيمة في خانتها
    setText("qRegime", d.regime); // كتابة القيمة في خانتها
    setText("qSignal", d.signal); // كتابة القيمة في خانتها
    setText("qForecast", d.forecast); // كتابة القيمة في خانتها
    setText("qConfidence", d.confidence); // كتابة القيمة في خانتها
  }); // نهاية الكتلة

  /**
   * حدث: rlk6:chart-ready
   * يُستدعى بعد ربط مكتبة الشموع لإخفاء الـ placeholder
   */
  document.addEventListener("rlk6:forecast-update", (event) => { // استقبال توقع النموذج واحتماله
    const d = event.detail || {}; // بيانات التنبؤ
    setText("qForecast", d.forecast); // كتابة اتجاه التوقع
    setText("qConfidence", d.confidence); // كتابة احتمال النموذج
  }); // نهاية استقبال التنبؤ

  /* مصدر تحديث المؤشرات والتنبؤ هو chart.js لتجنب تكرار طلبات API. */

  document.addEventListener("rlk6:chart-ready", () => { // عند وقوع الحدث نفّذ
    const ph = document.getElementById("chartPlaceholder"); // جلب عنصر من الصفحة
    if (ph) ph.style.display = "none"; // شرط التنفيذ
  }); // نهاية الكتلة

  function setText(id, value) { // كتابة قيمة في الصفحة
    if (value == null) return; // شرط التنفيذ
    const el = document.getElementById(id); // جلب عنصر من الصفحة
    if (el) el.textContent = String(value); // شرط التنفيذ
  } // نهاية الكتلة

  /* ═══════════════════════════════════════
     ملاحظات الربط للمحركات الخارجية
     ───────────────────────────────────────
     الأحداث الصادرة من الواجهة:
       rlk6:tab-change        { tab }
       rlk6:pair-change       { pair }
       rlk6:timeframe-change  { timeframe }
       rlk6:indicator-toggle  { indicator, enabled }
       rlk6:drawing-toggle
       rlk6:chart-settings

     الأحداث الواردة إلى الواجهة:
       rlk6:news-update       { text }
       rlk6:fear-greed-update { value, label }
       rlk6:gauges-update     { btc, compare, trend, rs }
       rlk6:gauge-add         { id, symbol, pair, ... }
       rlk6:ohlc-update       { open, high, low, close, volume }
       rlk6:quant-update      { rsi, macd, ema, ... }
       rlk6:chart-ready

     عنصر الرسم الجاهز للربط:
       #candleChart  — ضع مكتبة Lightweight Charts هنا
     ═══════════════════════════════════════ */
})(); // تنفيذ خطوة ضمن الوظيفة
