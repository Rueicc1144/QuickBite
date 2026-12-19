// 地圖頁的店家資訊面板：拖拉把手往下收起、往上展開；點一下把手（或鍵盤 Enter／空白鍵）切換。
(function () {
  var drag = null;
  function sheetOf(el) { return el && el.closest ? el.closest(".map-sheet") : null; }
  function setCollapsed(sheet, collapsed) {
    sheet.classList.toggle("collapsed", collapsed);
    sheet.style.transform = "";
    var h = sheet.querySelector(".sheet-handle");
    if (h) { h.setAttribute("aria-expanded", collapsed ? "false" : "true"); }
  }
  document.addEventListener("pointerdown", function (e) {
    var handle = e.target.closest && e.target.closest(".sheet-handle");
    if (!handle) { return; }
    var sheet = sheetOf(handle);
    drag = { sheet: sheet, startY: e.clientY, startCollapsed: sheet.classList.contains("collapsed"),
             peek: sheet.offsetHeight - 80, moved: false };
    sheet.classList.add("dragging");
    handle.setPointerCapture && handle.setPointerCapture(e.pointerId);
  });
  document.addEventListener("pointermove", function (e) {
    if (!drag) { return; }
    var dy = e.clientY - drag.startY;
    if (Math.abs(dy) > 4) { drag.moved = true; }
    var base = drag.startCollapsed ? Math.max(drag.peek, 0) : 0;
    var y = Math.min(Math.max(base + dy, 0), Math.max(drag.peek, 0));
    drag.sheet.style.transform = "translateY(" + y + "px)";
  });
  function end(e) {
    if (!drag) { return; }
    var d = drag; drag = null;
    d.sheet.classList.remove("dragging");
    if (!d.moved) { setCollapsed(d.sheet, !d.startCollapsed); return; }   // 點一下 → 切換
    var dy = e.clientY - d.startY;
    setCollapsed(d.sheet, d.startCollapsed ? dy > -40 : dy > 40);         // 拉超過 40px 才改變狀態
  }
  document.addEventListener("pointerup", end);
  document.addEventListener("pointercancel", end);
  // 鍵盤：把手是 button，Enter／空白鍵會觸發 click（pointer 事件不會），在這裡切換
  document.addEventListener("click", function (e) {
    var handle = e.target.closest && e.target.closest(".sheet-handle");
    if (handle && e.detail === 0) { var s = sheetOf(handle); setCollapsed(s, !s.classList.contains("collapsed")); }
  });
  // Dash 重新設定 className（例如點新的大頭針）時，同步 aria-expanded
  new MutationObserver(function () {
    document.querySelectorAll(".map-sheet").forEach(function (s) {
      var h = s.querySelector(".sheet-handle");
      if (h) { h.setAttribute("aria-expanded", s.classList.contains("collapsed") ? "false" : "true"); }
    });
  }).observe(document.documentElement, { subtree: true, attributes: true, attributeFilter: ["class"] });
})();
