"use client";

import React, { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { ProofLensWidget } from "@/components/widget/ProofLensWidget";

function WidgetPageContent() {
  const searchParams = useSearchParams();
  const isEmbed = searchParams.get("embed") === "1";
  const customCss = searchParams.get("css");
  const customTheme = searchParams.get("theme");
  const [origin, setOrigin] = useState("http://localhost:3000");
  const [copied, setCopied] = useState<"iframe" | "script" | null>(null);

  useEffect(() => {
    if (typeof window !== "undefined") {
      setOrigin(window.location.origin);
    }
  }, []);

  useEffect(() => {
    if (!isEmbed || !customCss) return;
    const link = document.createElement("link");
    link.rel = "stylesheet";
    link.href = customCss;
    document.head.appendChild(link);
    return () => {
      document.head.removeChild(link);
    };
  }, [isEmbed, customCss]);

  if (isEmbed) {
    return (
      <>
        <style>{`
          html, body {
            background: transparent !important;
            min-height: 0 !important;
            height: auto !important;
            overflow: hidden !important;
          }
          ${customTheme === "dark" ? `
          :root {
            --bg: #111214;
            --surface: #181a1d;
            --surface-elevated: #22252a;
            --border: #2e3238;
            --text: #f3f4f6;
            --muted: #9ca3af;
            --accent: #f3f4f6;
            --accent-strong: #ffffff;
          }` : ""}
        `}</style>
        <main
          style={{
            display: "flex",
            alignItems: "flex-start",
            justifyContent: "center",
            padding: 0,
            background: "transparent",
          }}
        >
          <ProofLensWidget />
        </main>
      </>
    );
  }

  const iframeSnippet = `<iframe src="${origin}/widget?embed=1" style="width:100%;max-width:580px;height:620px;border:0;border-radius:16px;" allow="clipboard-write" title="MST ProofLens Verification"></iframe>`;
  const scriptSnippet = `<div id="proof-lens-widget"></div>\n<script src="${origin}/embed.js" data-target="#proof-lens-widget" async></script>`;

  const copyText = (text: string, type: "iframe" | "script") => {
    navigator.clipboard.writeText(text);
    setCopied(type);
    setTimeout(() => setCopied(null), 1800);
  };

  return (
    <main className="page-shell">
      <header className="hero" style={{ marginBottom: "1.5rem" }}>
        <div>
          <p className="eyebrow">Embeddable Widget</p>
          <h1>Proof Lens</h1>
          <p className="subtitle">
            Interactive 3D paper-based AI document verification widget. Embed it into any website via iframe or our lightweight script.
          </p>
        </div>
      </header>

      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(320px, 1fr))",
          gap: "2rem",
          alignItems: "start",
        }}
      >
        <ProofLensWidget />

        <aside
          style={{
            background: "var(--surface)",
            border: "1px solid var(--border)",
            borderRadius: "16px",
            padding: "1.5rem",
            boxShadow: "0 10px 30px rgba(28, 30, 29, 0.06)",
          }}
        >
          <h2 style={{ margin: "0 0 0.5rem", fontFamily: "Georgia, serif", fontSize: "1.25rem" }}>
            Embed on Your Site
          </h2>
          <p style={{ margin: "0 0 1.25rem", color: "var(--muted)", fontSize: "0.88rem", lineHeight: 1.5 }}>
            Both methods isolate styles from your host application and automatically resize as users flip through verification sheets.
          </p>

          <div style={{ marginBottom: "1.25rem" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.4rem" }}>
              <strong style={{ fontSize: "0.82rem" }}>JavaScript Embed (Auto-Resizing)</strong>
              <button
                type="button"
                onClick={() => copyText(scriptSnippet, "script")}
                style={{
                  background: "var(--surface-elevated)",
                  border: "1px solid var(--border)",
                  borderRadius: "6px",
                  padding: "0.25rem 0.6rem",
                  fontSize: "0.75rem",
                  cursor: "pointer",
                }}
              >
                {copied === "script" ? "Copied!" : "Copy"}
              </button>
            </div>
            <pre
              style={{
                margin: 0,
                padding: "0.75rem",
                background: "var(--bg)",
                border: "1px solid var(--border)",
                borderRadius: "8px",
                fontSize: "0.75rem",
                overflowX: "auto",
              }}
            >
              <code>{scriptSnippet}</code>
            </pre>
          </div>

          <div>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.4rem" }}>
              <strong style={{ fontSize: "0.82rem" }}>Direct Iframe</strong>
              <button
                type="button"
                onClick={() => copyText(iframeSnippet, "iframe")}
                style={{
                  background: "var(--surface-elevated)",
                  border: "1px solid var(--border)",
                  borderRadius: "6px",
                  padding: "0.25rem 0.6rem",
                  fontSize: "0.75rem",
                  cursor: "pointer",
                }}
              >
                {copied === "iframe" ? "Copied!" : "Copy"}
              </button>
            </div>
            <pre
              style={{
                margin: 0,
                padding: "0.75rem",
                background: "var(--bg)",
                border: "1px solid var(--border)",
                borderRadius: "8px",
                fontSize: "0.75rem",
                overflowX: "auto",
              }}
            >
              <code>{iframeSnippet}</code>
            </pre>
          </div>
        </aside>
      </div>
    </main>
  );
}

export default function WidgetPage() {
  return (
    <Suspense fallback={<div className="page-shell">Loading Proof Lens Widget...</div>}>
      <WidgetPageContent />
    </Suspense>
  );
}
