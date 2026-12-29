# Hand cricket server: handles rooms, turns and scoring
import os 
from threading import Lock
from flask import Flask, render_template, request
from flask_socketio import SocketIO, emit, join_room

app = Flask(__name__)
# Allow connections that arrive through the tunnel link
socketio = SocketIO(app, async_mode="threading", cors_allowed_origins="*")
rooms = {}      # room code -> game data
lock = Lock()   # stops two players changing the data at the same time

def new_game(first_batter=0):
    # Fresh match state
    return {"batter": first_batter, "innings": 1, "scores": [0, 0],
            "moves": {}, "ready": set(), "over": False}

def find_room(sid):
    # Find which room a player is in
    for code, room in rooms.items():
        if sid in room["players"]:
            return code, room
    return None, None

def send_state(code, message):
    # Send the scoreboard to both players, from each one's own point of view
    room = rooms[code]
    g = room["game"]
    for i, sid in enumerate(room["players"]):
        socketio.emit("state", {
            "message": message,
            "you": g["scores"][i],
            "opponent": g["scores"][1 - i],
            "role": "BATTING" if g["batter"] == i else "BOWLING",
            "innings": g["innings"],
            "over": g["over"]
        }, to=sid)

@app.route("/")
def index():
    return render_template("index.html")

@socketio.on("join")
def on_join(data):
    code = str(data.get("room", "")).strip().upper()
    with lock:
        if not code or find_room(request.sid)[0]:
            return
        room = rooms.setdefault(code, {"players": [], "game": new_game()})
        if len(room["players"]) >= 2:
            emit("info", "Room is full. Use another code.")
            return
        room["players"].append(request.sid)
        join_room(code)
        emit("joined")
        if len(room["players"]) == 2:
            send_state(code, "Both players joined. Press Ready.")
        else:
            emit("info", "Waiting for your friend to join room " + code)

@socketio.on("ready")
def on_ready():
    with lock:
        code, room = find_room(request.sid)
        if not room or len(room["players"]) < 2:
            return
        g = room["game"]
        if g["over"]:
            # Rematch: the other player bats first
            g = room["game"] = new_game(1 - g["batter"])
            send_state(code, "New match. Press Ready.")
            return
        g["ready"].add(request.sid)
        if len(g["ready"]) == 2:
            g["moves"] = {}
            socketio.emit("countdown", to=code)

@socketio.on("move")
def on_move(number):
    with lock:
        code, room = find_room(request.sid)
        if not room:
            return
        g = room["game"]
        # Accept moves only during an active round
        if len(g["ready"]) < 2 or number not in range(7):
            return
        g["moves"][request.sid] = number
        if len(g["moves"]) == 2:
            play_ball(code, room)

def play_ball(code, room):
    # Apply the cricket rules once both moves have arrived
    g = room["game"]
    a, b = [g["moves"][sid] for sid in room["players"]]
    g["ready"], g["moves"] = set(), {}
    if a == 0 or b == 0:
        send_state(code, "A hand was not detected. Press Ready again.")
        return

    bat = g["batter"]
    runs = (a, b)[bat]
    out = a == b
    text = f"Batter showed {runs}, bowler showed {(a, b)[1 - bat]}. "

    if not out:
        g["scores"][bat] += runs
        text += f"{runs} run(s)!"
        # Second innings: batter wins by passing the other score
        if g["innings"] == 2 and g["scores"][bat] > g["scores"][1 - bat]:
            g["over"] = True
            text += " Chasing player wins!"
    elif g["innings"] == 1:
        text += f"OUT! Target is {g['scores'][bat] + 1}. Roles swap."
        g["innings"], g["batter"] = 2, 1 - bat
    else:
        g["over"] = True
        tie = g["scores"][0] == g["scores"][1]
        text += "OUT! Match tied." if tie else "OUT! Defending player wins!"

    send_state(code, text)

@socketio.on("disconnect")
def on_disconnect(*args):
    with lock:
        code, room = find_room(request.sid)
        if not room:
            return
        room["players"].remove(request.sid)
        room["game"] = new_game()
        if room["players"]:
            socketio.emit("info", "Friend left. Waiting for a player.", to=code)
        else:
            del rooms[code]
# Save the trained model once, as static/model.json
@app.route("/save_model", methods=["POST"])
def save_model():
    path = os.path.join(app.static_folder, "model.json")
    # Only from your laptop, and never overwrite an existing model
    local = request.host.split(":")[0] in ("localhost", "127.0.0.1")
    if not local or os.path.exists(path):
        return "Not saved", 403
    os.makedirs(app.static_folder, exist_ok=True)
    with open(path, "wb") as f:
        f.write(request.get_data())
    return "Saved"

if __name__ == "__main__":
    socketio.run(app, host="0.0.0.0", port=5000, allow_unsafe_werkzeug=True)