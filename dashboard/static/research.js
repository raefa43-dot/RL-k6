/* RL-K6 — ربط صفحة التحليل بمخرجات المحركات المنشورة */
const MARKET_URL = "https://raw.githubusercontent.com/raefa43-dot/RL-k6/market-data/public/market_snapshot.json";
const FORECAST_URL = "https://raw.githubusercontent.com/raefa43-dot/RL-k6/market-data/public/forecast_snapshot.json";
const $ = id => document.getElementById(id);
const labels = {
  UPTREND:"اتجاه صاعد", DOWNTREND:"اتجاه هابط", RANGE:"عرضي",
  HIGH_VOLATILITY:"تقلب مرتفع", LOW_VOLATILITY:"تقلب منخفض",
  NORMAL:"طبيعي", HIGH:"مرتفع", LOW:"منخفض",
  BULLISH:"صعود", BEARISH:"هبوط", NEUTRAL:"انتظار",
  UP:"صعود", DOWN:"هبوط"
};
const label = value => labels[value] || value || "غير محدد";
const fmt = (value, digits=2) => Number.isFinite(Number(value))
  ? Number(value).toLocaleString("en-US",{minimumFractionDigits:digits,maximumFractionDigits:digits}) : "—";
const pct = value => Number.isFinite(Number(value)) ? (Number(value)*100).toFixed(2)+"%" : "—";
const numberPct = value => Number.isFinite(Number(value)) ? Number(value).toFixed(2)+"%" : "—";
let researchLoading = false;
let marketGeneratedAt = null;
let forecastGeneratedAt = null;

function renderNews(news) {
  const host = $("news-headlines");
  if (!host) return;
  host.replaceChildren();
  const items = Array.isArray(news?.items) ? news.items.filter(x=>x?.title&&x?.url).slice(0,12) : [];
  if (!items.length) { host.textContent = "لا توجد أخبار متاحة حالياً."; return; }
  const urgent=/عاجل|خبر\s*عاجل|breaking|urgent|alert/i;
  const positive=/ارتفاع|صعود|مكاسب|نمو|انتعاش|قفزة|إيجابي|rally|surge|gains?|growth|bullish|positive|approval/i;
  const track=document.createElement("div"); track.className="news-track";
  items.forEach(item=>{
    const a=document.createElement("a"); a.href=item.url; a.target="_blank";
    a.rel="noopener noreferrer"; a.textContent=String(item.title).trim();
    a.className=urgent.test(item.title)?"news-urgent":positive.test(item.title)?"news-positive":"news-neutral";
    track.append(a);
  });
  for (const node of [...track.children]) track.append(node.cloneNode(true));
  host.append(track);
}

function candleMap(item) {
  const map=new Map();
  for(const candle of Array.isArray(item?.candles)?item.candles:[]){
    const t=Number(candle.timestamp), p=Number(candle.close);
    if(Number.isFinite(t)&&Number.isFinite(p)&&p>0) map.set(t,p);
  }
  return map;
}
function pearson(a,b) {
  if(a.length!==b.length||a.length<10) return null;
  const ma=a.reduce((s,x)=>s+x,0)/a.length, mb=b.reduce((s,x)=>s+x,0)/b.length;
  let cov=0,va=0,vb=0;
  for(let i=0;i<a.length;i++){const x=a[i]-ma,y=b[i]-mb;cov+=x*y;va+=x*x;vb+=y*y;}
  return va>0&&vb>0?cov/Math.sqrt(va*vb):null;
}
function relativeMetrics(item,btc) {
  const a=candleMap(item),b=candleMap(btc);
  const times=[...a.keys()].filter(t=>b.has(t)).sort((x,y)=>x-y);
  if(times.length<21) return null;
  const window=times.slice(-21);
  const assetStart=a.get(window[0]),assetEnd=a.get(window.at(-1));
  const btcStart=b.get(window[0]),btcEnd=b.get(window.at(-1));
  const assetReturns=[],btcReturns=[];
  for(let i=1;i<window.length;i++){
    assetReturns.push(a.get(window[i])/a.get(window[i-1])-1);
    btcReturns.push(b.get(window[i])/b.get(window[i-1])-1);
  }
  const assetReturn=assetEnd/assetStart-1,btcReturn=btcEnd/btcStart-1;
  return {assetReturn,btcReturn,relative:assetReturn-btcReturn,correlation:pearson(assetReturns,btcReturns)};
}
function renderRelative(results) {
  const body=$("relative-rows"),message=$("relative-message");
  if(!body) return;
  body.replaceChildren();
  const rows=results.filter(x=>x.status==="ok"&&x.timeframe==="15m");
  const btc=rows.find(x=>x.symbol==="BTC/USDT");
  if(!btc){if(message)message.textContent="بيانات BTC غير متاحة لنفس الفاصل.";return;}
  let count=0;
  for(const item of rows){
    if(item.symbol==="BTC/USDT") continue;
    const metrics=relativeMetrics(item,btc); if(!metrics) continue;
    const tr=document.createElement("tr");
    [item.symbol,pct(metrics.assetReturn),pct(metrics.btcReturn),pct(metrics.relative),
      metrics.correlation===null?"بيانات غير كافية":fmt(metrics.correlation,3)]
      .forEach(value=>{const td=document.createElement("td");td.textContent=value;tr.append(td);});
    body.append(tr);count++;
  }
  if(message) message.textContent=count
    ?"مقارنة "+count+" أصول مع BTC باستخدام 20 شمعة مغلقة متطابقة زمنياً."
    :"لا توجد بيانات شموع متطابقة كافية للمقارنة.";
}
function setModule(id,{status,values,note}) {
  const section=$(id); if(!section) return;
  const state=section.querySelector(".quant-state");
  if(state&&status) state.textContent=status;
  const metrics=section.querySelectorAll(".quant-metric b");
  (values||[]).forEach((value,index)=>{if(metrics[index])metrics[index].textContent=String(value??"—");});
  const noteNode=section.querySelector(".quant-note");
  if(noteNode&&note)noteNode.textContent=note;
}
function getMarketRecord(results,symbol="BTC/USDT",timeframe="15m") {
  return results.find(item=>item.symbol===symbol&&item.timeframe===timeframe&&item.status==="ok");
}
function renderModules(market,forecast) {
  const results=market.results||[];
  const reference=getMarketRecord(results);
  const forecastItem=forecast.timeframes?.["15m"]?.symbols?.["BTC/USDT"];
  const quality=forecast.model_quality?.["15m"];

  if(reference?.signal_status==="OK"){
    const reasons=(reference.signal_reasons||[]).map(label).join("، ");
    setModule("market-signals",{
      status:"موصول · BTC/USDT · 15m",
      values:[label(reference.market_signal),fmt(reference.signal_score,3),label(reference.signal_strength)],
      note:"آخر إشارة من محرك market_signal على شمعة مغلقة. الأسباب: "+(reasons||"لم يسجل المحرك أسباباً إضافية")+"."
    });
  }else{
    setModule("market-signals",{
      status:"بانتظار تحديث لقطة الإشارات",
      values:["—","—","—"],
      note:"المحرك موصول في مسار التحديث؛ ستظهر قراءته بعد توليد لقطة السوق الجديدة."
    });
  }

  if(forecastItem?.status==="ok"){
    const probs=forecastItem.probabilities||{};
    setModule("ai-forecast",{
      status:"نموذج مدرّب · BTC/USDT · 15m",
      values:[label(forecastItem.forecast),pct(probs.UP),pct(forecastItem.confidence)],
      note:"أفق التنبؤ "+(forecast.horizon||20)+" شمعة. "+
        (forecastItem.confidence_type==="temperature_scaled_class_probability"
          ?"الاحتمال ناتج عن معايرة Temperature Scaling."
          :"الاحتمال غير معاير؛ راجع حالة المعايرة قبل تفسير الثقة.")+
        " آخر توليد: "+
        (forecast.generated_at?new Date(forecast.generated_at).toLocaleString("ar"):"غير محدد")+"."
    });
  }else{
    setModule("ai-forecast",{
      status:"لقطة التنبؤ غير متاحة",
      values:["—","—","—"],
      note:"لم تتوفر نتيجة صالحة لهذا الزوج والفاصل في ملف التنبؤ المنشور."
    });
  }

  if(reference?.backtest){
    const bt=reference.backtest;
    setModule("backtesting",{
      status:"اختبار تاريخي موصول · BTC/USDT · 15m",
      values:[fmt(bt.final_capital,2),numberPct(bt.total_return_pct),fmt(bt.trades_count,0)],
      note:"محاكاة تاريخية بإشارات الشموع المغلقة مع احتساب الرسوم والانزلاق المحددين في الإعدادات. لا تُرسل أوامر تداول."
    });
  }else{
    setModule("backtesting",{
      status:"بانتظار لقطة الاختبار",
      values:["—","—","—"],
      note:"تُحسب نتائج الاختبار التاريخي ضمن تحديث السوق القادم؛ لا نعرض أرقاماً قبل توفر المخرجات."
    });
  }

  if(reference?.performance&&reference?.backtest){
    const perf=reference.performance;
    setModule("performance",{
      status:"تقرير الأداء موصول · BTC/USDT · 15m",
      values:[perf.profit_factor==null?"غير محدود":fmt(perf.profit_factor,2),
        numberPct(reference.backtest.max_drawdown_pct),fmt(perf.expectancy_per_trade,2)],
      note:"يشمل معامل الربح، أقصى تراجع، ومتوسط ربح/خسارة الصفقة. الخسائر المتتالية القصوى: "+
        fmt(perf.max_consecutive_losses,0)+"."
    });
  }else{
    setModule("performance",{
      status:"بانتظار نتائج الاختبار",
      values:["—","—","—"],
      note:"تقرير الأداء يعتمد على سجل صفقات الاختبار التاريخي ولا يعرض قيماً غير محسوبة."
    });
  }

  if(quality?.evaluation==="chronological_out_of_sample_test"){
    setModule("engine-quality",{
      status:"تقييم اختبار زمني موصول · 15m",
      values:[pct(quality.accuracy),fmt(quality.log_loss,3),fmt(quality.brier_score,3)],
      note:"التدريب: "+fmt(quality.training_rows,0)+" صف، والاختبار المستقل زمنياً: "+
        fmt(quality.test_rows,0)+" صف. هذه مقاييس اختبار تاريخي وليست ضماناً للنتائج القادمة."
    });
  }else{
    setModule("engine-quality",{
      status:"بانتظار تقرير تقييم النموذج",
      values:["—","—","—"],
      note:"سيتم عرض الدقة وLog Loss وBrier Score بعد نشر تقرير التدريب ضمن لقطة التنبؤ التالية."
    });
  }

  const updates=Array.isArray(market.data_updates)?market.data_updates:[];
  // NO_NEW_DATA is healthy: the stored series is already current.
  const successful=updates.filter(x=>["SUCCESS","NO_NEW_DATA"].includes(x.status)).length;
  const partial=updates.filter(x=>x.status==="PARTIAL").length;
  const failed=updates.filter(x=>x.status==="FAILED").length;
  const gaps=updates.reduce((sum,x)=>sum+(Number(x.gaps)||0),0);
  const caught=updates.filter(x=>x.catch_up_complete===true).length;
  const syncRows=results.filter(x=>x.timeframe!=="15m"&&x.timeframe_sync);
  const aligned=syncRows.filter(x=>x.timeframe_sync.status==="aligned").length;
  const syncIssues=syncRows.filter(x=>["mismatch","target_candle_missing"].includes(x.timeframe_sync.status)).length;
  setModule("data-integrity",{
    status:"فحص بيانات موصول · "+successful+"/"+updates.length+" سلسلة سليمة",
    values:[updates.length?fmt(successful/updates.length*100,1)+"%":"—",fmt(gaps,0),
      syncRows.length?aligned+"/"+syncRows.length+" متزامن":"بانتظار الفحص"],
    note:"السلاسل قيد اللحاق: "+partial+"، الفاشلة: "+failed+"، المكتملة حتى آخر شمعة مغلقة: "+
      caught+"/"+updates.length+". مزامنة 15m مع الأطر الأعلى: "+aligned+"/"+syncRows.length+
      " متزامن، و"+syncIssues+" حالات اختلاف. لا تُحتسب الفواصل التي لم تغلق بعد كاختلاف."
  });

  const news=market.news||{};
  const sources=Array.isArray(news.sources)?news.sources.length:0;
  setModule("news-analysis",{
    status:"موجز الأخبار · "+(news.status||"غير متاح"),
    values:[fmt(sources,0),"غير متاح",news.fetched_at?new Date(news.fetched_at).toLocaleString("ar"):"—"],
    note:"المتوفر حالياً عناوين RSS ومصادرها فقط. تصنيف أثر الخبر على السعر والسيولة لم يُنفذ بعد، لذلك لا نعرض تحليلاً غير موجود."
  });
}
async function loadResearch() {
  if(researchLoading)return;
  researchLoading=true;
  const status=$("market-status"),body=$("market-rows");
  try{
    const [marketResponse,forecastResponse]=await Promise.all([
      fetch(MARKET_URL+"?v="+Date.now(),{cache:"no-store"}),
      fetch(FORECAST_URL+"?v="+Date.now(),{cache:"no-store"})
    ]);
    if(!marketResponse.ok)throw Error("Market snapshot HTTP "+marketResponse.status);
    const market=await marketResponse.json();
    if(market.project!=="RL-k6"||!Array.isArray(market.results)||market.live_orders!==false)
      throw Error("ملف بيانات السوق غير صالح");
    let forecast={};
    if(forecastResponse.ok){
      forecast=await forecastResponse.json();
      if(forecast.project!=="RL-k6"||forecast.live_orders!==false||forecast.paper_trading!==false)
        throw Error("ملف التنبؤ غير صالح");
    }
    if(market.generated_at!==marketGeneratedAt){
      marketGeneratedAt=market.generated_at;
      renderNews(market.news);
      const rows=market.results.filter(x=>x.status==="ok"&&x.timeframe==="15m");
      if(body){
        body.replaceChildren();
        rows.forEach(item=>{
          const tr=document.createElement("tr");
          [item.symbol,label(item.market_regime),label(item.trend_regime),label(item.volatility_regime),
            fmt(item.close,item.close<1?6:2),fmt(item.rsi_14)]
            .forEach(value=>{const td=document.createElement("td");td.textContent=value;tr.append(td);});
          body.append(tr);
        });
        if(!rows.length){
          const tr=document.createElement("tr"),td=document.createElement("td");
          td.colSpan=6;td.textContent="لا توجد نتائج صالحة حالياً.";tr.append(td);body.append(tr);
        }
      }
      if(status)status.textContent="بيانات 15m · "+rows.length+" أصل";
      if($("research-health"))$("research-health").textContent=
        "آخر تحديث: "+(market.generated_at?new Date(market.generated_at).toLocaleString("ar"):"غير محدد");
      renderRelative(market.results);
    }
    if(forecast.generated_at!==forecastGeneratedAt)forecastGeneratedAt=forecast.generated_at||null;
    renderModules(market,forecast);
  }catch(error){
    if(status)status.textContent="تعذر تحميل البيانات";
    if(body)body.innerHTML='<tr><td colspan="6">تعذر تحميل البيانات الفعلية.</td></tr>';
    if($("research-health"))$("research-health").textContent="البيانات غير متاحة";
    console.warn("RL-K6 research engine connection failed:",error);
  }finally{
    researchLoading=false;
  }
}
loadResearch();
setInterval(loadResearch,60000);
