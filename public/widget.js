(function () {
  if (window.__SKILLBRIDGE_WIDGET_LOADED__) return;
  window.__SKILLBRIDGE_WIDGET_LOADED__ = true;

  var script = document.currentScript;
  var origin = (script && script.getAttribute("data-origin")) || "https://skillbridge-ai-six-pi.vercel.app";
  var color = (script && script.getAttribute("data-color")) || "#008069";
  var title = (script && script.getAttribute("data-title")) || "SkillBridge AI";

  var host = document.createElement("div");
  host.id = "skillbridge-ai-widget";
  host.style.position = "fixed";
  host.style.right = "20px";
  host.style.bottom = "20px";
  host.style.zIndex = "2147483000";
  document.body.appendChild(host);

  var shadow = host.attachShadow({ mode: "open" });

  var style = document.createElement("style");
  style.textContent = [
    ".sb-btn{width:56px;height:56px;border-radius:9999px;border:none;cursor:pointer;color:#fff;font-size:22px;font-weight:700;box-shadow:0 6px 20px rgba(0,0,0,.22);display:flex;align-items:center;justify-content:center;transition:transform .15s ease}",
    ".sb-btn:hover{transform:scale(1.06)}",
    ".sb-panel{position:fixed;right:20px;bottom:88px;width:380px;max-width:calc(100vw - 24px);height:560px;max-height:calc(100vh - 120px);border-radius:16px;overflow:hidden;box-shadow:0 12px 36px rgba(0,0,0,.24);border:1px solid #d1d7db;background:#fff;display:none;flex-direction:column}",
    ".sb-panel.open{display:flex}",
    ".sb-hdr{height:44px;color:#fff;display:flex;align-items:center;justify-content:space-between;padding:0 14px;font-family:-apple-system,BlinkMacSystemFont,Segoe UI,Roboto,sans-serif;font-size:13px;font-weight:600}",
    ".sb-close{background:none;border:none;color:#fff;font-size:18px;cursor:pointer;padding:2px 6px}",
    "iframe{flex:1;width:100%;border:none}"
  ].join("");
  shadow.appendChild(style);

  var panel = document.createElement("div");
  panel.className = "sb-panel";
  panel.innerHTML =
    '<div class="sb-hdr" style="background:' + color + '"><span>' + title +
    '</span><button class="sb-close" aria-label="Close">&times;</button></div>' +
    '<iframe src="' + origin + '" title="' + title + '" allow="clipboard-write"></iframe>';
  shadow.appendChild(panel);

  var btn = document.createElement("button");
  btn.className = "sb-btn";
  btn.style.background = color;
  btn.setAttribute("aria-label", "Open " + title);
  btn.textContent = "S";
  shadow.appendChild(btn);

  btn.addEventListener("click", function () {
    panel.classList.toggle("open");
  });
  panel.querySelector(".sb-close").addEventListener("click", function () {
    panel.classList.remove("open");
  });
})();
