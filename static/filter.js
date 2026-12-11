(function () {
    "use strict";

    function normalize(str) {
        return (str || "")
            .toString()
            .toLowerCase()
            .normalize("NFD")
            .replace(/[\u0300-\u036f]/g, "")
            .trim();
    }

    function initFilters(containerId) {
        const container = document.getElementById(containerId);
        if (!container) return;

        const form = container.querySelector("form");
        const filters = container.querySelectorAll("[data-filter]");
        const counterSelector = container.dataset.counter;
        const counter = counterSelector ? document.querySelector(counterSelector) : null;

        const table = container.closest(".card")?.parentElement?.querySelector("table");
        if (!table) return;

        const tbody = table.querySelector("tbody");
        if (!tbody) return;

        const rows = Array.from(tbody.children).filter(function (tr) {
            return tr.tagName === "TR" && tr.querySelector("td");
        });

        function applyFilters() {
            let visibleCount = 0;
            rows.forEach(function (row) {
                let visible = true;
                filters.forEach(function (filter) {
                    const key = filter.dataset.filter;
                    const value = normalize(filter.value);
                    if (!value) return;
                    const rowValue = normalize(row.dataset[key] || "");
                    if (!rowValue.includes(value)) {
                        visible = false;
                    }
                });
                row.style.display = visible ? "" : "none";
                if (visible) visibleCount++;
            });
            if (counter) {
                counter.textContent = visibleCount.toString();
            }
        }

        filters.forEach(function (filter) {
            filter.addEventListener("input", applyFilters);
            filter.addEventListener("change", applyFilters);
        });

        const resetButton = container.querySelector("[data-filter-reset]");
        if (resetButton) {
            resetButton.addEventListener("click", function () {
                filters.forEach(function (filter) {
                    filter.value = "";
                });
                applyFilters();
            });
        }

        if (form) {
            form.addEventListener("submit", function (e) {
                e.preventDefault();
            });
        }

        applyFilters();
    }

    window.initFilters = initFilters;
})();
