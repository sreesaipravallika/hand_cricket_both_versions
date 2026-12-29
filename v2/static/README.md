# Hand Cricket

A browser game where you play hand cricket using your camera. MediaPipe reads the number your hand shows, on a laptop or phone.

## Features
- Play against a friend or the computer
- Player names and a live scoreboard
- Odd-or-even toss
- Unlimited, 6-ball or 12-ball innings
- Target display, both moves shown, and an OUT animation

## Tech stack
| Part | Technology |
|---|---|
| Hand tracking | MediaPipe Hand Landmarker (JavaScript) |
| Frontend | HTML, CSS, JavaScript |
| Backend | Python, Flask |
| Multiplayer | Flask-SocketIO |
| Sharing | Cloudflare Tunnel |

## Project structure
```
hand_cricket_v2/
├── app.py              Server, rooms and computer player
├── rules.py            Game rules
├── requirements.txt    Python packages
├── templates/
│   └── index.html      Game page
└── static/
    ├── style.css       Design and animation
    ├── hand.js         Camera and finger counting
    └── game.js         Buttons and screen updates
```

## Setup
You need Python, a camera and an internet connection (the hand model loads online).

```
pip install -r requirements.txt
python app.py
```
Open http://localhost:5000

## Play on a phone or with a friend
In a second terminal:
```
cloudflared tunnel --url http://localhost:5000
```
Open the `trycloudflare.com` link it prints and join the same room code. Keep both terminals running. The link changes each time.

## How to play
| Number | Sign |
|---|---|
| 1 to 5 | That many fingers |
| 6 | Thumbs up |

1. The host picks odd or even, and both show a number.
2. The toss winner chooses to bat or bowl.
3. Different numbers: the batter scores their number. Same numbers: OUT.
4. The second batter must pass the first score.

## Privacy
Camera video is processed in the browser. Only names, room codes, choices and numbers are sent to the server.

## Limitations
- Poor light or a partly hidden hand can cause wrong readings.
- A disconnect resets the match.
- Scores are lost when the server restarts.