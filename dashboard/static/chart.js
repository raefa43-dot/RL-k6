/* RL-K6 — محرك الشموع (Canvas بدون مكتبات خارجية) */
(() => { // دالة مغلقة تحمي المتغيرات
  "use strict"; // الوضع الصارم
  const box = document.getElementById("candleChart"); // حاوية الرسم
  if (!box) return; // توقف إن لم توجد
  const cv = document.createElement("canvas"), c = cv.getContext("2d"); // لوحة الرسم وأداتها
  const note = document.createElement("div"); note.className = "chart-note"; // سطر التنبيه
  box.append(cv, note); // إضافتهما للصفحة
  let pair = "BTCUSDT", tf = "15m"; // العملة والفريم
  let data = [], count = 80, offset = 0, mouse = null, ws = null, run = 0; // حالة الرسم
  const on = {}; // المؤشرات المفعّلة
  document.querySelectorAll("[data-ind]").forEach(i => on[i.dataset.ind] = i.checked); // قراءة الاختيارات
  const send = (name, detail) => document.dispatchEvent(new CustomEvent(name, { detail })); // إرسال حدث للواجهة
  const fmt = n => n.toLocaleString("en-US", { maximumFractionDigits: n < 10 ? 4 : 2 }); // تنسيق الأرقام
  const bar = k => ({ t: +k[0], o: +k[1], h: +k[2], l: +k[3], c: +k[4], v: +k[5] }); // تحويل شمعة Binance
  const MARKET_SNAPSHOT_URL = "https://raw.githubusercontent.com/raefa43-dot/RL-k6/market-data/public/market_snapshot.json";
  let marketSnapshotPromise = null;

  async function getMarketRecord() {
    if (!marketSnapshotPromise) {
      marketSnapshotPromise = (async () => {
        const response = await fetch(MARKET_SNAPSHOT_URL + "?v=" + Date.now(), { cache: "no-store" });
        if (!response.ok) throw new Error("تعذر تحميل لقطة محركات السوق: HTTP " + response.status);
        const snapshot = await response.json();
        if (snapshot.project !== "RL-k6" || snapshot.live_orders !== false || !Array.isArray(snapshot.results)) {
          throw new Error("لقطة محركات السوق غير صالحة");
        }
        return snapshot;
      })();
    }
    const snapshot = await marketSnapshotPromise;
    const symbol = pair.replace(/(USDT)$/, "/$1");
    const record = snapshot.results.find(item =>
      item.symbol === symbol && item.timeframe === tf && item.status === "ok"
    );
    if (!record || !Array.isArray(record.candles) || !record.candles.length) {
      throw new Error("لا توجد بيانات محركات صالحة لهذا الزوج والفاصل");
    }
    return record;
  }

  function publishSnapshotQuant(record) {
    const show = value => value == null || !Number.isFinite(Number(value)) ? "—" : fmt(Number(value));
    const volatility = record.atr_pct == null ? "—" : (Number(record.atr_pct) * 100).toFixed(2) + "%";
    send("rlk6:quant-update", {
      rsi: show(record.rsi_14), macd: show(record.macd), ema: show(record.ema_20),
      sma: show(record.sma_20), atr: show(record.atr_14),
      trend: record.trend_regime || "—",
      volatility: volatility + (record.volatility_regime ? " · " + record.volatility_regime : ""),
      regime: record.market_regime || "—",
      signal: record.signal_status === "OK"
        ? (record.market_signal + " · " + record.signal_strength)
        : "بيانات غير كافية"
    });
  }


  const sma = n => data.map((_, i) => i < n - 1 ? null : data.slice(i - n + 1, i + 1).reduce((s, d) => s + d.c, 0) / n); // المتوسط البسيط
  const ema = n => { let e; return data.map((d, i) => { e = i ? e + (d.c - e) * 2 / (n + 1) : d.c; return e; }); }; // المتوسط الأسي
  const rsi = () => { // مؤشر القوة النسبية 14
    let up = 0, dn = 0; // متوسط الصعود والهبوط
    for (let i = 1; i < data.length; i++) { // المرور على الشموع
      const d = data[i].c - data[i - 1].c, k = Math.min(i, 14); // التغير ومعامل التنعيم
      up += (Math.max(d, 0) - up) / k; dn += (Math.max(-d, 0) - dn) / k; // تنعيم Wilder
    } // نهاية الكتلة
    return dn ? 100 - 100 / (1 + up / dn) : 100; // النتيجة
  }; // نهاية الكتلة

  function draw() { // رسم الشاشة كاملة
    const W = box.clientWidth, H = box.clientHeight, r = window.devicePixelRatio || 1; // المقاسات ودقة الشاشة
    if (!W || !H) return; // لا ترسم إن كانت مخفية
    cv.width = W * r; cv.height = H * r; cv.style.width = W + "px"; cv.style.height = H + "px"; // ضبط الدقة
    c.setTransform(r, 0, 0, r, 0, 0); c.direction = "ltr"; c.font = "10px sans-serif"; // إعداد القلم
    if (!data.length) return; // لا بيانات بعد
    const end = data.length - offset, start = Math.max(0, end - count), view = data.slice(start, end); // الشموع الظاهرة
    const pw = W - 62, ph = H - 18, vh = on.Volume ? ph * 0.18 : 0, main = ph - vh - 30; // مساحات السعر والحجم
    const lines = []; // خطوط المؤشرات
    if (on.EMA) lines.push([ema(20), "#f0b90b"]); // خط EMA20
    if (on.SMA) lines.push([sma(50), "#4aa8ff"]); // خط SMA50
    if (on.BB) { // نطاقات بولينجر
      const m = sma(20), sd = m.map((x, i) => x === null ? null : Math.sqrt(data.slice(i - 19, i + 1).reduce((s, d) => s + (d.c - x) ** 2, 0) / 20)); // الانحراف المعياري
      [2, -2].forEach(k => lines.push([m.map((x, i) => x === null ? null : x + k * sd[i]), "#a78bfa"])); // الحدان العلوي والسفلي
    } // نهاية الكتلة
    let hi = Math.max(...view.map(d => d.h)), lo = Math.min(...view.map(d => d.l)); // أعلى وأدنى سعر
    const pad = (hi - lo) * 0.08 || 1; hi += pad; lo -= pad; // هامش علوي وسفلي
    const step = pw / count, Y = p => 24 + (hi - p) / (hi - lo) * main, X = i => (i + 0.5) * step; // تحويل القيم لإحداثيات
    const vmax = Math.max(...view.map(d => d.v)) || 1; // أكبر حجم تداول
    for (let i = 0; i <= 5; i++) { // خطوط الشبكة
      const p = lo + (hi - lo) * i / 5, y = Y(p); // سعر الخط ومكانه
      c.fillStyle = "rgba(120,145,170,.14)"; c.fillRect(0, y, pw, 1); // رسم الخط
      c.fillStyle = "#8796a8"; c.fillText(fmt(p), pw + 4, y + 3); // كتابة السعر
    } // نهاية الكتلة
    view.forEach((d, i) => { // رسم كل شمعة
      const col = d.c >= d.o ? "#20c997" : "#ff5d6c", x = X(i), w = Math.max(1, step * 0.68); // اللون والمكان والعرض
      c.fillStyle = col; c.fillRect(x - 0.5, Y(d.h), 1, Y(d.l) - Y(d.h)); // الفتيل
      c.fillRect(x - w / 2, Y(Math.max(d.o, d.c)), w, Math.max(1, Math.abs(Y(d.o) - Y(d.c)))); // جسم الشمعة
      if (vh) { c.globalAlpha = 0.35; c.fillRect(x - w / 2, ph - d.v / vmax * vh, w, d.v / vmax * vh); c.globalAlpha = 1; } // عمود الحجم
      if (i % Math.ceil(80 / step) === 0) { // مواضع الوقت
        const t = new Date(d.t); // وقت الشمعة
        c.fillStyle = "#8796a8"; c.fillText(/d|w/.test(tf) ? t.toLocaleDateString("en-GB", { day: "2-digit", month: "short" }) : t.toTimeString().slice(0, 5), x - 12, H - 5); // كتابة الوقت
      } // نهاية الكتلة
    }); // نهاية الكتلة
    lines.forEach(([vals, col]) => { // رسم المؤشرات
      c.strokeStyle = col; c.lineWidth = 1.3; c.beginPath(); // إعداد الخط
      view.forEach((_, i) => { const v = vals[start + i]; if (v !== null) c.lineTo(X(i), Y(v)); }); // نقاط الخط
      c.stroke(); // رسمه
    }); // نهاية الكتلة
    const last = data[data.length - 1], ly = Y(last.c), lc = last.c >= last.o ? "#20c997" : "#ff5d6c"; // السعر الأخير
    if (ly > 20 && ly < ph) { // إن كان داخل الشاشة
      c.strokeStyle = lc; c.setLineDash([4, 3]); c.beginPath(); c.moveTo(0, ly); c.lineTo(pw, ly); c.stroke(); c.setLineDash([]); // خط متقطع
      c.fillStyle = lc; c.fillRect(pw, ly - 8, 62, 16); c.fillStyle = "#08101a"; c.fillText(fmt(last.c), pw + 4, ly + 3); // بطاقة السعر
    } // نهاية الكتلة
    let s = view[view.length - 1]; // الشمعة المعروضة في المعلومات
    if (mouse && mouse.x < pw) { // عند مرور المؤشر
      const i = Math.min(view.length - 1, Math.floor(mouse.x / step)); s = view[i]; // الشمعة تحت المؤشر
      c.fillStyle = "rgba(200,215,230,.5)"; c.fillRect(X(i), 0, 1, ph); c.fillRect(0, mouse.y, pw, 1); // خطا التقاطع
    } // نهاية الكتلة
    c.fillStyle = "#cfd8e3"; c.fillText(`${pair} · ${tf}   O ${fmt(s.o)}  H ${fmt(s.h)}  L ${fmt(s.l)}  C ${fmt(s.c)}`, 8, 14); // معلومات الشمعة
  } // نهاية الكتلة

  function publish() { // تحديث شريط OHLC والجدول
    const d = data[data.length - 1]; // آخر شمعة
    send("rlk6:ohlc-update", { open: fmt(d.o), high: fmt(d.h), low: fmt(d.l), close: fmt(d.c), volume: fmt(d.v) }); // إرسال OHLC
  } // نهاية الكتلة

  async function loadQuant(id) { // جلب نتائج محركات Python
    const symbol = pair.replace(/(USDT)$/, "/$1"); // تحويل رمز الرسم إلى صيغة RL-K6
    try {
      const res = await fetch("/api/quant?symbol=" + encodeURIComponent(symbol) + "&timeframe=" + encodeURIComponent(tf), { cache: "no-store" });
      if (id !== run) return; // تجاهل نتيجة طلب قديم
      if (res.status === 404) {
        const record = await getMarketRecord();
        if (id !== run) return;
        publishSnapshotQuant(record);
        return;
      }
      if (!res.ok) {
        let detail = "";
        try { detail = (await res.json()).message || ""; } catch {}
        throw new Error(detail || ("تعذر جلب التحليل الكمي: HTTP " + res.status));
      }
      const q = await res.json();
      if (id !== run) return;
      if (q.project !== "RL-k6" || q.live_orders !== false || q.paper_trading !== false) {
        throw new Error("استجابة التحليل الكمي غير صالحة");
      }
      const show = value => value == null || !Number.isFinite(Number(value)) ? "—" : fmt(Number(value));
      const volatility = q.volatility == null ? "—" : (Number(q.volatility) * 100).toFixed(2) + "%";
      send("rlk6:quant-update", {
        rsi: show(q.rsi), macd: show(q.macd), ema: show(q.ema), sma: show(q.sma), atr: show(q.atr),
        trend: q.trend || "—", volatility: volatility + (q.volatility_regime ? " · " + q.volatility_regime : ""),
        regime: q.regime || "—",
        signal: q.signal_status === "OK" ? (q.signal + " · " + q.signal_strength) : "بيانات غير كافية"
      });
    } catch (error) {
      if (id !== run) return;
      send("rlk6:quant-update", { rsi: "—", macd: "—", ema: "—", sma: "—", atr: "—", trend: "—", volatility: "—", regime: "—", signal: "تعذر التحليل" });
      send("rlk6:quant-error", { message: error?.message || "تعذر التحليل الكمي" });
    }
  } // نهاية الكتلة

  async function loadForecast(id) { // قراءة لقطة التنبؤ الثابتة المنشورة على GitHub Pages
    const symbol = pair.replace(/(USDT)$/, "/$1");
    const snapshotUrl = "https://raw.githubusercontent.com/raefa43-dot/RL-k6/market-data/public/forecast_snapshot.json";
    try {
      const res = await fetch(snapshotUrl + "?v=" + Date.now(), { cache: "no-store" });
      if (!res.ok) throw new Error("HTTP " + res.status);
      const snapshot = await res.json();
      if (id !== run) return;
      if (snapshot.project !== "RL-k6" || snapshot.live_orders !== false || snapshot.paper_trading !== false) {
        throw new Error("ملف التنبؤ غير صالح");
      }
      const result = snapshot.timeframes?.[tf]?.symbols?.[symbol];
      if (!result || result.status !== "ok" || result.confidence == null) {
        send("rlk6:forecast-update", { forecast: result?.message || "لا يوجد تنبؤ لهذا الزوج والفاصل", confidence: "—" });
        return;
      }
      const labels = { UP: "صعود", DOWN: "هبوط", NEUTRAL: "محايد" };
      const label = labels[result.forecast] || result.forecast || "—";
      const percent = (Number(result.confidence) * 100).toFixed(1) + "%";
      const generated = snapshot.generated_at ? new Date(snapshot.generated_at).toLocaleString() : "";
      send("rlk6:forecast-update", {
        forecast: label + " خلال " + (Number(snapshot.horizon) || 20) + " شمعة",
        confidence: percent + " (احتمال غير معاير) · " + generated
      });
    } catch (error) {
      if (id !== run) return;
      send("rlk6:forecast-update", { forecast: "التنبؤ الدوري غير متاح حالياً", confidence: "—" });
      send("rlk6:forecast-error", { message: error?.message || "تعذر قراءة لقطة التنبؤ" });
    }
  } // نهاية الكتلة

  async function load() { // جلب البيانات
    const id = ++run; // رقم الطلب لتجاهل القديم
    ws?.close(); ws = null; data = []; offset = 0; note.textContent = "جارٍ التحميل…"; draw(); // تصفير
    try { // محاولة الاتصال
      let res = await fetch(`/api/candles?symbol=${encodeURIComponent(pair.replace(/(USDT)$/, "/$1"))}&timeframe=${encodeURIComponent(tf)}&limit=500`, { cache: "no-store" }); // طلب البيانات من محرك RL-K6 أولاً
      let rows;
      if (res.status === 404) { // صفحات GitHub تستخدم لقطة المحركات ثم بث Binance
        try {
          const record = await getMarketRecord();
          rows = record.candles.map(x => ({
            t: +x.timestamp, o: +x.open, h: +x.high, l: +x.low, c: +x.close, v: +x.volume
          }));
        } catch (snapshotError) {
          res = await fetch(`https://data-api.binance.vision/api/v3/klines?symbol=${pair}&interval=${tf.toLowerCase()}&limit=500`);
          if (!res.ok) throw new Error(snapshotError.message || `تعذر جلب بيانات Binance: HTTP ${res.status}`);
          rows = (await res.json()).map(bar);
        }
      } else {
        if (!res.ok) {
          let detail = "";
          try { detail = (await res.json()).message || ""; } catch {}
          throw new Error(detail || `تعذر جلب بيانات RL-K6: HTTP ${res.status}`);
        }
        const payload = await res.json();
        if (payload.project !== "RL-k6" || payload.live_orders !== false || !Array.isArray(payload.candles)) {
          throw new Error("استجابة بيانات RL-K6 غير صالحة");
        }
        rows = payload.candles.map(x => ({ t: +x.timestamp, o: +x.open, h: +x.high, l: +x.low, c: +x.close, v: +x.volume }));
      }
      if (id !== run) return; // تجاهل الرد القديم
      if (!rows.length) throw new Error("لا توجد شموع متاحة لهذا الزوج والفاصل");
      data = rows; note.textContent = ""; // حفظ الشموع
      loadQuant(id); // جلب المؤشرات والإشارات من محركات Python
      loadForecast(id); // جلب التنبؤ واحتمال النموذج
      ws = new WebSocket(`wss://data-stream.binance.vision/ws/${pair.toLowerCase()}@kline_${tf.toLowerCase()}`); // البث المباشر
      ws.onmessage = e => { // عند وصول تحديث
        if (id !== run) return; // بث قديم
        const k = JSON.parse(e.data).k, n = bar([k.t, k.o, k.h, k.l, k.c, k.v]); // الشمعة الحالية
        if (data.at(-1).t === n.t) data[data.length - 1] = n; else { data.push(n); if (offset) offset++; } // تعديل أو إضافة
        publish(); draw(); // تحديث الشاشة
        if (k.x) { loadQuant(id); loadForecast(id); } // تحديث التحليل والتنبؤ عند إغلاق الشمعة
      }; // نهاية الكتلة
      ws.onclose = () => { if (id === run) note.textContent = "انقطع البث المباشر، غيّر الفريم لإعادة الاتصال"; }; // تنبيه الانقطاع
    } catch (error) { // عند فشل الاتصال لا نعرض بيانات وهمية
      if (id !== run) return; // طلب قديم
      data = [];
      note.textContent = error?.message || "تعذر تحميل بيانات السوق الحقيقية";
      send("rlk6:chart-error", { message: note.textContent });
    } // نهاية الكتلة
    send("rlk6:chart-ready"); if (data.length) publish(); draw(); // تحديث الرسم
  } // نهاية الكتلة

  const zoom = f => { count = Math.round(Math.min(250, Math.max(20, count * f))); draw(); }; // تكبير وتصغير
  const fingers = new Map(); let lastX = 0, gap = 0; // تتبع الأصابع
  cv.addEventListener("wheel", e => { e.preventDefault(); zoom(e.deltaY > 0 ? 1.1 : 0.9); }, { passive: false }); // عجلة الفأرة
  cv.addEventListener("pointerdown", e => { fingers.set(e.pointerId, e.offsetX); lastX = e.offsetX; gap = 0; cv.setPointerCapture(e.pointerId); }); // بداية اللمس
  cv.addEventListener("pointermove", e => { // الحركة
    mouse = { x: e.offsetX, y: e.offsetY }; // مكان المؤشر
    if (fingers.has(e.pointerId)) { // أثناء السحب
      fingers.set(e.pointerId, e.offsetX); // تحديث الإصبع
      if (fingers.size === 2) { // إصبعان: تكبير
        const [a, b] = [...fingers.values()], g = Math.abs(a - b) || 1; // المسافة بينهما
        if (gap) zoom(gap / g); gap = g; return; // تطبيق التكبير
      } // نهاية الكتلة
      const n = Math.trunc((e.offsetX - lastX) / ((box.clientWidth - 62) / count)); // عدد الشموع المسحوبة
      if (n) { offset = Math.max(0, Math.min(data.length - 20, offset + n)); lastX = e.offsetX; } // التحريك
    } // نهاية الكتلة
    draw(); // إعادة الرسم
  }); // نهاية الكتلة
  ["pointerup", "pointercancel"].forEach(t => cv.addEventListener(t, e => { fingers.delete(e.pointerId); lastX = [...fingers.values()][0] ?? 0; })); // نهاية اللمس
  cv.addEventListener("pointerleave", () => { mouse = null; draw(); }); // إخفاء التقاطع

  document.addEventListener("rlk6:pair-change", e => { pair = e.detail.pair; load(); }); // تغيير العملة
  document.addEventListener("rlk6:timeframe-change", e => { tf = e.detail.timeframe; load(); }); // تغيير الفريم
  document.addEventListener("rlk6:indicator-toggle", e => { on[e.detail.indicator] = e.detail.enabled; draw(); }); // تشغيل مؤشر
  new ResizeObserver(draw).observe(box); // إعادة الرسم عند تغير الحجم
  load(); // البداية
})(); // تنفيذ خطوة ضمن الوظيفة
