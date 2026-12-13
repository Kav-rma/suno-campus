/* ==========================================================================
   SunoCampus - shared client-side JavaScript
   --------------------------------------------------------------------------
   Contains:
     1. A CSRF-aware helper for talking to the Django JSON endpoints.
     2. The notification bell (polls the server, updates the badge).
     3. Small shared UI helpers (toasts, auto-dismissing alerts).
   ========================================================================== */

const SunoCampus = (function () {
  "use strict";

  /* ---------------------------------------------------------------------
     1. CSRF token
     ---------------------------------------------------------------------
     Django rejects any POST that does not carry a valid CSRF token. For a
     normal <form> the {% csrf_token %} tag handles it. For AJAX we must read
     the token from the cookie and send it in the X-CSRFToken header.
     This is what stops another website from making your browser POST to
     SunoCampus using your logged-in session.
  --------------------------------------------------------------------- */

  function getCookie(name) {
    const match = document.cookie.match(
      new RegExp("(^|;\\s*)" + name + "=([^;]*)")
    );
    return match ? decodeURIComponent(match[2]) : null;
  }

  function csrfToken() {
    return (
      getCookie("csrftoken") ||
      (document.querySelector("[name=csrfmiddlewaretoken]") || {}).value ||
      ""
    );
  }

  /* ---------------------------------------------------------------------
     2. Fetch helpers
     ---------------------------------------------------------------------
     getJSON  -> read data from the server (an HTTP GET)
     postJSON -> send data and change something (an HTTP POST)

     Both return a Promise, because the network is asynchronous: JavaScript
     does not freeze while waiting for the reply.
  --------------------------------------------------------------------- */

  async function getJSON(url) {
    const response = await fetch(url, {
      method: "GET",
      headers: { "X-Requested-With": "XMLHttpRequest" },
      credentials: "same-origin"
    });
    if (!response.ok) {
      throw new Error("Request failed with status " + response.status);
    }
    return response.json();
  }

  async function postJSON(url, data) {
    // URLSearchParams encodes the body the same way an HTML form does, so on
    // the Django side request.POST works exactly as usual.
    const body = new URLSearchParams(data || {});
    const response = await fetch(url, {
      method: "POST",
      headers: {
        "X-CSRFToken": csrfToken(),
        "X-Requested-With": "XMLHttpRequest",
        "Content-Type": "application/x-www-form-urlencoded"
      },
      credentials: "same-origin",
      body: body
    });
    let payload = {};
    try {
      payload = await response.json();
    } catch (e) {
      payload = { ok: false, error: "The server returned an unreadable response." };
    }
    if (!response.ok) {
      throw new Error(payload.error || "Request failed.");
    }
    return payload;
  }

  /* ---------------------------------------------------------------------
     3. Toast messages
  --------------------------------------------------------------------- */

  function toast(message, type) {
    type = type || "success";
    let holder = document.getElementById("scToastHolder");
    if (!holder) {
      holder = document.createElement("div");
      holder.id = "scToastHolder";
      holder.className = "toast-container position-fixed top-0 end-0 p-3";
      holder.style.zIndex = "1090";
      document.body.appendChild(holder);
    }

    const el = document.createElement("div");
    el.className = "toast align-items-center text-bg-" + type + " border-0";
    el.setAttribute("role", "alert");
    el.innerHTML =
      '<div class="d-flex">' +
      '<div class="toast-body"></div>' +
      '<button type="button" class="btn-close btn-close-white me-2 m-auto" ' +
      'data-bs-dismiss="toast" aria-label="Close"></button></div>';
    el.querySelector(".toast-body").textContent = message;
    holder.appendChild(el);

    const toastObj = new bootstrap.Toast(el, { delay: 3500 });
    toastObj.show();
    el.addEventListener("hidden.bs.toast", () => el.remove());
  }

  function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text == null ? "" : text;
    return div.innerHTML;
  }

  /* ---------------------------------------------------------------------
     4. Notification bell
     ---------------------------------------------------------------------
     Every 45 seconds we ask the server "anything new?" and redraw the badge.
     This is polling: simple, and good enough here. A production chat app would
     use WebSockets instead, which is outside our syllabus.
  --------------------------------------------------------------------- */

  function initNotifications() {
    const bell = document.getElementById("notifBell");
    const list = document.getElementById("notifList");
    const badge = document.getElementById("notifBadge");
    if (!bell || !list || !badge) return;

    function render(data) {
      badge.textContent = data.unread;
      badge.classList.toggle("d-none", data.unread === 0);

      if (!data.results.length) {
        list.innerHTML =
          '<div class="text-center text-muted small py-4">No notifications yet.</div>';
        return;
      }

      list.innerHTML = data.results
        .map(function (n) {
          const cls = "sc-notif-item" + (n.is_read ? "" : " unread");
          const href = n.url || "#";
          return (
            '<a class="' + cls + '" href="' + href + '" data-id="' + n.id + '">' +
            escapeHtml(n.message) +
            '<div class="text-muted mt-1" style="font-size:.75rem">' +
            escapeHtml(n.when) +
            "</div></a>"
          );
        })
        .join("");
    }

    function refresh() {
      getJSON(NOTIF_URLS.list).then(render).catch(function () {
        /* stay silent: a failed poll must not disturb the user */
      });
    }

    bell.addEventListener("click", refresh);

    const markAll = document.getElementById("markAllRead");
    if (markAll) {
      markAll.addEventListener("click", function (event) {
        event.preventDefault();
        event.stopPropagation();
        postJSON(NOTIF_URLS.read, {})
          .then(refresh)
          .catch(function (err) { toast(err.message, "danger"); });
      });
    }

    // Clicking one notification marks just that one as read before following
    // the link.
    list.addEventListener("click", function (event) {
      const item = event.target.closest(".sc-notif-item");
      if (item && item.dataset.id) {
        postJSON(NOTIF_URLS.read, { id: item.dataset.id }).catch(function () {});
      }
    });

    refresh();
    setInterval(refresh, 45000);
  }

  /* ---------------------------------------------------------------------
     5. Auto-dismiss the Django messages after a few seconds
  --------------------------------------------------------------------- */

  function initAlerts() {
    document.querySelectorAll(".sc-messages .alert").forEach(function (alert) {
      setTimeout(function () {
        if (!alert.parentNode) return;
        bootstrap.Alert.getOrCreateInstance(alert).close();
      }, 6000);
    });
  }

  /* ---------------------------------------------------------------------
     6. Confirmation prompts
     ---------------------------------------------------------------------
     Any form carrying data-confirm="..." asks before submitting. Doing it here
     keeps confirmation text out of inline onsubmit attributes.
  --------------------------------------------------------------------- */

  function initConfirms() {
    document.querySelectorAll("form[data-confirm]").forEach(function (form) {
      form.addEventListener("submit", function (event) {
        if (!window.confirm(form.dataset.confirm)) event.preventDefault();
      });
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    if (typeof NOTIF_URLS !== "undefined") initNotifications();
    initAlerts();
    initConfirms();
  });

  // Everything other scripts are allowed to use.
  return {
    getJSON: getJSON,
    postJSON: postJSON,
    csrfToken: csrfToken,
    toast: toast,
    escapeHtml: escapeHtml
  };
})();
