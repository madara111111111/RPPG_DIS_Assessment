from pathlib import Path

# ---------- HTML ----------
html_path = Path("static/index.html")
html = html_path.read_text(encoding="utf-8")

html = html.replace(
    "<title>Facial Health Monitor Ã¢â‚¬â€ Sprint 1</title>",
    "<title>Facial Health Monitor</title>"
).replace(
    "<title>Facial Health Monitor â€” Sprint 1</title>",
    "<title>Facial Health Monitor</title>"
)

html = html.replace(
    '<section class="panel">\n      <h2>Processing output</h2>',
    '''<section class="panel results-panel">
      <h2>Physiological Estimates</h2>
      <p class="muted">Experimental estimates only. Not validated medical measurements.</p>
      <div class="vitals-grid">
        <article class="vital-card">
          <span>Heart Rate</span>
          <strong id="hr-value">--</strong>
          <small>BPM</small>
          <p id="hr-status">Waiting for analysis</p>
        </article>
        <article class="vital-card">
          <span>Respiratory Rate</span>
          <strong id="rr-value">--</strong>
          <small>Breaths/min</small>
          <p id="rr-status">Waiting for analysis</p>
        </article>
      </div>
      <button id="pdf-button" type="button" class="secondary">Export report as PDF</button>
    </section>

    <section class="panel">
      <h2>Processing output</h2>'''
)

html = html.replace(
    "Research prototype only. Experimental HR candidates are not validated medical measurements. This prototype does not estimate respiratory rate or blood pressure.",
    "Research prototype only. HR and RR values are experimental candidates, not validated medical measurements. Do not use for clinical decisions."
)

html_path.write_text(html, encoding="utf-8")


# ---------- JAVASCRIPT ----------
js_path = Path("static/app.js")
js = js_path.read_text(encoding="utf-8")

# Add result elements.
js = js.replace(
    'const downloadsEl = document.getElementById("downloads");',
    '''const downloadsEl = document.getElementById("downloads");
const hrValueEl = document.getElementById("hr-value");
const rrValueEl = document.getElementById("rr-value");
const hrStatusEl = document.getElementById("hr-status");
const rrStatusEl = document.getElementById("rr-status");

function showSignal(signal) {
  const hr = signal.experimental_hr_candidate_bpm;
  const rr = signal.experimental_rr_candidate_bpm;

  hrValueEl.textContent = hr == null ? "--" : hr.toFixed(1);
  rrValueEl.textContent = rr == null ? "--" : rr.toFixed(1);

  hrStatusEl.textContent =
    hr == null
      ? "No reliable HR candidate"
      : `${signal.accepted_window_count || 0} accepted HR windows`;

  rrStatusEl.textContent =
    rr == null
      ? "No reliable RR candidate"
      : `${signal.accepted_rr_window_count || 0} accepted RR windows`;

  outputEl.textContent =
    "EXPERIMENTAL SIGNAL ANALYSIS\\\\n" +
    JSON.stringify(signal, null, 2);
}

async function loadAnalysis(analysisId) {
  const response = await fetch(
    `/api/v1/results/${encodeURIComponent(analysisId)}/signal_analysis.json`
  );
  if (!response.ok) throw new Error("Could not load signal analysis.");
  const signal = await response.json();
  showSignal(signal);
}'''
)

# Add signal file download and remove obsolete duplicate fetch.
js = js.replace(
    '["signal_analysis.json", "Download experimental signal analysis"],',
    '["signal_analysis.json", "Download experimental signal analysis"],\n    ["signal_windows.csv", "Download window analysis CSV"],'
)

old_upload = '''    showSummary(result);
    const details = await fetch(`/api/v1/results/${encodeURIComponent(result.analysis_id)}/signal_analysis.json`);
    if (details.ok) {
      const signal = await details.json();
      outputEl.textContent += "\\n\\nEXPERIMENTAL SIGNAL ANALYSIS\\n" + JSON.stringify(signal, null, 2);
    }'''
new_upload = '''    showSummary(result);
    await loadAnalysis(result.analysis_id);'''
if old_upload not in js:
    raise RuntimeError("Could not find upload result block.")
js = js.replace(old_upload, new_upload)

# Webcam close handler: fetch completed results after server saves them.
old_close = '''      liveStatus.textContent = `Stream closed. Session ${sessionId} saved if frames were received.`;'''
new_close = '''      liveStatus.textContent = "Stream closed. Loading saved analysis...";
      const completedSession = sessionId;
      (async () => {
        for (let attempt = 0; attempt < 8; attempt++) {
          try {
            const response = await fetch(
              `/api/v1/results/${encodeURIComponent(completedSession)}/summary`
            );
            if (response.ok) {
              const summary = await response.json();
              showSummary(summary);
              await loadAnalysis(completedSession);
              liveStatus.textContent = "Webcam analysis completed and saved.";
              return;
            }
          } catch (_) {}
          await new Promise(resolve => setTimeout(resolve, 750));
        }
        liveStatus.textContent =
          "Stream closed. Results were not available yet. Check the server output.";
      })();'''
if old_close not in js:
    raise RuntimeError("Could not find webcam close handler.")
js = js.replace(old_close, new_close)

# PDF through browser print.
js += '''

document.getElementById("pdf-button").addEventListener("click", () => {
  window.print();
});
'''

js_path.write_text(js, encoding="utf-8")


# ---------- CSS ----------
css_path = Path("static/style.css")
css = css_path.read_text(encoding="utf-8")

css += '''

/* HR/RR results */
.vitals-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
  margin: 18px 0;
}

.vital-card {
  padding: 20px;
  border: 1px solid #d9e0e8;
  border-radius: 12px;
  background: #fff;
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.vital-card strong {
  font-size: 2.5rem;
  line-height: 1.1;
}

.vital-card small,
.vital-card p {
  color: #64748b;
  margin: 0;
}

@media (max-width: 600px) {
  .vitals-grid {
    grid-template-columns: 1fr;
  }
}

@media print {
  body {
    background: white !important;
    color: black !important;
  }

  .shell {
    width: 100% !important;
    max-width: none !important;
    margin: 0 !important;
    padding: 0 !important;
  }

  button,
  form,
  .camera-grid,
  #downloads,
  #live-status {
    display: none !important;
  }

  .panel {
    break-inside: avoid;
    box-shadow: none !important;
  }

  #output {
    white-space: pre-wrap;
    overflow-wrap: anywhere;
    font-size: 9px;
  }

  .vital-card {
    border: 1px solid #999;
  }
}
'''

css_path.write_text(css, encoding="utf-8")

print("Dashboard, webcam results and PDF print export patched.")
