/* ==========================================================================
   SunoCampus - client-side form validation
   --------------------------------------------------------------------------
   IMPORTANT: this is a convenience, not a security control. Anyone can disable
   JavaScript, so the real validation is the one in the Django forms. What this
   file buys us is instant feedback: the user learns the title is too short
   while typing, instead of after a round trip to the server.
   ========================================================================== */

(function () {
  "use strict";

  /* Rules keyed by the input's `name` attribute. */
  const RULES = {
    title: {
      min: 8,
      message: "Please write a title of at least 8 characters."
    },
    description: {
      min: 20,
      message: "Please describe the problem in at least 20 characters."
    },
    location: {
      min: 3,
      message: "Please give a more specific location."
    },
    username: {
      min: 3,
      pattern: /^[\w.@+-]+$/,
      message: "3+ characters: letters, digits and @ . + - _ only."
    },
    email: {
      pattern: /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/,
      message: "Please enter a valid email address."
    },
    phone: {
      optional: true,
      pattern: /^[0-9+\-\s]{7,15}$/,
      message: "Enter a valid phone number (7-15 digits)."
    },
    roll_number: {
      min: 3,
      message: "Please enter your roll number."
    },
    password1: {
      min: 8,
      message: "Password must be at least 8 characters."
    }
  };

  function setState(input, valid, message) {
    input.classList.remove("is-valid", "is-invalid");
    input.classList.add(valid ? "is-valid" : "is-invalid");

    let feedback = input.parentNode.querySelector(".invalid-feedback.js-feedback");
    if (!feedback) {
      feedback = document.createElement("div");
      feedback.className = "invalid-feedback js-feedback";
      input.parentNode.appendChild(feedback);
    }
    feedback.textContent = valid ? "" : message;
  }

  function clearState(input) {
    input.classList.remove("is-valid", "is-invalid");
  }

  function validateField(input) {
    const rule = RULES[input.name];
    const value = (input.value || "").trim();

    // A field with no rule is still checked for `required`.
    if (!rule) {
      if (input.required && !value) {
        setState(input, false, "This field is required.");
        return false;
      }
      if (value) setState(input, true, "");
      else clearState(input);
      return true;
    }

    if (!value) {
      if (rule.optional || !input.required) {
        clearState(input);
        return true;
      }
      setState(input, false, "This field is required.");
      return false;
    }

    if (rule.min && value.length < rule.min) {
      setState(input, false, rule.message);
      return false;
    }
    if (rule.pattern && !rule.pattern.test(value)) {
      setState(input, false, rule.message);
      return false;
    }

    setState(input, true, "");
    return true;
  }

  /* Password confirmation is a special case: it depends on another field. */
  function validatePasswordMatch(form) {
    const p1 = form.querySelector('[name="password1"]');
    const p2 = form.querySelector('[name="password2"]');
    if (!p1 || !p2 || !p2.value) return true;

    if (p1.value !== p2.value) {
      setState(p2, false, "The two passwords do not match.");
      return false;
    }
    setState(p2, true, "");
    return true;
  }

  /* Live character counter for textareas that declare data-counter. */
  function initCounters(form) {
    form.querySelectorAll("[data-counter]").forEach(function (field) {
      const counter = document.createElement("div");
      counter.className = "form-text text-end";
      field.parentNode.appendChild(counter);

      const min = parseInt(field.dataset.counter, 10) || 0;
      function update() {
        const length = field.value.trim().length;
        counter.textContent =
          length + (min ? " / " + min + " characters minimum" : " characters");
        counter.classList.toggle("text-danger", min > 0 && length < min);
      }
      field.addEventListener("input", update);
      update();
    });
  }

  function initForm(form) {
    const fields = form.querySelectorAll("input, textarea, select");

    fields.forEach(function (input) {
      if (input.type === "hidden" || input.type === "submit") return;
      // Validate when the user leaves the field...
      input.addEventListener("blur", function () { validateField(input); });
      // ...and re-validate while typing, but only once it is already marked bad,
      // so we do not shout at someone halfway through their first word.
      input.addEventListener("input", function () {
        if (input.classList.contains("is-invalid")) validateField(input);
      });
    });

    const p2 = form.querySelector('[name="password2"]');
    if (p2) p2.addEventListener("blur", function () { validatePasswordMatch(form); });

    initCounters(form);

    form.addEventListener("submit", function (event) {
      let valid = true;
      fields.forEach(function (input) {
        if (input.type === "hidden" || input.type === "submit") return;
        if (!validateField(input)) valid = false;
      });
      if (!validatePasswordMatch(form)) valid = false;

      if (!valid) {
        event.preventDefault();
        const firstBad = form.querySelector(".is-invalid");
        if (firstBad) {
          firstBad.focus();
          firstBad.scrollIntoView({ behavior: "smooth", block: "center" });
        }
        return;
      }

      // Block double submission - a slow network is not a reason to file the
      // same complaint twice.
      const button = form.querySelector('button[type="submit"]');
      if (button) {
        button.disabled = true;
        button.dataset.original = button.innerHTML;
        button.innerHTML =
          '<span class="spinner-border spinner-border-sm me-2"></span>Please wait...';
        // If the browser restores the page from cache, re-enable the button.
        setTimeout(function () {
          button.disabled = false;
          button.innerHTML = button.dataset.original;
        }, 12000);
      }
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll("form[data-validate]").forEach(initForm);
  });
})();
