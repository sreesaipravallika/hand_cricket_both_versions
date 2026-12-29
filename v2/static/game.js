// Buttons, server messages and the screen
const socket = io();
const sleep = ms => new Promise(r => setTimeout(r, ms));
let joined = false;

startHand().catch(e => $("live").textContent = "Camera or hand model failed: " + e.message);

socket.on("connect", () => {
  joined = false;
  $("setup").hidden = false;
  $("friend").disabled = $("computer").disabled = false;
  $("info").textContent = "Enter your name and choose how to play.";
});
socket.on("connect_error", e => $("info").textContent = "Not connected: " + e.message);
socket.on("info", text => $("info").textContent = text);

function join(computer) {
  if (!Hand.ready) return $("info").textContent = "Hand model is still loading...";
  socket.emit("join", {
    computer,
    name: $("name").value,
    room: $("room").value,
    limit: Number($("limit").value)
  });
}
$("friend").onclick = () => join(false);
$("computer").onclick = () => join(true);
socket.on("joined", () => { joined = true; $("setup").hidden = true; });

document.querySelectorAll("[data-call]").forEach(b =>
  b.onclick = () => socket.emit("toss_call", b.dataset.call));
document.querySelectorAll("[data-choose]").forEach(b =>
  b.onclick = () => socket.emit("choose", b.dataset.choose));
$("ready").onclick = () => {
  $("ready").hidden = true;
  socket.emit("ready");
};

socket.on("countdown", async () => {
  $("ready").hidden = true;
  $("moves").hidden = true;
  for (const n of [3, 2, 1]) {
    $("info").textContent = n;
    await sleep(500);
  }
  $("info").textContent = "SHOW!";
  await sleep(400);
  const readings = [];
  for (let i = 0; i < 6; i++) {
    if (Hand.current > 0) readings.push(Hand.current);
    await sleep(70);
  }
  socket.emit("move", readings.length ? mostCommon(readings) : 0);
});

socket.on("state", s => {
  if (!joined) return;
  $("info").textContent = s.message + (s.role ? " You are " + s.role + "." : "");
  $("myName").textContent = s.names[0];
  $("theirName").textContent = s.names[1];
  $("myScore").textContent = s.scores[0];
  $("theirScore").textContent = s.scores[1];
  $("target").textContent = s.target;
  $("winner").textContent = s.result;

  $("moves").hidden = !s.moves;
  if (s.moves) {
    $("myMove").textContent = s.moves[0];
    $("theirMove").textContent = s.moves[1];
  }

  $("callButtons").hidden = s.action !== "call";
  $("chooseButtons").hidden = s.action !== "choose";
  $("ready").hidden = s.action !== "ready";
  $("ready").textContent = s.over ? "Rematch" : "Ready";

  if (s.out) {                                   // restart the OUT animation
    $("out").classList.remove("show");
    void $("out").offsetWidth;
    $("out").classList.add("show");
  }
});