const links = document.querySelectorAll(".nav-link");

links.forEach((link) => {
    link.addEventListener("click", () => {
        links.forEach((item) => item.classList.remove("active"));
        link.classList.add("active");
    });
});

const timeframeSelect = document.getElementById("market-timeframe");
const refreshButton = document.getElementById("market-refresh");
const marketBody = document.getElementById("market-table-body");
const marketMessage = document.getElementById("market-message");
const marketStatus = document.getElementById("market-status");
const marketUpdated = document.getElementById("market-updated");

function formatNumber(value, digits = 2) {
    const number = Number(value);
    if (!Number.isFinite(number)) return "—";

    return number.toLocaleString("en-US", {
        minimumFractionDigits: digits,
        maximumFractionDigits: digits
    });
}

function marketLabel(value) {
    const labels = {
        UPTREND: "اتجاه صاعد",
        DOWNTREND: "اتجاه هابط",
        RANGE: "عرضي",
        HIGH_VOLATILITY: "تقلب مرتفع",
        LOW_VOLATILITY: "تقلب منخفض",
        NORMAL: "طبيعي",
        HIGH: "مرتفع",
        LOW: "منخفض"
    };

    return labels[value] || value || "غير محدد";
}

function marketClass(value) {
    if (value === "UPTREND") return "up";
    if (value === "DOWNTREND") return "down";
    if (value === "RANGE") return "range";
    if (value === "HIGH" || value === "HIGH_VOLATILITY") return "high";
    return "";
}

function makeCell(content) {
    const td = document.createElement("td");
    td.textContent = content;
    return td;
}

function makeBadge(value) {
    const span = document.createElement("span");
    span.className = `market-badge ${marketClass(value)}`;
    span.textContent = marketLabel(value);
    return span;
}

function renderMarket(results) {
    marketBody.replaceChildren();

    results.forEach((item) => {
        const row = document.createElement("tr");

        if (!("market_regime" in item)) {
            row.append(
                makeCell(item.symbol || "—"),
                makeCell("تعذر التحليل"),
                makeCell("—"),
                makeCell("—"),
                makeCell("—"),
                makeCell("—")
            );
            marketBody.appendChild(row);
            return;
        }

        row.appendChild(makeCell(item.symbol));

        const regimeCell = document.createElement("td");
        regimeCell.appendChild(makeBadge(item.market_regime));
        row.appendChild(regimeCell);

        const volatilityCell = document.createElement("td");
        volatilityCell.appendChild(makeBadge(item.volatility_regime));
        row.appendChild(volatilityCell);

        row.appendChild(makeCell(formatNumber(item.close, 6)));
        row.appendChild(makeCell(formatNumber(item.trend_strength, 3)));
        row.appendChild(makeCell(formatNumber(item.rsi_14, 2)));

        marketBody.appendChild(row);
    });
}

async function loadMarket() {
    if (!timeframeSelect || !refreshButton || !marketBody) return;

    const timeframe = timeframeSelect.value;

    refreshButton.disabled = true;
    marketStatus.textContent = "جاري التحديث";
    marketMessage.textContent = "جارٍ قراءة البيانات وتشغيل محرك السوق...";
    marketUpdated.textContent = "";

    try {
        const response = await fetch(
            `/api/market?timeframe=${encodeURIComponent(timeframe)}`,
            { cache: "no-store" }
        );

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.message || `HTTP ${response.status}`);
        }

        renderMarket(data.results || []);

        const successful = Number(data.successful_symbols || 0);
        const total = Number(data.total_symbols || 0);

        marketStatus.textContent =
            data.status === "ok" ? "البيانات جاهزة" : "بيانات جزئية";

        marketMessage.textContent =
            `تم تحليل ${successful} من أصل ${total} عملات — المصدر: التخزين المحلي`;

        marketUpdated.textContent =
            `آخر تحديث: ${new Date(data.generated_at).toLocaleString("ar")}`;

    } catch (error) {
        marketStatus.textContent = "تعذر التحديث";
        marketMessage.textContent = `حدث خطأ أثناء تحميل السوق: ${error.message}`;

        marketBody.replaceChildren();
        const row = document.createElement("tr");
        const cell = makeCell("لا تتوفر بيانات للعرض حالياً");
        cell.colSpan = 6;
        row.appendChild(cell);
        marketBody.appendChild(row);

    } finally {
        refreshButton.disabled = false;
    }
}

if (refreshButton) {
    refreshButton.addEventListener("click", loadMarket);
}

if (timeframeSelect) {
    timeframeSelect.addEventListener("change", loadMarket);
}

loadMarket();
