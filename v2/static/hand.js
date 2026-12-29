// Camera and hand reading with MediaPipe
const $ = id => document.getElementById(id);
const Hand = { current: 0, ready: false };

// Most common value in a list
const mostCommon = list => list.reduce((best, n) =>
  list.filter(v => v === n).length > list.filter(v => v === best).length ? n : best, list[0]);

// Count fingers from the 3D points
function countNumber(p) {
  const vec = (a, b) => [p[b].x - p[a].x, p[b].y - p[a].y, p[b].z - p[a].z];
  const len = v => Math.hypot(...v);
  const straight = (a, b, c) => {
    const u = vec(a, b), v = vec(b, c);
    return (u[0]*v[0] + u[1]*v[1] + u[2]*v[2]) / (len(u) * len(v));
  };
  let fingers = 0;
  for (const [a, b, c] of [[5,6,8], [9,10,12], [13,14,16], [17,18,20]])
    if (straight(a, b, c) > 0.5) fingers++;
  const thumb = straight(2, 3, 4) > 0.7 && len(vec(5, 4)) > len(vec(0, 9)) * 0.6;
  if (thumb && fingers === 0) return 6;          // thumbs up
  return fingers + (thumb ? 1 : 0);
}

async function startHand() {
  const video = $("video"), canvas = $("draw"), draw = canvas.getContext("2d");
  video.srcObject = await navigator.mediaDevices.getUserMedia({
    video: { facingMode: "user", width: { ideal: 640 }, height: { ideal: 480 } }
  });

  const base = "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14";
  const vision = await import(base + "/vision_bundle.mjs");
  const files = await vision.FilesetResolver.forVisionTasks(base + "/wasm");
  const create = delegate => vision.HandLandmarker.createFromOptions(files, {
    baseOptions: {
      delegate,
      modelAssetPath: "https://storage.googleapis.com/mediapipe-models/" +
        "hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task"
    },
    runningMode: "VIDEO",
    numHands: 1,
    minHandDetectionConfidence: 0.4,
    minHandPresenceConfidence: 0.4,
    minTrackingConfidence: 0.4
  });
  const model = await create("GPU").catch(() => create("CPU"));
  Hand.ready = true;

  const lines = [[0,1,2,3,4], [0,5,6,7,8], [9,10,11,12], [13,14,15,16],
                 [0,17,18,19,20], [5,9,13,17]];
  const history = [];
  let lastFrame = -1;

  function detect() {
    if (video.videoWidth && video.currentTime !== lastFrame) {
      lastFrame = video.currentTime;
      const result = model.detectForVideo(video, performance.now());
      const world = result.worldLandmarks[0], points = result.landmarks[0];
      history.push(world ? countNumber(world) : 0);
      if (history.length > 5) history.shift();
      Hand.current = mostCommon(history);        // stops flickering

      if (canvas.width !== video.videoWidth) {
        canvas.width = video.videoWidth;
        canvas.height = video.videoHeight;
      }
      draw.clearRect(0, 0, canvas.width, canvas.height);
      if (points) {
        draw.strokeStyle = "lime";
        draw.lineWidth = 3;
        for (const line of lines) {
          draw.beginPath();
          for (const i of line)
            draw.lineTo(points[i].x * canvas.width, points[i].y * canvas.height);
          draw.stroke();
        }
      }
      $("live").textContent = "Seeing: " + Hand.current;
    }
    requestAnimationFrame(detect);
  }
  detect();
}