(function () {
  var scriptEl = document.currentScript;
  var scriptUrl = scriptEl ? new URL(scriptEl.src) : new URL(window.location.href);
  var origin = scriptUrl.origin;

  var targetSelector =
    (scriptEl && scriptEl.getAttribute("data-target")) || "#proof-lens-widget";
  var container = document.querySelector(targetSelector);

  if (!container && scriptEl && scriptEl.parentNode) {
    container = document.createElement("div");
    scriptEl.parentNode.insertBefore(container, scriptEl.nextSibling);
  }

  if (!container) return;

  var iframe = document.createElement("iframe");
  iframe.src = origin + "/widget?embed=1";
  iframe.title = "MST ProofLens Document Verification";
  iframe.style.width = "100%";
  iframe.style.maxWidth = "960px";
  iframe.style.margin = "0 auto";
  iframe.style.height = "420px";
  iframe.style.border = "0";
  iframe.style.borderRadius = "16px";
  iframe.style.display = "block";
  iframe.style.background = "transparent";
  iframe.style.overflow = "hidden";
  iframe.style.transition = "height 0.25s ease";
  iframe.scrolling = "no";
  iframe.setAttribute("allow", "clipboard-write");

  container.innerHTML = "";
  container.appendChild(iframe);

  window.addEventListener("message", function (event) {
    if (event.origin !== origin || !event.data || typeof event.data !== "object") {
      return;
    }

    if (event.data.type === "proof-lens:resize" && typeof event.data.height === "number") {
      iframe.style.height = Math.max(320, event.data.height + 16) + "px";
    }

    if (event.data.type === "proof-lens:result") {
      container.dispatchEvent(
        new CustomEvent("proof-lens:result", {
          detail: event.data.payload,
          bubbles: true,
        })
      );
    }
  });
})();
