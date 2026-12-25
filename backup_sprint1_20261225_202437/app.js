const statusEl = document.getElementById("status");
const outputEl = document.getElementById("output");
const downloadsEl = document.getElementById("downloads");

function showSummary(summary) {
  statusEl.textContent = `Completed: ${summary.sampled_frames} sampled frames; face detected in ${(summary.face_detection_rate * 100).toFixed(1)}% of samples.`;
  outputEl.textContent = JSON.stringify(summary, null, 2);
  downloadsEl.innerHTML = "";
  for (const [name, label] of [["rgb_traces.csv", "Download RGB CSV"], ["rgb_traces.png", "Download waveform plot"]]) {
    const a = document.createElement("a");
    a.href = `/api/v1/results/${encodeURIComponent(summary.analysis_id)}/${name}`;
    a.textContent = label;
    a.download = name;
    downloadsEl.appendChild(a);
  }
}

document.getElementById("upload-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const file = document.getElementById("video-file").files[0];
  if (!file) return;
  statusEl.textContent = "Uploading and processing video…";
  downloadsEl.innerHTML = "";
  const data = new FormData();
  data.append("file", file);
  try {
    const response = await fetch("/api/v1/upload", { method: "POST", body: data });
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
      video: { width: { ideal: 640 }, height: { ideal: 480 }, frameRate: { ideal: 30, max: 30 } },
      audio: false
    });
    video.srcObject = stream;
    await video.play();
    canvas.width = 640;
    canvas.height = 480;
    sessionId = crypto.randomUUID();
    const scheme = location.protocol === "https:" ? "wss" : "ws";
    socket = new WebSocket(`${scheme}://${location.host}/api/v1/live/${sessionId}`);
    socket.binaryType = "arraybuffer";
    socket.onopen = () => {
      sequence = 0;
      sending = false;
      startButton.disabled = true;
      stopButton.disabled = false;
      liveStatus.textContent = "Streaming frames to the local processing server…";
      timer = setInterval(captureFrame, 1000 / 30);
    };
    socket.onmessage = (event) => {
      sending = false;
      try {
        const msg = JSON.parse(event.data);
        if (msg.type === "progress") liveStatus.textContent = `Frames: ${msg.sequence_number + 1}; face detection: ${(msg.face_detection_rate_so_far * 100).toFixed(1)}%`;
        if (msg.type === "error") liveStatus.textContent = msg.message;
      } catch (_) {}
    };
    socket.onerror = () => { liveStatus.textContent = "WebSocket error. Check the FastAPI server."; };
    socket.onclose = () => { liveStatus.textContent = `Stream closed. Session ${sessionId} saved if frames were received.`; };
  } catch (error) {
    liveStatus.textContent = `Camera error: ${error.message}`;
  }
});

function captureFrame() {
  if (!socket || socket.readyState !== WebSocket.OPEN || sending || video.readyState < 2) return;
  sending = true;
  ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
  canvas.toBlob(async (blob) => {
    if (!blob || socket.readyState !== WebSocket.OPEN) { sending = false; return; }
    socket.send(JSON.stringify({ timestamp_seconds: performance.now() / 1000, sequence_number: sequence }));
    socket.send(await blob.arrayBuffer());
    sequence += 1;
  }, "image/jpeg", 0.85);
}

stopButton.addEventListener("click", () => {
  if (timer) clearInterval(timer);
  timer = null;
  if (socket && socket.readyState === WebSocket.OPEN) socket.close();
  if (stream) stream.getTracks().forEach(track => track.stop());
  stream = null;
  video.srcObject = null;
  startButton.disabled = false;
  stopButton.disabled = true;
});
