const statusEl = document.getElementById("status");
const outputEl = document.getElementById("output");
const downloadsEl = document.getElementById("downloads");

function showSummary(summary) {
  statusEl.textContent =
    `Completed: ${summary.sampled_frames} sampled frames; ` +
    `face detected in ${(summary.face_detection_rate * 100).toFixed(1)}% of samples. ` +
    `Capture integrity: ${summary.capture_integrity || "not assessed"}.`;

  outputEl.textContent = JSON.stringify(summary, null, 2);
  downloadsEl.innerHTML = "";

  const outputs = [
    ["rgb_traces.csv", "Download RGB CSV"],
    ["rgb_traces.png", "Download waveform plot"],
    ["quality_report.json", "Download capture quality report"],
    ["summary.json", "Download summary JSON"],
  ];

  for (const [name, label] of outputs) {
    if (!summary.outputs.includes(name) && name !== "summary.json") continue;

    const link = document.createElement("a");
    link.href =
      `/api/v1/results/${encodeURIComponent(summary.analysis_id)}/${name}`;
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
    const response = await fetch("/api/v1/upload", {
      method: "POST",
      body: data,
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.detail || "Upload failed");
    showSummary(result);
  } catch (error) {
    statusEl.textContent = `Error: ${error.message}`;
  }
});

let stream = null;
let socket = null;
let timer = null;
let sequence = 0;
let sending = false;
let sessionId = null;

const video = document.getElementById("camera");
const canvas = document.createElement("canvas");
const ctx = canvas.getContext("2d");
const liveStatus = document.getElementById("live-status");
const startButton = document.getElementById("start-camera");
const stopButton = document.getElementById("stop-camera");

startButton.addEventListener("click", async () => {
  try {
    stream = await navigator.mediaDevices.getUserMedia({
      video: {
        width: { ideal: 640 },
        height: { ideal: 480 },
        frameRate: { ideal: 30, max: 30 },
      },
      audio: false,
    });

    video.srcObject = stream;
    await video.play();

    canvas.width = video.videoWidth || 640;
    canvas.height = video.videoHeight || 480;

    sessionId = crypto.randomUUID();
    const scheme = location.protocol === "https:" ? "wss" : "ws";
    socket = new WebSocket(
      `${scheme}://${location.host}/api/v1/live/${sessionId}`
    );
    socket.binaryType = "arraybuffer";

    socket.onopen = () => {
      sequence = 0;
      sending = false;
      startButton.disabled = true;
      stopButton.disabled = false;
      liveStatus.textContent =
        "Streaming timestamped frames to the local processing server...";
      timer = setInterval(captureFrame, 1000 / 30);
    };

    socket.onmessage = (event) => {
      sending = false;
      try {
        const message = JSON.parse(event.data);
        if (message.type === "progress") {
          liveStatus.textContent =
            `Frames: ${message.sequence_number + 1}; ` +
            `face detection: ${(message.face_detection_rate_so_far * 100).toFixed(1)}%`;
        } else if (message.type === "error") {
          liveStatus.textContent = message.message;
        }
      } catch (_) {
        liveStatus.textContent = "Received an unreadable server response.";
      }
    };

    socket.onerror = () => {
      sending = false;
      liveStatus.textContent = "WebSocket error. Check the FastAPI server.";
    };

    socket.onclose = () => {
      sending = false;
      liveStatus.textContent =
        `Stream closed. Session ${sessionId} saved if frames were received.`;
    };
  } catch (error) {
    liveStatus.textContent = `Camera error: ${error.message}`;
    if (stream) stream.getTracks().forEach((track) => track.stop());
    stream = null;
  }
});

function captureFrame() {
  if (
    !socket ||
    socket.readyState !== WebSocket.OPEN ||
    sending ||
    video.readyState < 2
  ) {
    return;
  }

  sending = true;

  // Timestamp the source frame before drawing/encoding it.
  const captureTimestamp = performance.now() / 1000;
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
      sequence += 1;
    } catch (error) {
      sending = false;
      liveStatus.textContent = `Frame transmission failed: ${error.message}`;
    }
  }, "image/jpeg", 0.85);
}

stopButton.addEventListener("click", () => {
  if (timer) clearInterval(timer);
  timer = null;

  if (socket && socket.readyState === WebSocket.OPEN) {
    socket.close();
  }

  if (stream) {
    stream.getTracks().forEach((track) => track.stop());
  }

  stream = null;
  video.srcObject = null;
  sending = false;
  startButton.disabled = false;
  stopButton.disabled = true;
});
