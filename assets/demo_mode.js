// 隱藏的 demo 模式：網址加上 ?demo=1 開啟、?demo=0 關閉（記在這台瀏覽器）。
// 開啟時才顯示 demo 用的操作（模擬付款結果、QR 內容、測試帳號提示），平常畫面看不到。
(function () {
  var KEY = "qb-demo";
  function apply() {
    var m = location.search.match(/[?&]demo=([01])/);
    if (m) { if (m[1] === "1") { localStorage.setItem(KEY, "1"); } else { localStorage.removeItem(KEY); } }
    document.body.classList.toggle("demo-on", localStorage.getItem(KEY) === "1");
  }
  document.addEventListener("DOMContentLoaded", apply);
  window.addEventListener("popstate", apply);
  var push = history.pushState;
  history.pushState = function () { var r = push.apply(this, arguments); apply(); return r; };
})();
