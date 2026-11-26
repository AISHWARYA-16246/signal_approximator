
const $ = id => document.getElementById(id);

const fmt = v => {
    const n = Number(v);

    if (!Number.isFinite(n)) return "—";
    if (Math.abs(n) < 1e-9) return "0";

    return n.toPrecision(5);
};


/* =========================================
   API HELPER
   ========================================= */

async function api(url, body) {
    const options = body
        ? {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify(body)
        }
        : undefined;

    const response = await fetch(url, options);

    let data;

    try {
        data = await response.json();
    } catch {
        throw new Error("The server returned an invalid response.");
    }

    if (!response.ok) {
        throw new Error(data.error || "Request failed");
    }

    return data;
}


/* =========================================
   SIGNAL LOADER
   ========================================= */

async function loadSignals(sel, pick) {
    const list = await api("/api/signals");

    sel.innerHTML = "";

    list.forEach(signal => {
        const option = document.createElement("option");

        option.value = signal.signal_id;
        option.textContent = signal.signal_name;

        sel.appendChild(option);
    });

    const saved = pick || localStorage.getItem("sid");

    if (saved && list.some(signal => signal.signal_id == saved)) {
        sel.value = saved;
    }

    // Save signal selection without replacing
    // the page's own change event handler.
    if (!sel.dataset.storageListenerAdded) {
        sel.addEventListener("change", () => {
            localStorage.setItem("sid", sel.value);
        });

        sel.dataset.storageListenerAdded = "true";
    }
}


/* =========================================
   PLOT HELPER
   ========================================= */

function plot(id, traces, title, layout = {}) {
    const colors = [
        "#27D7F2",
        "#A995FF",
        "#E56BC4",
        "#42D6A0"
    ];

    const styledTraces = traces.map((trace, i) => ({
        mode: "lines",
        ...trace,
        line: {
            color: colors[i % colors.length],
            width: 3,
            ...(trace.line || {})
        }
    }));

    Plotly.newPlot(
        id,
        styledTraces,
        {
            title: {
                text: title,
                font: {
                    color: "#F5F6FF",
                    size: 18
                }
            },

            paper_bgcolor: "#151B31",
            plot_bgcolor: "#151B31",

            font: {
                color: "#B7C0DA",
                family: "Inter, sans-serif"
            },

            margin: {
                t: 55,
                r: 25,
                b: 55,
                l: 60
            },

            showlegend: traces.length > 1,

            legend: {
                orientation: "h",
                x: 0,
                y: 1.12,
                font: {
                    color: "#B7C0DA",
                    size: 12
                }
            },

            hovermode: "x unified",

            xaxis: {
                title: "x",
                gridcolor: "rgba(155,170,220,.12)",
                zerolinecolor: "rgba(155,170,220,.3)",
                linecolor: "rgba(155,170,220,.25)",
                tickfont: {
                    color: "#B7C0DA",
                    size: 11
                }
            },

            yaxis: {
                title: "Amplitude",
                gridcolor: "rgba(155,170,220,.12)",
                zerolinecolor: "rgba(155,170,220,.3)",
                linecolor: "rgba(155,170,220,.25)",
                tickfont: {
                    color: "#B7C0DA",
                    size: 11
                }
            },

            ...layout
        },
        {
            responsive: true,
            displaylogo: false
        }
    );
}


/* =========================================
   SAFE HTML TABLE HELPER
   ========================================= */

function escapeHTML(value) {
    return String(value ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
}

function table(head, rows) {
    const headers = head
        .map(value => `<th>${escapeHTML(value)}</th>`)
        .join("");

    const body = rows.map(row => {
        const cells = row
            .map(value => `<td>${escapeHTML(value)}</td>`)
            .join("");

        return `<tr>${cells}</tr>`;
    }).join("");

    return `
        <div class="wrap">
            <table>
                <thead>
                    <tr>${headers}</tr>
                </thead>
                <tbody>
                    ${body}
                </tbody>
            </table>
        </div>
    `;
}


/* =========================================
   STATUS HELPER
   ========================================= */

const status = ok =>
    ok
        ? '<span class="ok">Orthogonal</span>'
        : '<span class="bad">Not orthogonal</span>';


/* =========================================
   ASYNC ERROR HANDLER
   ========================================= */

function wrapAsync(fn) {
    return async (...args) => {
        try {
            $("msg").textContent = "";
            await fn(...args);
        } catch (error) {
            $("msg").textContent =
                error.message || "Something went wrong.";
        }
    };
}


/* =========================================
   SIGNALLAB GLOBAL SEARCH
   ========================================= */

document.addEventListener("DOMContentLoaded", () => {
    const search = document.getElementById("globalSearch");

    if (!search) return;

    const pages = [
        {
            name: "Home",
            keywords: ["home", "dashboard", "main"],
            url: "/"
        },
        {
            name: "Signal Generator",
            keywords: [
                "signal",
                "generator",
                "square",
                "sawtooth",
                "csv",
                "wave"
            ],
            url: "/generator"
        },
        {
            name: "Approximation Lab",
            keywords: [
                "approximation",
                "fourier",
                "legendre",
                "reconstruction",
                "basis",
                "terms"
            ],
            url: "/lab"
        },
        {
            name: "Error Analysis",
            keywords: [
                "error",
                "rmse",
                "accuracy",
                "comparison"
            ],
            url: "/error"
        },
        {
            name: "Orthogonality",
            keywords: [
                "orthogonality",
                "inner product",
                "gram",
                "schmidt",
                "polynomial"
            ],
            url: "/orthogonality"
        },
        {
            name: "Theory",
            keywords: [
                "theory",
                "mathematics",
                "formula",
                "projection",
                "vector space"
            ],
            url: "/theory"
        }
    ];

    function searchPage() {
        const query = search.value.trim().toLowerCase();

        if (!query) return;

        const match = pages.find(page =>
            page.name.toLowerCase().includes(query) ||
            page.keywords.some(keyword =>
                keyword.includes(query)
            )
        );

        if (match) {
            window.location.href = match.url;
        } else {
            search.setCustomValidity(
                "No matching SignalLab page found. " +
                "Try signal, Fourier, error or theory."
            );

            search.reportValidity();
        }
    }

    search.addEventListener("keydown", event => {
        if (event.key === "Enter") {
            event.preventDefault();
            searchPage();
        }
    });

    search.addEventListener("input", () => {
        search.setCustomValidity("");
    });
});
