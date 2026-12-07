"use strict";
const SNAPSHOT_URL="https://raw.githubusercontent.com/raefa43-dot/RL-k6/market-data/public/market_snapshot.json";
const $=id=>document.getElementById(id);
let snapshot=null,selectedSymbol="BTC/USDT",selectedTimeframe="15m",newsItems=[],newsIndex=0;
const labels={UPTREND:"اتجاه صاعد",DOWNTREND:"اتجاه هابط",RANGE:"عرضي",HIGH_VOLATILITY:"تقلب مرتفع",LOW_VOLATILITY:"تقلب منخفض",NORMAL:"طبيعي",HIGH:"مرتفع",LOW:"منخفض"};
const label=value=>labels[value]||value||"غير محدد";
const fmt=(value,digits=2)=>Number.isFinite(Number(value))?Number(value).toLocaleString("en-US",{minimumFractionDigits:digits,maximumFractionDigits:digits}):"—";
const currentRows=()=>Array.isArray(snapshot?.results)?snapshot.results.filter(x=>x.timeframe===selectedTimeframe&&x.status==="ok"):[];
function renderNews(news){
 const host=$("news-headlines"),counter=$("news-counter");
 const items=Array.isArray(news?.items)?news.items.filter(item=>item&&item.title&&item.url).slice(0,10):[];
 host.replaceChildren();
 if(!items.length){const p=document.createElement("p");p.className="news-empty";p.textContent="لا توجد أخبار متاحة حالياً.";host.append(p);counter.textContent="لا توجد أخبار";return}
 counter.textContent=items.length+" أخبار";
 items.forEach(item=>{
  const link=document.createElement("a"),title=document.createElement("span"),meta=document.createElement("span"),source=document.createElement("span"),date=document.createElement("span");
  link.className="news-item";link.href=item.url;link.target="_blank";link.rel="noopener noreferrer";
  title.className="news-item-title";const rawTitle=String(item.title).trim();title.textContent=rawTitle.toLowerCase().startsWith("http")?"فتح الخبر من "+(item.source||"المصدر"):rawTitle;
  meta.className="news-item-meta";source.className="news-item-source";source.textContent=item.source||"مصدر إخباري";
  date.textContent=item.published_at||item.published||item.date||"";
  meta.append(source,date);link.append(title,meta);host.append(link);
 });
}
function drawCandles(candles){
 const canvas=$("price-chart"),empty=$("chart-empty");if(!canvas||!empty)return;
 const bars=Array.isArray(candles)?candles.slice(-100):[],width=canvas.clientWidth,height=canvas.clientHeight;
 if(!bars.length||width<30||height<30){canvas.hidden=true;empty.hidden=false;return}
 const values=bars.map(x=>[Number(x.open),Number(x.high),Number(x.low),Number(x.close)]);
 if(values.some(v=>!v.every(Number.isFinite))){canvas.hidden=true;empty.hidden=false;return}
 canvas.hidden=false;empty.hidden=true;
 const dpr=Math.max(1,window.devicePixelRatio||1);canvas.width=Math.round(width*dpr);canvas.height=Math.round(height*dpr);
 const ctx=canvas.getContext("2d");ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,width,height);
 let max=Math.max(...values.map(v=>v[1])),min=Math.min(...values.map(v=>v[2]));const pad=(max-min)*.07||Math.abs(max)*.002||1;max+=pad;min-=pad;
 const left=8,right=66,top=12,bottom=23,plotW=Math.max(1,width-left-right),plotH=Math.max(1,height-top-bottom),y=v=>top+(max-v)/(max-min)*plotH;
 ctx.font="9px Tahoma,Arial";ctx.textAlign="left";ctx.textBaseline="middle";
 for(let i=0;i<=4;i++){const yy=top+plotH*i/4;ctx.strokeStyle="#29394c";ctx.lineWidth=1;ctx.beginPath();ctx.moveTo(left,yy);ctx.lineTo(left+plotW,yy);ctx.stroke();const value=max-(max-min)*i/4;ctx.fillStyle="#8fa0b4";ctx.fillText(value.toLocaleString("en-US",{maximumFractionDigits:value<1?5:2}),left+plotW+5,yy)}
 const step=plotW/bars.length,bodyW=Math.max(1.5,Math.min(9,step*.62));
 values.forEach((v,i)=>{const x=left+step*(i+.5),up=v[3]>=v[0],color=up?"#38cbb3":"#ed7884";ctx.strokeStyle=color;ctx.fillStyle=color;ctx.lineWidth=1;ctx.beginPath();ctx.moveTo(x,y(v[1]));ctx.lineTo(x,y(v[2]));ctx.stroke();const topBody=Math.min(y(v[0]),y(v[3])),bodyH=Math.max(1,Math.abs(y(v[3])-y(v[0])));ctx.fillRect(x-bodyW/2,topBody,bodyW,bodyH)});
 const time=t=>Number.isFinite(Number(t))?new Date(Number(t)).toLocaleTimeString("ar",{hour:"2-digit",minute:"2-digit"}):"";
 ctx.fillStyle="#8fa0b4";ctx.textBaseline="alphabetic";ctx.textAlign="left";ctx.fillText(time(bars[0].timestamp),left,height-5);ctx.textAlign="right";ctx.fillText(time(bars[bars.length-1].timestamp),left+plotW,height-5);
}
function renderSymbols(){
 const symbols=[...new Set((snapshot?.results||[]).map(x=>x.symbol).filter(Boolean))],select=$("symbol-select");
 select.replaceChildren();
 symbols.forEach(symbol=>{const option=document.createElement("option");option.value=symbol;option.textContent=symbol;select.append(option)});
 if(!symbols.includes(selectedSymbol))selectedSymbol=symbols.includes("BTC/USDT")?"BTC/USDT":(symbols[0]||"");
 select.value=selectedSymbol;$("coin-count").textContent=symbols.length;
 const list=$("coin-list");list.replaceChildren();
 symbols.forEach(symbol=>{const row=(snapshot.results||[]).find(x=>x.symbol===symbol&&x.timeframe===selectedTimeframe&&x.status==="ok"),button=document.createElement("button"),name=document.createElement("b"),price=document.createElement("small");button.type="button";button.className="coin-item"+(symbol===selectedSymbol?" selected":"");name.textContent=symbol.replace("/USDT","");price.textContent=row?fmt(row.close,row.close<1?5:2):"—";button.append(name,price);button.addEventListener("click",()=>{selectedSymbol=symbol;select.value=symbol;renderMarket()});list.append(button)});
}
function renderMarket(){
 const rows=currentRows(),item=rows.find(x=>x.symbol===selectedSymbol)||rows[0],body=$("market-rows");body.replaceChildren();
 if(item){
  selectedSymbol=item.symbol;$("symbol-select").value=item.symbol;
  $("selected-symbol").textContent=item.symbol;$("selected-price").textContent=fmt(item.close,item.close<1?6:2);$("selected-regime").textContent=label(item.market_regime);
  $("metric-trend").textContent=label(item.trend_regime);$("metric-strength").textContent=fmt(item.trend_strength,3);$("metric-rsi").textContent=fmt(item.rsi_14);$("metric-atr").textContent=fmt(Number(item.atr_pct)*100,3)+"%";
  $("candle-time").textContent=item.candle_close_time?new Date(item.candle_close_time).toLocaleString("ar"):"—";
  requestAnimationFrame(()=>drawCandles(item.candles));
 }else{
  $("selected-price").textContent="—";$("selected-regime").textContent="لا توجد بيانات";["metric-trend","metric-strength","metric-rsi","metric-atr","candle-time"].forEach(id=>$(id).textContent="—");drawCandles([]);
 }
 rows.forEach(x=>{const tr=document.createElement("tr");[x.symbol,label(x.market_regime),label(x.trend_regime),label(x.volatility_regime),fmt(x.close,x.close<1?6:2),fmt(x.rsi_14)].forEach(value=>{const td=document.createElement("td");td.textContent=value;tr.append(td)});body.append(tr)});
 if(!rows.length){const tr=document.createElement("tr"),td=document.createElement("td");td.colSpan=6;td.textContent="لا توجد نتائج صالحة لهذا الفاصل الزمني.";tr.append(td);body.append(tr)}
}
function renderAll(){renderSymbols();renderMarket()}
async function loadSnapshot(){
 const refresh=$("refresh");refresh.disabled=true;$("market-status").textContent="جاري تحديث البيانات";
 try{
  const response=await fetch(SNAPSHOT_URL+"?v="+Date.now(),{cache:"no-store"});if(!response.ok)throw new Error("HTTP "+response.status);
  const data=await response.json();if(data.project!=="RL-k6"||!Array.isArray(data.results))throw new Error("صيغة ملف بيانات السوق غير صحيحة");
  if(data.live_orders!==false)throw new Error("فشل شرط أمان التداول الحقيقي");
  snapshot=data;renderNews(data.news);
  $("stat-symbols").textContent=data.total_symbols??"—";$("stat-frames").textContent=(data.timeframes||[]).length||"—";$("stat-results").textContent=(data.successful_results??"—")+" / "+(data.total_results??"—");
  $("updated-at").textContent="آخر تشغيل: "+(data.generated_at?new Date(data.generated_at).toLocaleString("ar"):"غير معروف");
  $("market-status").textContent=data.status==="ok"?"البيانات جاهزة":"بيانات جزئية";
  $("data-summary").textContent="تم إنشاء "+(data.successful_results??0)+" نتيجة من "+(data.total_results??0)+" عبر "+(data.total_symbols??0)+" أزواج و"+(data.timeframes||[]).length+" فواصل. المصدر: بيانات Binance العامة.";
  $("reports-content").textContent=$("data-summary").textContent;$("data-health").textContent=data.status==="ok"?"اكتمل التحديث":"تحديث جزئي";
  renderAll();
 }catch(error){
  $("market-status").textContent="تعذر تحميل البيانات";$("data-health").textContent="غير متاح";$("data-summary").textContent="تعذر قراءة ملف بيانات السوق: "+error.message;
  $("reports-content").textContent=$("data-summary").textContent;$("coin-list").textContent="لا توجد بيانات متاحة.";
  const tr=document.createElement("tr"),td=document.createElement("td");td.colSpan=6;td.textContent="تعذر تحميل البيانات الفعلية.";tr.append(td);$("market-rows").replaceChildren(tr);
 }finally{refresh.disabled=false}
}
function setDrawer(open){
 const drawer=$("side-drawer"),backdrop=$("drawer-backdrop"),toggle=$("menu-toggle");
 drawer.classList.toggle("open",open);backdrop.hidden=!open;toggle.setAttribute("aria-expanded",String(open));toggle.setAttribute("aria-label",open?"إغلاق القائمة":"فتح القائمة");
 if(open)$("drawer-close").focus();else toggle.focus();
}
$("menu-toggle").addEventListener("click",()=>setDrawer(!$("side-drawer").classList.contains("open")));
$("drawer-close").addEventListener("click",()=>setDrawer(false));
$("drawer-backdrop").addEventListener("click",()=>setDrawer(false));
document.addEventListener("keydown",event=>{if(event.key==="Escape"&&$("side-drawer").classList.contains("open"))setDrawer(false)});
document.querySelectorAll(".nav-link").forEach(link=>link.addEventListener("click",()=>{document.querySelectorAll(".nav-link").forEach(x=>x.classList.remove("active"));link.classList.add("active");setDrawer(false)}));
$("symbol-select").addEventListener("change",event=>{selectedSymbol=event.target.value;renderMarket()});
$("timeframe").addEventListener("change",event=>{selectedTimeframe=event.target.value;renderAll()});
$("refresh").addEventListener("click",loadSnapshot);
let resizeQueued=false;window.addEventListener("resize",()=>{if(resizeQueued)return;resizeQueued=true;requestAnimationFrame(()=>{resizeQueued=false;const item=currentRows().find(x=>x.symbol===selectedSymbol);drawCandles(item?.candles||[])})});
loadSnapshot();