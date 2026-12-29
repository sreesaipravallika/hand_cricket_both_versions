# Train HOG + linear SVM on public hand photos and save static/model.json
import json, os, random, zipfile
from pathlib import Path

import cv2
import numpy as np
from huggingface_hub import hf_hub_download
from sklearn.metrics import classification_report
from sklearn.model_selection import GroupShuffleSplit
from sklearn.svm import LinearSVC

# Dataset gesture name -> game number (0 means no move)
SIGNS = {"fist": 0, "one": 1, "peace": 2, "two_up": 2, "three": 3, "three2": 3,
         "four": 4, "palm": 5, "stop": 5, "like": 6}
MAX_PER_NUMBER = 3000
random.seed(1)

# ---------- 1. Download and unzip (only the first time) ----------
data = Path("data")
if not (data / "done.txt").exists():
    print("Downloading about 1 GB...")
    path = hf_hub_download(repo_id="cj-mills/hagrid-sample-30k-384p",
                           filename="hagrid-sample-30k-384p.zip", repo_type="dataset")
    zipfile.ZipFile(path).extractall(data)
    (data / "done.txt").write_text("ok")

# ---------- 2. HOG: must match the JavaScript version ----------
ys, xs = np.mgrid[1:63, 1:63]
cell_index = ((ys >> 3) * 8 + (xs >> 3)) * 9

def hog(img):
    b, g, r = [c.astype(np.float32) for c in cv2.split(img)]
    gray = 0.299 * r + 0.587 * g + 0.114 * b
    gx = gray[1:63, 2:64] - gray[1:63, 0:62]
    gy = gray[2:64, 1:63] - gray[0:62, 1:63]
    angle = (np.degrees(np.arctan2(gy, gx)) + 180) % 180
    bins = (angle // 20).astype(int) % 9
    cells = np.bincount((cell_index + bins).ravel(),
                        weights=np.hypot(gx, gy).ravel(), minlength=576).reshape(8, 8, 9)
    features = []
    for by in range(7):
        for bx in range(7):
            # 2x2 block in the same order as the browser code
            block = cells[by:by+2, bx:bx+2].ravel()
            features.append(block / (np.linalg.norm(block) + 1e-6))
    return np.concatenate(features).astype(np.float32)

# ---------- 3. Crop a square around a hand or face ----------
def crop(img, box, augment):
    h, w = img.shape[:2]
    bx, by, bw, bh = box[0] * w, box[1] * h, box[2] * w, box[3] * h
    side = max(bw, bh) * 1.2
    cx, cy = bx + bw / 2, by + bh / 2
    if augment:                                  # small random shift and zoom
        side *= random.uniform(0.9, 1.25)
        cx += random.uniform(-0.08, 0.08) * side
        cy += random.uniform(-0.08, 0.08) * side
    pad = int(side)
    big = cv2.copyMakeBorder(img, pad, pad, pad, pad, cv2.BORDER_REPLICATE)
    x, y, s = int(cx - side / 2) + pad, int(cy - side / 2) + pad, int(side)
    patch = big[max(y, 0):y+s, max(x, 0):x+s]
    if patch.size == 0:
        return None
    return cv2.resize(patch, (64, 64), interpolation=cv2.INTER_AREA)

# ---------- 4. Collect hands from the annotation files ----------
images = {p.stem: p for p in data.rglob("*.jpg")}
items = []                                       # (path, box, number, person)
for file in data.rglob("*.json"):
    for name, info in json.loads(file.read_text()).items():
        if name not in images:
            continue
        for box, label in zip(info["bboxes"], info["labels"]):
            if label in SIGNS:
                items.append((images[name], box, SIGNS[label], info.get("user_id", name)))

random.shuffle(items)
count, chosen = [0] * 7, []
for item in items:
    if count[item[2]] < MAX_PER_NUMBER:
        count[item[2]] += 1
        chosen.append(item)
print("Hands per number:", count)
if not chosen:
    raise SystemExit("No images found. Delete the data folder and run again.")

# Test on different people from the ones used for training
split = GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=1)
train_ids, test_ids = next(split.split(chosen, groups=[c[3] for c in chosen]))

# ---------- 5. Build features ----------
face_finder = cv2.CascadeClassifier(
    cv2.data.haarcascades + "haarcascade_frontalface_default.xml")

def build(ids, training):
    X, labels = [], []
    for n, i in enumerate(ids):
        path, box, number, _ = chosen[i]
        img = cv2.imread(str(path))
        if img is None:
            continue
        for augment in ([False, True] if training else [False]):
            patch = crop(img, box, augment)
            if patch is None:
                continue
            if augment and random.random() < 0.5:
                patch = cv2.flip(patch, 1)       # left and right hands
            X.append(hog(patch))
            labels.append(number)

        # Random areas teach "no hand in the box"
        if training and n % 8 == 0:
            empty = [random.uniform(0, 0.7), random.uniform(0, 0.7), 0.25, 0.25]
            hx, hy, hw, hh = box
            apart = (empty[0] > hx + hw or empty[0] + 0.25 < hx or
                     empty[1] > hy + hh or empty[1] + 0.25 < hy)
            patch = crop(img, empty, False) if apart else None
            if patch is not None:
                X.append(hog(patch))
                labels.append(0)

        # Faces are learned as "not a hand" (number 0)
        if training and n % 3 == 0:
            H, W = img.shape[:2]
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            for (x, y, w, h) in face_finder.detectMultiScale(gray, 1.1, 5, minSize=(30, 30)):
                hx, hy, hw, hh = box
                overlaps = (x < (hx + hw) * W and x + w > hx * W and
                            y < (hy + hh) * H and y + h > hy * H)
                patch = None if overlaps else crop(img, [x / W, y / H, w / W, h / H], True)
                if patch is not None:
                    X.append(hog(patch))
                    labels.append(0)

        if n % 1000 == 0:
            print(f"  {n}/{len(ids)} images")
    return np.array(X), np.array(labels)

print("Preparing training data...")
X_train, y_train = build(train_ids, True)
print("Preparing test data...")
X_test, y_test = build(test_ids, False)

# ---------- 6. Train, test and save ----------
print("Training SVM...")
svm = LinearSVC(C=0.1, class_weight="balanced", dual=False)
svm.fit(X_train, y_train)
print(classification_report(y_test, svm.predict(X_test)))

# Browser format: 1764 weights followed by the bias, for numbers 0 to 6
model = [list(map(float, w)) + [float(b)] for w, b in zip(svm.coef_, svm.intercept_)]
os.makedirs("static", exist_ok=True)
with open("static/model.json", "w") as f:
    json.dump(model, f)
print("Saved static/model.json")