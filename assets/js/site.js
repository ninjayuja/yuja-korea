/* Yuja's Korea — small progressive enhancements.
   The site works without this file: the menu opens natively with <details>,
   every guide is listed by default, and the Korean text can be selected and
   copied by hand. This only adds the copy feedback and the duration/style
   filters, plus closing the menu on an outside click or Escape. */
(function () {
  "use strict";

  /* ------------------------------------------------------------- menu */
  var drawer = document.querySelector(".menu-drawer");
  if (drawer) {
    var toggle = drawer.querySelector("summary");
    document.addEventListener("click", function (event) {
      if (drawer.open && !drawer.contains(event.target)) {
        drawer.open = false;
      }
    });
    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && drawer.open) {
        drawer.open = false;
        if (toggle) toggle.focus();
      }
    });
    drawer.addEventListener("click", function (event) {
      if (event.target.closest("a")) {
        drawer.open = false;
      }
    });
  }

  /* ------------------------------------------------------------- copy */
  var status = document.querySelector("[data-copy-status]");

  function announce(message) {
    if (status && message) {
      status.textContent = message;
    }
  }

  function fallbackCopy(text) {
    var area = document.createElement("textarea");
    area.value = text;
    area.setAttribute("readonly", "");
    area.style.position = "fixed";
    area.style.top = "-1000px";
    document.body.appendChild(area);
    area.select();
    var ok = false;
    try {
      ok = document.execCommand("copy");
    } catch (err) {
      ok = false;
    }
    document.body.removeChild(area);
    return ok;
  }

  function selectText(element) {
    if (!element) {
      return;
    }
    var range = document.createRange();
    range.selectNodeContents(element);
    var selection = window.getSelection();
    if (!selection) {
      return;
    }
    selection.removeAllRanges();
    selection.addRange(range);
  }

  document.addEventListener("click", function (event) {
    var button = event.target.closest("[data-copy]");
    if (!button) {
      return;
    }
    var text = button.getAttribute("data-copy") || "";
    var label = button.querySelector("[data-copy-label]") || button;
    if (!button.dataset.originalLabel) {
      button.dataset.originalLabel = label.textContent;
    }

    function done() {
      button.classList.add("is-copied");
      label.textContent = button.dataset.copied || "Copied";
      announce(button.dataset.copied || "Copied");
      window.setTimeout(function () {
        button.classList.remove("is-copied");
        label.textContent = button.dataset.originalLabel;
      }, 2200);
    }

    function manual() {
      selectText(document.getElementById(button.getAttribute("aria-describedby") || ""));
      announce(button.dataset.failed || "");
    }

    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(text).then(done, function () {
        if (fallbackCopy(text)) {
          done();
        } else {
          manual();
        }
      });
    } else if (fallbackCopy(text)) {
      done();
    } else {
      manual();
    }
  });

  /* ---------------------------------------------------------- filters */
  var panel = document.querySelector("[data-filter]");
  var grid = document.querySelector("[data-filter-grid]");
  if (panel && grid) {
    var cards = Array.prototype.slice.call(grid.querySelectorAll("[data-card]"));
    var counter = panel.querySelector("[data-filter-count]");
    var empty = document.querySelector("[data-filter-empty]");
    var state = { duration: "", style: "" };

    function apply() {
      var shown = 0;
      cards.forEach(function (card) {
        var visible = Object.keys(state).every(function (key) {
          var value = state[key];
          if (!value) {
            return true;
          }
          var list = (card.getAttribute("data-" + key + "s") || "").split(/\s+/);
          return list.indexOf(value) !== -1;
        });
        card.hidden = !visible;
        if (visible) {
          shown += 1;
        }
      });
      if (counter) {
        var template = counter.getAttribute(shown === 1 ? "data-template-one" : "data-template");
        if (!template) {
          template = counter.getAttribute("data-template") || "{n}";
        }
        counter.textContent = template.replace("{n}", String(shown));
      }
      if (empty) {
        empty.hidden = shown !== 0;
      }
    }

    function sync(key) {
      panel.querySelectorAll('[data-filter-key="' + key + '"]').forEach(function (chip) {
        var on = chip.getAttribute("data-filter-value") === state[key];
        chip.classList.toggle("is-on", on);
        chip.setAttribute("aria-pressed", on ? "true" : "false");
      });
    }

    panel.addEventListener("click", function (event) {
      var chip = event.target.closest("[data-filter-key]");
      if (chip) {
        var key = chip.getAttribute("data-filter-key");
        var value = chip.getAttribute("data-filter-value") || "";
        state[key] = state[key] === value ? "" : value;
        sync(key);
        apply();
        return;
      }
      if (event.target.closest("[data-filter-reset]")) {
        state = { duration: "", style: "" };
        sync("duration");
        sync("style");
        apply();
      }
    });

    apply();
  }
})();
