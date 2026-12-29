# Game rules only: toss, runs, outs, overs and winner. Player 0 is the host.

def new_game(limit):
    return {"phase": "call", "limit": limit, "call": None, "toss_winner": None,
            "batter": 0, "innings": 1, "scores": [0, 0], "balls": 0,
            "winner": None, "last": None, "message": "Toss time!"}

def call_toss(g, player, value, names):
    # The host picks odd or even
    if g["phase"] == "call" and player == 0 and value in ("odd", "even"):
        g["call"], g["phase"] = value, "toss"
        g["message"] = f"{names[0]} called {value.upper()}. Show a number for the toss."

def choose(g, player, value, names):
    # The toss winner picks bat or bowl
    if g["phase"] == "choose" and player == g["toss_winner"] and value in ("bat", "bowl"):
        g["batter"] = player if value == "bat" else 1 - player
        g["phase"] = "play"
        g["message"] = f"{names[player]} chose to {value}. {names[g['batter']]} bats first."

def play(g, moves, names):
    a, b = moves
    if a == 0 or b == 0:
        g["last"], g["message"] = None, "A hand was not detected. Try again."
        return
    g["last"] = {"moves": [a, b], "out": False}

    if g["phase"] == "toss":
        parity = "even" if (a + b) % 2 == 0 else "odd"
        g["toss_winner"] = 0 if parity == g["call"] else 1
        g["phase"] = "choose"
        g["message"] = f"{a} + {b} is {parity}. {names[g['toss_winner']]} wins the toss!"
        return

    bat, bowl = g["batter"], 1 - g["batter"]
    out = a == b
    g["balls"] += 1
    g["last"]["out"] = out
    if out:
        g["message"] = f"{names[bat]} is OUT!"
    else:
        g["scores"][bat] += moves[bat]
        g["message"] = f"{names[bat]} scores {moves[bat]}!"

    chased = g["innings"] == 2 and g["scores"][bat] > g["scores"][bowl]
    innings_over = out or (g["limit"] and g["balls"] >= g["limit"])

    if chased:
        finish(g, bat, names)
    elif innings_over and g["innings"] == 1:
        g["innings"], g["batter"], g["balls"] = 2, bowl, 0
        g["message"] += f" Innings over. Target is {g['scores'][bat] + 1}."
    elif innings_over:
        tie = g["scores"][0] == g["scores"][1]
        finish(g, -1 if tie else bowl, names)

def finish(g, winner, names):
    # winner is 0, 1, or -1 for a tie
    g["phase"], g["winner"] = "over", winner
    g["message"] += " It's a tie!" if winner == -1 else f" {names[winner]} wins!"