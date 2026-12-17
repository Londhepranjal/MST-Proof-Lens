# MST ProofLens — Embeddable Widget Guide

Embed the **Proof Lens** AI Document Verification widget into any external website or web application.

---

## 1. JavaScript Embed (Recommended)

Auto-resizes the widget height and dispatches verification results to the host page.

```html
<div id="proof-lens-widget"></div>
<script src="https://your-domain.com/embed.js" data-target="#proof-lens-widget" async></script>
```

For local development, replace `https://your-domain.com` with `http://localhost:3000`.

### Listen for Verification Results

```html
<script>
  document.getElementById("proof-lens-widget").addEventListener("proof-lens:result", (event) => {
    console.log("Verification result:", event.detail);
  });
</script>
```

---

## 2. Direct Iframe Embed (HTML / React / Next.js)

```html
<iframe
  src="https://your-domain.com/widget?embed=1"
  style="width: 100%; max-width: 960px; height: 620px; border: 0;"
  allow="clipboard-write"
  title="MST ProofLens Document Verification"
></iframe>
```

---

## 3. Routes & Demo

- **Widget & Embed Code Page:** `/widget`
- **Clean Embed View:** `/widget?embed=1`
- **Mock Partner Site Demo:** `/mock-site.html`

---

## 4. Production Configuration

- **Frontend (`frontend/.env`):** Set `NEXT_PUBLIC_API_URL` to your deployed backend URL.
- **Backend (`analysis/.env`):** Set `ALLOWED_ORIGINS` to include your deployed frontend domain.
