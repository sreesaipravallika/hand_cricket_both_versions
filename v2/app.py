# Server: rooms, the computer player and messages
import random
from threading import Lock

from flask import Flask, render_template, request
from flask_socketio import SocketIO, emit

import rules

app = Flask(__name__)
socketio = SocketIO(app, async_mode="threading", cors_allowed_origins="*")
rooms, lock = {}, Lock()

def find_room(sid):
    for code, room in rooms.items():
        if sid in room["sids"]:
            return code, room
    return None, None

def target_text(g, names):
    # "Need 8 more runs" in the second innings
    if g["phase"] != "play":
        return ""
    bat = g["batter"]
    left = f" from {g['limit'] - g['balls']} balls" if g["limit"] else ""
    if g["innings"] == 2:
        need = g["scores"][1 - bat] - g["scores"][bat] + 1
        return f"{names[bat]} needs {need} more runs{left}"
    return f"{g['limit'] - g['balls']} balls left" if g["limit"] else ""

def send(room):
    # Each player gets the game from their own side
    g, names = room["game"], room["names"]
    # The computer chooses by itself if it wins the toss
    if room["computer"] and g["phase"] == "choose" and g["toss_winner"] == 1:
        toss_text = g["message"]
        rules.choose(g, 1, random.choice(["bat", "bowl"]), names)
        g["message"] = toss_text + " " + g["message"]

    for i, sid in enumerate(room["sids"]):
        full = len(names) == 2
        other = 1 - i
        phase = g["phase"]
        if not full:
            action = "wait"
        elif phase == "call":
            action = "call" if i == 0 else "wait"
        elif phase == "choose":
            action = "choose" if i == g["toss_winner"] else "wait"
        else:
            action = "ready"

        last = g["last"]
        winner = g["winner"]
        result = ""
        if phase == "over":
            result = "It's a tie!" if winner == -1 else f"🏆 {names[winner]} wins!"

        socketio.emit("state", {
            "action": action,
            "over": phase == "over",
            "message": g["message"] if full else "Waiting for your friend to join...",
            "names": [names[i], names[other] if full else "Friend"],
            "scores": [g["scores"][i], g["scores"][other]],
            "role": ("BATTING" if g["batter"] == i else "BOWLING") if phase == "play" else "",
            "target": target_text(g, names) if full else "",
            "moves": [last["moves"][i], last["moves"][other]] if last else None,
            "out": bool(last and last["out"]),
            "result": result
        }, to=sid)

@app.route("/")
def index():
    return render_template("index.html")

@socketio.on("join")
def on_join(data):
    with lock:
        if find_room(request.sid)[0]:
            return
        name = str(data.get("name", "")).strip()[:15] or "Player"
        limit = data.get("limit") if data.get("limit") in (6, 12) else 0
        computer = bool(data.get("computer"))
        code = "CPU-" + request.sid if computer else str(data.get("room", "")).strip().upper()
        if not code:
            emit("info", "Enter a room code.")
            return

        room = rooms.get(code)
        if room is None:
            # The first player is the host and sets the overs
            room = rooms[code] = {"sids": [], "names": [], "computer": computer,
                                  "game": rules.new_game(limit),
                                  "ready": set(), "moves": {}, "active": False}
        if len(room["names"]) >= 2:
            emit("info", "Room is full. Use another code.")
            return

        if name in room["names"]:
            name += " 2"
        room["sids"].append(request.sid)
        room["names"].append(name)
        if computer:
            room["names"].append("Computer")
        emit("joined")
        send(room)

@socketio.on("toss_call")
def on_call(value):
    with lock:
        code, room = find_room(request.sid)
        if room and len(room["names"]) == 2:
            rules.call_toss(room["game"], room["sids"].index(request.sid), value, room["names"])
            send(room)

@socketio.on("choose")
def on_choose(value):
    with lock:
        code, room = find_room(request.sid)
        if room and len(room["names"]) == 2:
            rules.choose(room["game"], room["sids"].index(request.sid), value, room["names"])
            send(room)

@socketio.on("ready")
def on_ready():
    with lock:
        code, room = find_room(request.sid)
        if not room or room["active"] or len(room["names"]) < 2:
            return
        g = room["game"]
        if g["phase"] not in ("toss", "play", "over"):
            return
        room["ready"].add(request.sid)
        if len(room["ready"]) < len(room["sids"]):
            emit("info", "Waiting for your friend to press Ready...")
            return
        room["ready"] = set()
        if g["phase"] == "over":
            room["game"] = rules.new_game(g["limit"])   # rematch with a new toss
            send(room)
        else:
            room["active"], room["moves"] = True, {}
            for sid in room["sids"]:
                socketio.emit("countdown", to=sid)

@socketio.on("move")
def on_move(number):
    with lock:
        code, room = find_room(request.sid)
        if not room or not room["active"] or number not in range(7):
            return
        room["moves"][request.sid] = number
        if len(room["moves"]) < len(room["sids"]):
            return
        moves = [room["moves"][sid] for sid in room["sids"]]
        if room["computer"]:
            moves.append(random.randint(1, 6))
        room["active"] = False
        rules.play(room["game"], moves, room["names"])
        send(room)

@socketio.on("disconnect")
def on_disconnect(*args):
    with lock:
        code, room = find_room(request.sid)
        if not room:
            return
        i = room["sids"].index(request.sid)
        room["sids"].pop(i)
        room["names"].pop(i)
        if room["computer"] or not room["sids"]:
            del rooms[code]
            return
        room.update(game=rules.new_game(room["game"]["limit"]),
                    ready=set(), moves={}, active=False)
        send(room)

if __name__ == "__main__":
    socketio.run(app, host="0.0.0.0", port=5000, allow_unsafe_werkzeug=True)