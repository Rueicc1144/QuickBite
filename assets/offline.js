// ㉑ 例外：無網路（C09）。斷線時保留畫面上已載入的資料，顯示載入時間，並停用需要連線的預訂按鈕。
(function () {
  var KEY = "qb-last-load";
  function stamp() {
    if (navigator.onLine) {
      var d = new Date();
      sessionStorage.setItem(KEY, ("0" + d.getHours()).slice(-2) + ":" + ("0" + d.getMinutes()).slice(-2));
    }
  }
  function banner() {
    var el = document.getElementById("offline-banner");
    if (!el) {
      el = document.createElement("div");
      el.id = "offline-banner";
      el.setAttribute("role", "status");
      el.innerHTML = '<span id="offline-text"></span><button type="button" class="b sm" id="offline-retry">重試</button>';
      document.body.appendChild(el);
      el.querySelector("#offline-retry").addEventListener("click", function () {
        if (navigator.onLine) { location.reload(); }
        else { document.getElementById("offline-text").textContent = "仍然沒有網路連線，請確認網路後再試"; }
      });
    }
    return el;
  }
  function update() {
    var off = !navigator.onLine;
    document.body.classList.toggle("is-offline", off);
    if (off) {
      var t = sessionStorage.getItem(KEY) || "稍早";
      banner();
      document.getElementById("offline-text").textContent = "目前沒有網路連線・顯示的是 " + t + " 載入的資料";
    }
  }
  window.addEventListener("online", function () { stamp(); update(); });
  window.addEventListener("offline", update);
  document.addEventListener("DOMContentLoaded", function () { stamp(); update(); });
  setInterval(stamp, 60000);
})();
