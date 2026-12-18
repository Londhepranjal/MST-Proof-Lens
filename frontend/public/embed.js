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

  var customWidth = (scriptEl && scriptEl.getAttribute("data-width")) || "100%";
  var customMaxWidth = (scriptEl && scriptEl.getAttribute("data-max-width")) || "960px";
  var customHeight = scriptEl && scriptEl.getAttribute("data-height");
  var customRadius = (scriptEl && scriptEl.getAttribute("data-radius")) || "16px";
  var customCss = scriptEl && scriptEl.getAttribute("data-css");
  var customTheme = scriptEl && scriptEl.getAttribute("data-theme");

  var params = new URLSearchParams({ embed: "1" });
  if (customCss) params.set("css", customCss);
  if (customTheme) params.set("theme", customTheme);

  var iframe = document.createElement("iframe");
  iframe.src = origin + "/widget?" + params.toString();
  iframe.title = "MST ProofLens Document Verification";
  iframe.style.width = customWidth;
  iframe.style.maxWidth = customMaxWidth;
  iframe.style.margin = "0 auto";
  iframe.style.height = customHeight || "420px";
  iframe.style.border = "0";
  iframe.style.borderRadius = customRadius;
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

    if (!customHeight && event.data.type === "proof-lens:resize" && typeof event.data.height === "number") {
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
