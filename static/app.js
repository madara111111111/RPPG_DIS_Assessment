const API_BASE = "https://rppg-dis-assessment.onrender.com";
const WS_BASE = API_BASE.replace(/^http/, "ws");


const statusEl = document.getElementById("status");
const outputEl = document.getElementById("output");
const downloadsEl = document.getElementById("downloads");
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
    "EXPERIMENTAL SIGNAL ANALYSIS\\n" +
    JSON.stringify(signal, null, 2);
}

async function loadAnalysis(analysisId) {
  const response = await fetch(`${API_BASE}/api/v1/results/${encodeURIComponent(analysisId)}/signal_analysis.json`
  );
  if (!response.ok) throw new Error("Could not load signal analysis.");
  const signal = await response.json();
  showSignal(signal);
}

function showSummary(summary) {
  statusEl.textContent =
    `Completed: ${summary.sampled_frames} sampled frames; ` +
    `face detected in ${(summary.face_detection_rate * 100).toFixed(1)}% of samples. ` +
    `Capture integrity: ${summary.capture_integrity || "not assessed"}. ` +
    `Signal analysis: ${summary.signal_analysis_status || "not run"}.`;

  outputEl.textContent = JSON.stringify(summary, null, 2);
  downloadsEl.innerHTML = "";
  const outputs = [
    ["rgb_traces.csv", "Download RGB CSV"],
    ["rgb_traces.png", "Download waveform plot"],
    ["quality_report.json", "Download capture quality report"],
    ["signal_analysis.json", "Download experimental signal analysis"],
    ["signal_windows.csv", "Download window analysis CSV"],
    ["summary.json", "Download summary JSON"],
  ];
  for (const [name, label] of outputs) {
    if (!summary.outputs.includes(name) && name !== "summary.json") continue;
    const link = document.createElement("a");
    link.href = `${API_BASE}/api/v1/results/${encodeURIComponent(summary.analysis_id)}/${name}`;
    link.textContent = label;
    link.download = name;
    downloadsEl.appendChild(link);
  }
}

document.getElementById("upload-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const file = document.getElementById("video-file").files[0];
  if (!file) return;
  statusEl.textContent = "Uploading and processing video...";
  downloadsEl.innerHTML = "";
  const data = new FormData();
  data.append("file", file);
  try {
    const response = await fetch(`${API_BASE}/api/v1/upload`, { method: "POST", body: data });
    const result = await response.json();
    if (!response.ok) throw new Error(result.detail || "Upload failed");
    showSummary(result);
    await loadAnalysis(result.analysis_id);
  } catch (error) {
    statusEl.textContent = `Error: ${error.message}`;
  }
});

let stream = null;
let socket = null;
let frameCallbackId = null;
let fallbackRafId = null;
let sequence = 0;
let sending = false;
let sessionId = null;
let lastSentAt = -Infinity;
let captured = 0;
let sent = 0;
let skippedBusy = 0;
let acknowledged = 0;
let lastAckAt = 0;

const LIVE_TARGET_FPS = 15; // Stable diagnostic profile; raise after benchmarking.
const LIVE_INTERVAL_MS = 1000 / LIVE_TARGET_FPS;
const video = document.getElementById("camera");
const canvas = document.createElement("canvas");
const ctx = canvas.getContext("2d", { alpha: false });
const liveStatus = document.getElementById("live-status");
const startButton = document.getElementById("start-camera");
const stopButton = document.getElementById("stop-camera");

function updateLiveStatus(extra = "") {
  liveStatus.textContent =
    `Target ${LIVE_TARGET_FPS} FPS | captured ${captured} | sent ${sent} | ` +
    `acknowledged ${acknowledged} | skipped while busy ${skippedBusy}` +
    (extra ? ` | ${extra}` : "");
}

function scheduleNextVideoFrame() {
  if (!stream) return;
  if (typeof video.requestVideoFrameCallback === "function") {
    frameCallbackId = video.requestVideoFrameCallback(onVideoFrame);
  } else {
    fallbackRafId = requestAnimationFrame((now) => onVideoFrame(now, {}));
  }
}

function onVideoFrame(now, metadata) {
  if (!stream) return;
  captured += 1;
  const timestamp = performance.now() / 1000;
  const due = timestamp * 1000 - lastSentAt >= LIVE_INTERVAL_MS;
  if (due && !sending && socket && socket.readyState === WebSocket.OPEN && video.readyState >= 2) {
    sendCurrentFrame(timestamp);
  } else if (due && sending) {
    skippedBusy += 1;
  }
  scheduleNextVideoFrame();
}

function sendCurrentFrame(captureTimestamp) {
  sending = true;
  lastSentAt = captureTimestamp * 1000;
  ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
  canvas.toBlob(async (blob) => {
    try {
      if (!blob || !socket || socket.readyState !== WebSocket.OPEN) {
        sending = false;
        return;
      }
      const bytes = await blob.arrayBuffer();
      socket.send(JSON.stringify({
        timestamp_seconds: captureTimestamp,
        sequence_number: sequence,
      }));
      socket.send(bytes);
      sent += 1;
      sequence += 1;
      updateLiveStatus("processing");
    } catch (error) {
      sending = false;
      liveStatus.textContent = `Frame transmission failed: ${error.message}`;
    }
  }, "image/jpeg", 0.78);
}

startButton.addEventListener("click", async () => {
  try {
    stream = await navigator.mediaDevices.getUserMedia({
      video: {
        width: { ideal: 640, max: 640 },
        height: { ideal: 480, max: 480 },
        frameRate: { ideal: 30, max: 30 },
      },
      audio: false,
    });
    video.srcObject = stream;
    await video.play();
    canvas.width = video.videoWidth || 640;
    canvas.height = video.videoHeight || 480;

    sequence = captured = sent = skippedBusy = acknowledged = 0;
    sending = false;
    lastSentAt = -Infinity;
    sessionId = crypto.randomUUID();
    socket = new WebSocket(`${WS_BASE}/api/v1/live/${sessionId}`);
    socket.binaryType = "arraybuffer";

    socket.onopen = () => {
      startButton.disabled = true;
      stopButton.disabled = false;
      updateLiveStatus("connected");
      scheduleNextVideoFrame();
    };
    socket.onmessage = (event) => {
      let message;
      try { message = JSON.parse(event.data); }
      catch (_) {
        liveStatus.textContent = "Received an unreadable server response.";
        sending = false;
        return;
      }
      if (message.type === "ack") {
        sending = false;
        acknowledged += 1;
        lastAckAt = performance.now();
        const sourceFps = message.source_timestamp_fps
          ? `${message.source_timestamp_fps.toFixed(1)} timestamp FPS` : "calculating timestamp FPS";
        const processingFps = message.processing_fps
          ? `${message.processing_fps.toFixed(1)} processed FPS` : "calculating processing FPS";
        updateLiveStatus(`${sourceFps} | ${processingFps} | face ${(message.face_detection_rate_so_far * 100).toFixed(1)}%`);
      } else if (message.type === "error") {
        sending = false;
        liveStatus.textContent = `Server: ${message.message}`;
      }
    };
    socket.onerror = () => {
      sending = false;
      liveStatus.textContent = "WebSocket error. Check the FastAPI server.";
    };
    socket.onclose = () => {
      sending = false;
      stream = null;
      if (video.srcObject) {
        video.srcObject.getTracks().forEach((track) => track.stop());
        video.srcObject = null;
      }
      startButton.disabled = false;
      stopButton.disabled = true;
      liveStatus.textContent = "Stream closed. Loading saved analysis...";
      const completedSession = sessionId;
      (async () => {
        for (let attempt = 0; attempt < 8; attempt++) {
          try {
            const response = await fetch(`${API_BASE}/api/v1/results/${encodeURIComponent(completedSession)}/summary`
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
      })();
    };
  } catch (error) {
    liveStatus.textContent = `Camera error: ${error.message}`;
    if (stream) stream.getTracks().forEach((track) => track.stop());
    stream = null;
  }
});

stopButton.addEventListener("click", () => {
  if (frameCallbackId !== null && typeof video.cancelVideoFrameCallback === "function") {
    video.cancelVideoFrameCallback(frameCallbackId);
  }
  if (fallbackRafId !== null) cancelAnimationFrame(fallbackRafId);
  frameCallbackId = fallbackRafId = null;
  if (socket && socket.readyState === WebSocket.OPEN) socket.close();
  if (stream) stream.getTracks().forEach((track) => track.stop());
  stream = null;
  video.srcObject = null;
  sending = false;
  startButton.disabled = false;
  stopButton.disabled = true;
});


document.getElementById("pdf-button").addEventListener("click", () => {
  window.print();
});

