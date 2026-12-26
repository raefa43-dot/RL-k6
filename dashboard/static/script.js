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

  /* استقبال نص الأخبار من محرك الأخبار الحقيقي */
  document.addEventListener("rlk6:news-update", (event) => { // عند وقوع الحدث نفّذ
    const text = event.detail?.text; // تعريف متغير
    if (newsTrack && typeof text === "string") newsTrack.textContent = text; // شرط التنفيذ
  }); // نهاية الكتلة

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
   *   btc?:      { price, change, trend, strength },
   *   compare?:  { value, change, trend, strength },
   *   trend?:    { value, change, dir, power },
   *   rs?:       { value, change, trend, level }
   * }
   */
  document.addEventListener("rlk6:gauges-update", (event) => { // عند وقوع الحدث نفّذ
    const d = event.detail || {}; // تعريف متغير
    applyGauge(d.btc, { // تعبئة العداد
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

  /* ربط التحليل الكمي والتنبؤ بخادم RL-K6 */
  let analysisPair = "BTC/USDT";
  let analysisTimeframe = "15m";
  let analysisRequestId = 0;

  function normalizePair(value) {
    const raw = String(value || "").trim().toUpperCase().replace("/", "");
    if (!raw.endsWith("USDT") || raw.length <= 4) return "";
    return raw.slice(0, -4) + "/USDT";
  }

  function formatMetric(value, digits = 4) {
    const numeric = Number(value);
    return Number.isFinite(numeric) ? numeric.toFixed(digits) : "--";
  }

  async function refreshEngineAnalysis() {
    const requestId = ++analysisRequestId;
    const query = new URLSearchParams({
      symbol: analysisPair,
      timeframe: analysisTimeframe
    });
    const quantUrl = `/api/quant?${query.toString()}`;
    const forecastUrl = `/api/forecast?${query.toString()}`;

    ["qRsi", "qMacd", "qEma", "qSma", "qAtr", "qTrend",
      "qVolat", "qRegime", "qSignal"].forEach((id) => setText(id, "--"));
    setText("qForecast", "جارٍ الحساب");
    setText("qConfidence", "--");

    const [quantResult, forecastResult] = await Promise.allSettled([
      fetch(quantUrl, { cache: "no-store" }),
      fetch(forecastUrl, { cache: "no-store" })
    ]);
    if (requestId !== analysisRequestId) return;

    if (quantResult.status === "fulfilled" && quantResult.value.ok) {
      const data = await quantResult.value.json();
      if (requestId !== analysisRequestId) return;
      if (data.status === "ok") {
        document.dispatchEvent(new CustomEvent("rlk6:quant-update", {
          detail: {
            rsi: formatMetric(data.rsi, 2),
            macd: formatMetric(data.macd, 6),
            ema: formatMetric(data.ema, 4),
            sma: formatMetric(data.sma, 4),
            atr: formatMetric(data.atr, 4),
            trend: data.trend,
            volatility: data.volatility_regime,
            regime: data.regime,
            signal: data.signal
          }
        }));
      } else if (data.status === "insufficient_data") {
        setText("qSignal", "بيانات غير كافية");
      }
    } else {
      setText("qSignal", "تعذر جلب التحليل");
    }

    if (forecastResult.status === "fulfilled") {
      const response = forecastResult.value;
      const data = await response.json().catch(() => ({}));
      if (requestId !== analysisRequestId) return;
      if (response.ok && data.status === "ok") {
        const confidence = Number(data.confidence);
        document.dispatchEvent(new CustomEvent("rlk6:forecast-update", {
          detail: {
            forecast: data.forecast,
            confidence: Number.isFinite(confidence)
              ? (confidence * 100).toFixed(1) + "%"
              : "--",
            confidenceType: data.confidence_type,
            probabilities: data.probabilities,
            horizon: data.horizon
          }
        }));
      } else if (data.status === "model_not_trained") {
        setText("qForecast", "النموذج غير مدرّب");
        setText("qConfidence", "--");
      } else if (data.status === "insufficient_data") {
        setText("qForecast", "بيانات غير كافية");
        setText("qConfidence", "--");
      } else {
        setText("qForecast", data.message || "تعذر حساب التنبؤ");
        setText("qConfidence", "--");
      }
    } else {
      setText("qForecast", "تعذر الاتصال بمحرك التنبؤ");
      setText("qConfidence", "--");
    }
  }

  document.addEventListener("rlk6:pair-change", (event) => {
    const pair = normalizePair(event.detail?.pair);
    if (!pair) return;
    analysisPair = pair;
    refreshEngineAnalysis();
  });

  document.addEventListener("rlk6:timeframe-change", (event) => {
    const timeframe = String(event.detail?.timeframe || "");
    analysisTimeframe = timeframe;
    refreshEngineAnalysis();
  });

  refreshEngineAnalysis();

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
