/* ==========================================================================
   SunoCampus - AJAX behaviour for the complaint pages
   --------------------------------------------------------------------------
   This file is where the syllabus topics AJAX + JSON actually earn their place:

     * live filtering of a complaint list without reloading the page
     * an admin assigning a complaint straight from the list
     * staff changing a status from the list
     * a student's detail page noticing a status change on its own

   Flow in every case:
       JS event -> fetch() -> Django view -> database -> JsonResponse
                -> JS receives JSON -> JS rewrites part of the DOM
   ========================================================================== */

(function () {
  "use strict";

  /* -------------------------------------------------------------------
     Live filtering of a complaint list
     -------------------------------------------------------------------
     Instead of submitting the filter form (full page reload) we send the
     filter values to /complaints/api/list/ and redraw only the table body.
     `debounce` stops us firing a request on every single keystroke.
  ------------------------------------------------------------------- */

  function debounce(fn, delay) {
    let timer = null;
    return function () {
      const args = arguments;
      clearTimeout(timer);
      timer = setTimeout(function () { fn.apply(null, args); }, delay);
    };
  }

  function rowHtml(c, scope) {
    const esc = SunoCampus.escapeHtml;
    let extra = "";
    if (scope === "admin") {
      extra =
        "<td>" + esc(c.student) + "</td>" +
        "<td>" + (c.assigned_to ? esc(c.assigned_to) :
          '<span class="text-muted fst-italic">Unassigned</span>') + "</td>";
    } else if (scope === "staff") {
      extra = "<td>" + esc(c.student) + "</td>";
    } else {
      extra = "<td>" + (c.assigned_to ? esc(c.assigned_to) :
        '<span class="text-muted fst-italic">Not yet assigned</span>') + "</td>";
    }

    return (
      "<tr>" +
      '<td><a class="sc-ref text-decoration-none" href="' + c.url + '">' +
        esc(c.reference) + "</a></td>" +
      "<td><a class='text-decoration-none text-dark fw-semibold' href='" + c.url + "'>" +
        esc(c.title) + "</a>" +
        "<div class='text-muted' style='font-size:.78rem'>" +
        '<i class="bi bi-geo-alt me-1"></i>' + esc(c.location) + "</div></td>" +
      "<td>" + esc(c.category) + "</td>" +
      '<td><span class="badge sc-badge text-bg-' + c.status_colour + '">' +
        esc(c.status_label) + "</span></td>" +
      '<td><span class="badge sc-badge text-bg-' + c.priority_colour + '">' +
        esc(c.priority_label) + "</span></td>" +
      extra +
      '<td class="text-muted small text-nowrap">' + esc(c.created_at) + "</td>" +
      "</tr>"
    );
  }

  function initLiveFilter() {
    const form = document.getElementById("filterForm");
    const tbody = document.getElementById("complaintRows");
    if (!form || !tbody) return;

    const scope = tbody.dataset.scope || "student";
    const counter = document.getElementById("resultCount");
    const pagination = document.getElementById("paginationBlock");
    const table = tbody.closest("table");
    const columns = table ? table.querySelectorAll("thead th").length : 7;

    function run() {
      const params = new URLSearchParams(new FormData(form)).toString();
      tbody.classList.add("sc-updating");

      SunoCampus.getJSON(API_URLS.list + "?" + params)
        .then(function (data) {
          if (!data.results.length) {
            tbody.innerHTML =
              '<tr><td colspan="' + columns + '">' +
              '<div class="sc-empty"><i class="bi bi-inbox"></i>' +
              "No complaints match these filters.</div></td></tr>";
          } else {
            tbody.innerHTML = data.results
              .map(function (c) { return rowHtml(c, scope); })
              .join("");
          }
          if (counter) counter.textContent = data.count;
          // Server-side pagination cannot apply to an AJAX-filtered result set,
          // so we hide it while a filter is active.
          if (pagination) pagination.classList.add("d-none");
        })
        .catch(function () {
          SunoCampus.toast("Could not load complaints. Please refresh.", "danger");
        })
        .finally(function () {
          tbody.classList.remove("sc-updating");
        });
    }

    const debounced = debounce(run, 350);

    form.addEventListener("submit", function (event) {
      event.preventDefault();   // never reload; we handle it here
      run();
    });

    form.querySelectorAll("input[type=text], input[type=search]").forEach(function (input) {
      input.addEventListener("input", debounced);
    });
    form.querySelectorAll("select").forEach(function (select) {
      select.addEventListener("change", run);
    });

    const reset = document.getElementById("filterReset");
    if (reset) {
      reset.addEventListener("click", function () {
        form.reset();
        window.location.href = window.location.pathname;
      });
    }
  }

  /* -------------------------------------------------------------------
     Admin: assign a complaint from a dropdown (no page reload)
  ------------------------------------------------------------------- */

  function initAssign() {
    document.querySelectorAll("[data-assign-url]").forEach(function (select) {
      select.addEventListener("change", function () {
        const staffId = select.value;
        if (!staffId) return;

        select.disabled = true;
        SunoCampus.postJSON(select.dataset.assignUrl, { staff_id: staffId })
          .then(function (data) {
            SunoCampus.toast(data.message, "success");
            // Refresh so the timeline and the status badge stay truthful.
            setTimeout(function () { window.location.reload(); }, 700);
          })
          .catch(function (err) {
            SunoCampus.toast(err.message, "danger");
            select.disabled = false;
            select.value = "";
          });
      });
    });
  }

  /* -------------------------------------------------------------------
     Admin: change priority in place
  ------------------------------------------------------------------- */

  function initPriority() {
    document.querySelectorAll("[data-priority-url]").forEach(function (select) {
      const original = select.value;
      select.addEventListener("change", function () {
        select.disabled = true;
        SunoCampus.postJSON(select.dataset.priorityUrl, { priority: select.value })
          .then(function (data) {
            SunoCampus.toast(data.message, "success");
            const badge = document.getElementById("priorityBadge");
            if (badge) {
              badge.className = "badge sc-badge text-bg-" + data.priority_colour;
              badge.textContent = data.priority_label;
            }
            select.disabled = false;
          })
          .catch(function (err) {
            SunoCampus.toast(err.message, "danger");
            select.value = original;
            select.disabled = false;
          });
      });
    });
  }

  /* -------------------------------------------------------------------
     Staff: quick status change from the queue page
  ------------------------------------------------------------------- */

  function initQuickStatus() {
    document.querySelectorAll("[data-status-url]").forEach(function (button) {
      button.addEventListener("click", function () {
        const status = button.dataset.status;
        let note = "";

        // Resolving or rejecting demands an explanation, so ask for one.
        if (status === "RESOLVED" || status === "REJECTED") {
          note = window.prompt(
            "Please describe what was done (at least 10 characters):"
          );
          if (note === null) return;              // user cancelled
          if (note.trim().length < 10) {
            SunoCampus.toast("A note of at least 10 characters is required.", "warning");
            return;
          }
        }

        button.disabled = true;
        SunoCampus.postJSON(button.dataset.statusUrl, { status: status, note: note })
          .then(function (data) {
            SunoCampus.toast(data.message, "success");
            setTimeout(function () { window.location.reload(); }, 700);
          })
          .catch(function (err) {
            SunoCampus.toast(err.message, "danger");
            button.disabled = false;
          });
      });
    });
  }

  /* -------------------------------------------------------------------
     Detail page: poll for status changes
     -------------------------------------------------------------------
     A student sitting on the tracking page sees the badge change by itself
     when staff update the complaint elsewhere.
  ------------------------------------------------------------------- */

  function initStatusPoll() {
    const holder = document.getElementById("liveStatus");
    if (!holder || typeof STATUS_URL === "undefined") return;

    let lastHistoryCount = parseInt(holder.dataset.historyCount, 10) || 0;

    setInterval(function () {
      SunoCampus.getJSON(STATUS_URL)
        .then(function (data) {
          const badge = document.getElementById("statusBadge");
          if (badge && badge.textContent.trim() !== data.status_label) {
            badge.className = "badge sc-badge text-bg-" + data.status_colour;
            badge.textContent = data.status_label;
            SunoCampus.toast("This complaint is now " + data.status_label + ".", "info");
          }
          const bar = document.getElementById("progressBar");
          if (bar) {
            bar.style.width = data.progress + "%";
            bar.setAttribute("aria-valuenow", data.progress);
          }
          // A new timeline entry means there is something worth re-reading.
          if (data.history_count > lastHistoryCount) {
            lastHistoryCount = data.history_count;
            const banner = document.getElementById("refreshHint");
            if (banner) banner.classList.remove("d-none");
          }
        })
        .catch(function () { /* silent */ });
    }, 20000);
  }

  document.addEventListener("DOMContentLoaded", function () {
    if (typeof API_URLS !== "undefined") initLiveFilter();
    initAssign();
    initPriority();
    initQuickStatus();
    initStatusPoll();
  });
})();
