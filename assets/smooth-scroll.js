/* Astra Community — Mobile Drawer Nav, Accessible Smooth Scroll & Progress Indicator */
(function () {
  "use strict";

  var win = window;
  var doc = document;
  var root = doc.documentElement;
  var prefersReduced = !!(win.matchMedia && win.matchMedia("(prefers-reduced-motion: reduce)").matches);
  var finePointer = !!(win.matchMedia && win.matchMedia("(hover: hover) and (pointer: fine)").matches);

  // Inject minimal progress bar style once
  var style = doc.createElement("style");
  style.textContent =
    ".scroll-progress{position:absolute;left:0;right:0;bottom:-1px;height:2px;pointer-events:none;overflow:hidden}" +
    ".scroll-progress>i{display:block;height:100%;width:100%;background:linear-gradient(90deg,#64748b,#f8fafc);transform:scaleX(0);transform-origin:0 50%;will-change:transform}";
  (doc.head || root).appendChild(style);

  // Attach progress bar to sticky top nav
  var nav = doc.querySelector(".top-nav") || doc.querySelector("header");
  var burger = doc.querySelector("[data-nav-toggle]");
  var fill = null;
  if (nav) {
    var bar = doc.createElement("div");
    bar.className = "scroll-progress";
    bar.setAttribute("aria-hidden", "true");
    fill = doc.createElement("i");
    bar.appendChild(fill);
    nav.appendChild(bar);
  }

  // Mobile navigation drawer controller
  function setNavOpen(open) {
    if (!doc.body) return;
    doc.body.classList.toggle("nav-open", !!open);
    if (burger) {
      burger.setAttribute("aria-expanded", open ? "true" : "false");
    }
  }

  function closeNav() {
    if (doc.body && doc.body.classList.contains("nav-open")) {
      setNavOpen(false);
    }
  }

  if (burger) {
    burger.addEventListener("click", function (e) {
      e.stopPropagation();
      var next = !(doc.body && doc.body.classList.contains("nav-open"));
      setNavOpen(next);
    });
  }

  doc.addEventListener("keydown", function (e) {
    if (e.key === "Escape") {
      closeNav();
    }
  });

  function maxScrollY() {
    return Math.max(0, root.scrollHeight - win.innerHeight);
  }

  function updateProgress() {
    if (!fill) return;
    var max = maxScrollY();
    var p = max > 0 ? Math.min(1, Math.max(0, win.scrollY / max)) : 0;
    fill.style.transform = "scaleX(" + p.toFixed(4) + ")";
  }

  var currentY = win.scrollY || 0;
  var targetY = currentY;
  var wheelRaf = 0;
  var anchorRaf = 0;

  function stopWheel() {
    if (wheelRaf) {
      win.cancelAnimationFrame(wheelRaf);
      wheelRaf = 0;
    }
  }

  function stopAnchor() {
    if (anchorRaf) {
      win.cancelAnimationFrame(anchorRaf);
      anchorRaf = 0;
    }
  }

  function wheelStep() {
    var diff = targetY - currentY;
    if (Math.abs(diff) < 0.45) {
      currentY = targetY;
      win.scrollTo(0, Math.round(currentY));
      updateProgress();
      wheelRaf = 0;
      return;
    }
    currentY += diff * 0.14;
    win.scrollTo(0, currentY);
    updateProgress();
    wheelRaf = win.requestAnimationFrame(wheelStep);
  }

  function hasInnerScroll(el, deltaY) {
    var cur = el;
    while (cur && cur !== doc.body && cur !== root) {
      if (cur.tagName === "TEXTAREA" || cur.tagName === "SELECT") return true;
      var cs = win.getComputedStyle ? win.getComputedStyle(cur) : null;
      if (cs && (cs.overflowY === "auto" || cs.overflowY === "scroll") && cur.scrollHeight > cur.clientHeight + 1) {
        var atTop = cur.scrollTop <= 0 && deltaY < 0;
        var atBottom = cur.scrollTop + cur.clientHeight >= cur.scrollHeight - 1 && deltaY > 0;
        if (!atTop && !atBottom) return true;
      }
      cur = cur.parentElement;
    }
    return false;
  }

  if (finePointer && !prefersReduced) {
    win.addEventListener(
      "wheel",
      function (e) {
        if (e.ctrlKey || e.metaKey || e.shiftKey || e.defaultPrevented) return;
        if (hasInnerScroll(e.target, e.deltaY)) return;

        stopAnchor();
        var max = maxScrollY();
        if (max <= 0) return;

        e.preventDefault();
        if (!wheelRaf) {
          currentY = win.scrollY || 0;
          targetY = currentY;
        }
        var delta = e.deltaY;
        if (e.deltaMode === 1) delta *= 32;
        else if (e.deltaMode === 2) delta *= win.innerHeight;

        targetY = Math.max(0, Math.min(max, targetY + delta));
        if (!wheelRaf) {
          wheelRaf = win.requestAnimationFrame(wheelStep);
        }
      },
      { passive: false }
    );
  }

  // Smooth eased scrolling for in-page anchor links
  function smoothScrollToY(destY, hash) {
    var clamped = Math.max(0, Math.min(maxScrollY(), destY));
    if (prefersReduced) {
      win.scrollTo(0, clamped);
      if (hash && win.history && win.history.pushState) {
        win.history.pushState(null, "", hash);
      }
      updateProgress();
      return;
    }

    stopWheel();
    stopAnchor();
    var startY = win.scrollY || 0;
    var distance = clamped - startY;
    var duration = Math.min(700, Math.max(320, Math.abs(distance) * 0.45));
    var startTime = null;

    function tick(now) {
      if (startTime === null) startTime = now;
      var t = Math.min(1, (now - startTime) / duration);
      var eased = 1 - Math.pow(1 - t, 3);
      var y = startY + distance * eased;
      win.scrollTo(0, y);
      currentY = targetY = y;
      updateProgress();
      if (t < 1) {
        anchorRaf = win.requestAnimationFrame(tick);
      } else {
        anchorRaf = 0;
        if (hash && win.history && win.history.pushState) {
          win.history.pushState(null, "", hash);
        }
      }
    }

    anchorRaf = win.requestAnimationFrame(tick);
  }

  doc.addEventListener("click", function (e) {
    var targetEl = e.target;
    if (nav && doc.body && doc.body.classList.contains("nav-open")) {
      if (targetEl && targetEl.closest && !targetEl.closest(".top-nav")) {
        closeNav();
      } else if (targetEl && targetEl.closest && targetEl.closest(".nav-links a, .nav-cta")) {
        closeNav();
      }
    }

    var link = targetEl && targetEl.closest ? targetEl.closest('a[href^="#"]') : null;
    if (!link) return;
    var hash = link.getAttribute("href");
    if (!hash || hash === "#") return;
    var target = doc.getElementById(hash.slice(1));
    if (!target) return;

    e.preventDefault();
    closeNav();
    var navH = nav ? nav.getBoundingClientRect().height : 0;
    var rectTop = target.getBoundingClientRect().top + (win.scrollY || 0);
    smoothScrollToY(rectTop - navH - 18, hash);
  });

  // Sync external scroll changes (scrollbar drag, PgDn, Home/End)
  win.addEventListener(
    "scroll",
    function () {
      if (!wheelRaf && !anchorRaf) {
        currentY = targetY = win.scrollY || 0;
      }
      updateProgress();
    },
    { passive: true }
  );

  win.addEventListener(
    "resize",
    function () {
      if (win.innerWidth > 900) {
        closeNav();
      }
      updateProgress();
    },
    { passive: true }
  );
  updateProgress();
})();
