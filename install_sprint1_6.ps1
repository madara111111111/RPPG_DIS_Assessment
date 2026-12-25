
Set-Location "D:\rPPG_assessment_DIS"

@'
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Manrope:wght@400;500;600;700;800&display=swap');

:root {
  --bg: #f3f6fa;
  --surface: #ffffff;
  --navy: #14263d;
  --navy-light: #203b57;
  --text: #17283d;
  --muted: #718096;
  --border: #e3eaf1;
  --teal: #0d9488;
  --teal-light: #e6f6f3;
  --blue-light: #edf4fb;
  --danger: #dc5555;
  --radius: 16px;
  --shadow: 0 8px 28px rgba(27, 51, 77, .055);
}

* {
  box-sizing: border-box;
}

body {
  margin: 0;
  background: var(--bg);
  color: var(--text);
  font-family: 'DM Sans', sans-serif;
  font-size: 14px;
  line-height: 1.6;
}

.shell {
  width: min(1180px, calc(100% - 40px));
  margin: 0 auto;
  padding: 42px 0 64px;
}

header {
  position: relative;
  padding: 32px 36px;
  margin-bottom: 26px;
  border-radius: 20px;
  background: linear-gradient(120deg, #14263d, #203e5c);
  color: #fff;
  overflow: hidden;
  box-shadow: 0 14px 32px rgba(20, 38, 61, .13);
}

header::after {
  content: "";
  position: absolute;
  width: 260px;
  height: 260px;
  border: 1px solid rgba(255,255,255,.10);
  border-radius: 50%;
  right: -65px;
  top: -110px;
  box-shadow: 0 0 0 30px rgba(255,255,255,.025),
              0 0 0 60px rgba(255,255,255,.02);
  pointer-events: none;
}

.eyebrow {
  color: #65d6c4;
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 1.8px;
  margin: 0 0 10px;
}

h1, h2, h3 {
  font-family: 'Manrope', sans-serif;
  letter-spacing: -.5px;
}

h1 {
  font-size: clamp(28px, 4vw, 40px);
  line-height: 1.2;
  margin: 0 0 10px;
  font-weight: 800;
}

header .muted {
  color: #c2d0dd;
  max-width: 650px;
  margin: 0;
  font-size: 14px;
}

.panel {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 26px;
  margin-bottom: 20px;
  box-shadow: var(--shadow);
}

.panel h2 {
  font-size: 18px;
  font-weight: 700;
  margin: 0 0 7px;
  color: var(--navy);
}

.muted {
  color: var(--muted);
  margin-top: 4px;
}

input[type="file"] {
  display: block;
  width: 100%;
  max-width: 600px;
  margin: 20px 0 15px;
  padding: 13px;
  border: 1px dashed #b9c8d8;
  border-radius: 10px;
  background: #f8fafc;
  color: var(--muted);
  font: inherit;
}

button {
  border: 0;
  border-radius: 9px;
  padding: 11px 19px;
  background: var(--teal);
  color: #fff;
  font-family: inherit;
  font-size: 13px;
  font-weight: 700;
  cursor: pointer;
  transition: background .2s, transform .2s, box-shadow .2s;
}

button:hover:not(:disabled) {
  background: #087b72;
  transform: translateY(-1px);
  box-shadow: 0 5px 14px rgba(13, 148, 136, .18);
}

button:disabled {
  cursor: not-allowed;
  opacity: .45;
}

button.secondary {
  background: #eaf0f6;
  color: var(--navy);
}

button.secondary:hover:not(:disabled) {
  background: #dce6ef;
  box-shadow: none;
}

.camera-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.5fr) minmax(220px, .7fr);
  gap: 22px;
  align-items: center;
  margin-top: 18px;
}

#camera {
  width: 100%;
  min-height: 220px;
  max-height: 420px;
  object-fit: cover;
  border-radius: 13px;
  background: #101c2c;
  border: 1px solid #243b53;
}

.camera-actions {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 12px;
}

#live-status {
  padding: 12px;
  width: 100%;
  border-radius: 9px;
  background: #f2f7fa;
  color: var(--muted);
  font-size: 12px;
  overflow-wrap: anywhere;
}

.vitals-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 18px;
  margin: 22px 0;
}

.vital-card {
  position: relative;
  padding: 23px;
  border: 1px solid var(--border);
  border-radius: 14px;
  background: linear-gradient(145deg, #fff, #f8fbfd);
  display: flex;
  flex-direction: column;
  gap: 5px;
  overflow: hidden;
}

.vital-card::after {
  content: "";
  position: absolute;
  width: 100px;
  height: 100px;
  border-radius: 50%;
  background: var(--teal-light);
  right: -35px;
  top: -40px;
  opacity: .7;
}

.vital-card span {
  color: var(--muted);
  font-size: 12px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: .8px;
}

.vital-card strong {
  color: var(--navy);
  font-family: 'Manrope', sans-serif;
  font-size: clamp(36px, 5vw, 48px);
  line-height: 1.2;
  font-weight: 800;
  font-variant-numeric: tabular-nums;
}

.vital-card small {
  color: var(--teal);
  font-weight: 700;
  font-size: 12px;
}

.vital-card p {
  margin: 9px 0 0;
  color: var(--muted);
  font-size: 12px;
}

#pdf-button {
  margin-top: 2px;
}

.status {
  padding: 12px 15px;
  margin: 16px 0;
  border-radius: 9px;
  border: 1px solid #d8e8ed;
  background: #f0f8f8;
  color: #236c69;
  font-size: 13px;
}

#output {
  max-height: 420px;
  overflow: auto;
  padding: 18px;
  border-radius: 11px;
  background: #14263d;
  color: #d6e5f2;
  font-family: Consolas, monospace;
  font-size: 12px;
  line-height: 1.7;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.downloads {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 17px;
}

.downloads a {
  display: inline-flex;
  padding: 9px 13px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: #f8fafc;
  color: #286078;
  font-size: 12px;
  font-weight: 600;
  text-decoration: none;
  transition: .2s;
}

.downloads a:hover {
  border-color: var(--teal);
  background: var(--teal-light);
  color: #087b72;
}

.disclaimer {
  padding: 14px 18px;
  border-left: 3px solid #d5a34e;
  border-radius: 5px;
  background: #fffaf0;
  color: #806b48;
  font-size: 12px;
  margin-top: 24px;
}

@media (max-width: 720px) {
  .shell {
    width: min(100% - 24px, 560px);
    padding-top: 18px;
  }

  header {
    padding: 25px 22px;
  }

  .panel {
    padding: 19px;
  }

  .camera-grid {
    grid-template-columns: 1fr;
  }

  .camera-actions {
    flex-direction: row;
    flex-wrap: wrap;
  }

  .vitals-grid {
    grid-template-columns: 1fr;
  }

  #camera {
    min-height: 200px;
  }
}

@media print {
  @page {
    size: A4;
    margin: 14mm;
  }

  body {
    background: white !important;
    color: black !important;
  }

  .shell {
    width: 100% !important;
    padding: 0 !important;
    margin: 0 !important;
  }

  header {
    background: #14263d !important;
    print-color-adjust: exact;
    -webkit-print-color-adjust: exact;
  }

  button, form, .camera-grid, #downloads, #live-status {
    display: none !important;
  }

  .panel {
    box-shadow: none !important;
    break-inside: avoid;
  }

  #output {
    max-height: none;
    overflow: visible;
    font-size: 8px;
    print-color-adjust: exact;
    -webkit-print-color-adjust: exact;
  }

  .vital-card {
    break-inside: avoid;
  }
}
'@ | Set-Content -Encoding UTF8 "static\style.css"

Write-Host "Professional frontend stylesheet installed."
