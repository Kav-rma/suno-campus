/* ==========================================================================
   SunoCampus - dashboard live statistics
   --------------------------------------------------------------------------
   The tiles on every dashboard are rendered once by Django. After that this
   script keeps them current by calling /dashboard/api/stats/ every 30 seconds
   and rewriting the numbers in place - no page reload, no lost scroll
   position. This is the clearest demonstration of AJAX + JSON in the project.
   ========================================================================== */

(function () {
  "use strict";

  /* Count from the old value up to the new one, so a change is noticeable. */
  function animateTo(element, target) {
    const start = parseInt(element.textContent, 10) || 0;
    if (start === target) return;

    const steps = 12;
    const increment = (target - start) / steps;
    let current = start;
    let step = 0;

    const timer = setInterval(function () {
      step += 1;
      current += increment;
      element.textContent = step >= steps ? target : Math.round(current);
      if (step >= steps) clearInterval(timer);
    }, 35);
  }

  function refreshStats() {
    if (typeof STATS_URL === "undefined") return;

    SunoCampus.getJSON(STATS_URL)
      .then(function (data) {
        // Every tile carries data-stat="open" (etc); we simply look up the
        // matching key in the JSON the server sent.
        document.querySelectorAll("[data-stat]").forEach(function (element) {
          const key = element.dataset.stat;
          if (typeof data[key] === "number") animateTo(element, data[key]);
        });

        drawChart(data.chart);

        const stamp = document.getElementById("statsUpdatedAt");
        if (stamp) stamp.textContent = data.generated_at;
      })
      .catch(function () {
        /* A failed refresh leaves the last known numbers on screen. */
      });
  }

  /* -------------------------------------------------------------------
     A small bar chart drawn with plain DOM elements.
     No charting library is needed for five bars, and avoiding one keeps the
     project's dependency list honest.
  ------------------------------------------------------------------- */
  function drawChart(rows) {
    const holder = document.getElementById("statusChart");
    if (!holder || !rows) return;

    const max = Math.max.apply(null, rows.map(function (r) { return r.value; })) || 1;

    holder.innerHTML = rows
      .map(function (row) {
        const percent = Math.round((row.value / max) * 100);
        return (
          '<div class="mb-3">' +
          '<div class="d-flex justify-content-between small mb-1">' +
          "<span>" + SunoCampus.escapeHtml(row.label) + "</span>" +
          '<span class="fw-semibold">' + row.value + "</span>" +
          "</div>" +
          '<div class="progress" style="height:8px">' +
          '<div class="progress-bar bg-' + row.colour + '" style="width:' + percent + '%"></div>' +
          "</div></div>"
        );
      })
      .join("");
  }

  document.addEventListener("DOMContentLoaded", function () {
    refreshStats();
    setInterval(refreshStats, 30000);

    const button = document.getElementById("refreshStats");
    if (button) {
      button.addEventListener("click", function () {
        button.classList.add("disabled");
        refreshStats();
        setTimeout(function () { button.classList.remove("disabled"); }, 800);
      });
    }
  });
})();
