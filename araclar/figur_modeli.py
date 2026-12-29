"""3B sporcu modelini üretir: apps/web/public/figure/{athlete.bin,*.webp}.

Kaynak: MakeHuman karakter verisi (CC0 1.0), npm `ara3d-data` 1.4.0 paketinin `assets` klasöründen okunur; paketin kodu
kullanılmaz. Bir kez çalıştırılır, çıktı depodadır. Gerekenler: numpy, ffmpeg.

    python araclar/figur_modeli.py <ara3d-data/assets> apps/web/public/figure

Yapılanlar: genç, atletik erkek beden; bacak ve gövde boyu test sahnelerindeki iskelete eşitlenir (engine/body.py:
bacak 45; kalçadan boyuna 30,5 birim; kol doğal oranında); 163 kemik 54'e iner; pantolondan şort kesilir; yüzücü için mayo ve bone.
"""
from __future__ import annotations

import gzip
import json
import struct
import subprocess
import sys
from pathlib import Path

import numpy as np

SRC, OUT = Path(sys.argv[1]), Path(sys.argv[2])
TYPES = {"Float32Array": "<f4", "Uint32Array": "<u4", "Uint16Array": "<u2", "Int16Array": "<i2", "Uint8Array": "u1"}
THIGH, SHANK, ANKLE, TRUNK, ARM = 21.1, 20.8, 3.2, 30.5, 1.03


def pack(name: str):
    b = gzip.decompress((SRC / name).read_bytes())
    n = struct.unpack("<I", b[4:8])[0]
    head, start = json.loads(b[8:8 + n]), 8 + n + (-(8 + n)) % 4
    return head["meta"], {a["name"]: np.frombuffer(b, TYPES[a["type"]], a["length"], start + a["offset"]) for a in head["arrays"]}


# ── Beden biçimi ──
base_meta, base = pack("base.pack")
target_meta, target = pack("targets.pack")
V = base["positions"].reshape(-1, 3).astype(float).copy()


def morph(name: str, amount: float) -> None:
    at, n, scale = target_meta["targets"][name]
    part = slice(at, at + n)
    index = np.cumsum(target["idx"][part].astype(np.int64)) & 0xFFFF
    for axis, c in enumerate("xyz"):
        raw = target[c + "lo"][part].astype(np.int64) | target[c + "hi"][part].astype(np.int64) << 8
        value = np.cumsum(raw) & 0xFFFF
        np.add.at(V[:, axis], index, np.where(value > 32767, value - 65536, value) * scale * amount)


MUSCLE = 0.55
morph("macrodetails/caucasian-male-young", 0.75)
morph("macrodetails/african-male-young", 0.15)
morph("macrodetails/asian-male-young", 0.10)
for kind, amount in (("averagemuscle", 1 - MUSCLE), ("maxmuscle", MUSCLE)):
    morph(f"macrodetails/universal-male-young-{kind}-averageweight", amount)
    morph(f"macrodetails/proportions/male-young-{kind}-averageweight-idealproportions", amount * 0.6)

# ── Kemikler ──
FINGERS = [f"finger{f}-{s}" for f in range(1, 6) for s in (1, 2, 3)]
SIDE = ["clav", "uarm", "larm", "wrist", "hand", *FINGERS, "thigh", "shank", "foot", "toes"]
BONES = ["pelvis", "spine", "waist", "chest", "neck", "head"] + [f"{b}.{s}" for s in "LR" for b in SIDE]
PARENT = {"pelvis": None, "spine": "pelvis", "waist": "spine", "chest": "waist", "neck": "chest", "head": "neck"}
START = {"pelvis": "root", "spine": "spine05", "waist": "spine03", "chest": "spine02", "neck": "neck01", "head": "head"}
for s in "LR":
    PARENT |= {f"clav.{s}": "chest", f"uarm.{s}": f"clav.{s}", f"larm.{s}": f"uarm.{s}", f"wrist.{s}": f"larm.{s}",
               f"hand.{s}": f"wrist.{s}", f"thigh.{s}": "pelvis", f"shank.{s}": f"thigh.{s}", f"foot.{s}": f"shank.{s}",
               f"toes.{s}": f"foot.{s}"}
    START |= {f"clav.{s}": f"clavicle.{s}", f"uarm.{s}": f"upperarm01.{s}", f"larm.{s}": f"lowerarm01.{s}",
              f"wrist.{s}": f"lowerarm02.{s}", f"hand.{s}": f"wrist.{s}", f"thigh.{s}": f"upperleg01.{s}",
              f"shank.{s}": f"lowerleg01.{s}", f"foot.{s}": f"foot.{s}", f"toes.{s}": f"toe2-1.{s}"}
    for f in FINGERS:
        PARENT[f"{f}.{s}"] = f"hand.{s}" if f.endswith("-1") else f"{f[:-1]}{int(f[-1]) - 1}.{s}"
        START[f"{f}.{s}"] = f"{f}.{s}"


def reduced(name: str) -> str:
    stem, _, s = name.partition(".")
    if stem.startswith("finger"):
        return name
    for prefix, to in (("clavicle", "clav"), ("shoulder", "clav"), ("upperarm", "uarm"), ("lowerarm01", "larm"), ("lowerarm02", "wrist"),
                       ("wrist", "hand"), ("metacarpal", "hand"), ("upperleg", "thigh"), ("lowerleg", "shank"), ("foot", "foot"), ("toe", "toes")):
        if stem.startswith(prefix) and s:
            return f"{to}.{s}"
    return {"root": "pelvis", "pelvis": "pelvis", "spine05": "spine", "spine04": "spine", "spine03": "waist", "spine02": "chest",
            "spine01": "chest", "breast": "chest", "neck01": "neck", "neck02": "neck", "neck03": "neck"}.get(stem, "head")


bone_of = {b["name"]: b for b in base_meta["bones"]}
W = np.zeros((len(V), len(BONES)))
column = [BONES.index(reduced(b["name"])) for b in base_meta["bones"]]
owner = np.repeat(np.arange(len(V)), np.diff(base["wOff"].astype(int)))
np.add.at(W, (owner, np.array(column)[base["wBone"]]), base["wVal"])
W /= np.maximum(W.sum(1, keepdims=True), 1e-9)


def joint(name: str, end: str = "head") -> np.ndarray:
    return V[base_meta["joints"][bone_of[name][end]]].mean(0)


J = np.array([joint(START[b]) for b in BONES])
at = {b: i for i, b in enumerate(BONES)}
faces = base["faceVerts"].reshape(-1, 4).astype(int)
seen = np.unique(faces)
floor = V[seen, 1].min()

# ── Ölçek: iskeletin kemik boyları ──
k = 90.5 / (V[seen, 1].max() - floor)
V = (V - [0, floor, 0]) * k
J = (J - [0, floor, 0]) * k
natural = {n: float(np.linalg.norm(J[at[a]] - J[at[b]])) for n, a, b in (
    ("uyluk", "thigh.L", "shank.L"), ("baldır", "shank.L", "foot.L"), ("üst kol", "uarm.L", "larm.L"), ("ön kol", "larm.L", "hand.L"))}
print("doğal boylar", {a: round(b, 1) for a, b in natural.items()}, "kalça", J[at["thigh.L"]].round(1), "omuz", J[at["uarm.L"]].round(1), "bilek", J[at["foot.L"]].round(1),
      "baş", J[at["head"]].round(1))
SHOE = 0.9                                                 # taban kalınlığı
ankle = J[at["foot.L"], 1] + SHOE
length = {"thigh": THIGH, "shank": SHANK + ANKLE - ankle}
N = J.copy()
stretch = np.ones(len(BONES))
order = sorted(range(len(BONES)), key=lambda i: 0 if PARENT[BONES[i]] is None else 1 + len([1 for _ in iter(lambda c=[BONES[i]]: c.__setitem__(0, PARENT[c[0]]) or c[0], None)]))
trunk = J[at["neck"], 1] - J[at["thigh.L"], 1]
for i in order:
    b = BONES[i]
    p = PARENT[b]
    if p is None:
        continue
    pi, stem = at[p], p.split(".")[0]
    f = {"thigh": length["thigh"] / natural["uyluk"], "shank": length["shank"] / natural["baldır"], "uarm": ARM, "larm": ARM, "wrist": ARM,
         "pelvis": TRUNK / trunk, "spine": TRUNK / trunk, "waist": TRUNK / trunk,
         "chest": TRUNK / trunk}.get(stem, 1.0)
    stretch[pi] = f
    d = J[i] - J[pi]
    if stem in ("pelvis", "spine", "waist", "chest"):
        d = d * [1, f, 1]
    elif stem in ("thigh", "shank", "uarm", "larm", "wrist"):
        d = d * f
    N[i] = N[pi] + d
print("uzatma", {b: round(float(stretch[at[b]]), 3) for b in ("thigh.L", "shank.L", "uarm.L", "larm.L", "chest")})
child = {"thigh": "shank", "shank": "foot", "uarm": "larm", "larm": "wrist", "wrist": "hand"}
moved = np.zeros_like(V)
for i, b in enumerate(BONES):
    stem, _, s = b.partition(".")
    rel = V - J[i]
    if stem in child:
        axis = J[at[f"{child[stem]}.{s}"]] - J[i]
        axis /= np.linalg.norm(axis)
        rel = rel + np.outer(rel @ axis, axis) * (stretch[i] - 1)
    elif stem in ("pelvis", "spine", "waist", "chest"):
        rel = rel * [1, stretch[i], 1]
    moved += W[:, i:i + 1] * (rel + N[i])
V, J = moved, N


# ── Giysi ve ekler ──
def quads(verts: np.ndarray, uvs: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    return verts.reshape(-1, 4).astype(int), uvs.reshape(-1, 4).astype(int)


def proxy(name: str):
    meta, a = pack(f"proxies/{name}.pack")
    ref, w, off = a["refs"].reshape(-1, 3).astype(int), a["weights"].reshape(-1, 3), a["offsets"].reshape(-1, 3)
    scale = np.array([abs(V[s[0], ax] - V[s[1], ax]) / s[2] if s else 1.0 for ax, s in enumerate(meta["scale"])])
    pos = (V[ref] * w[..., None]).sum(1) + off * scale
    weight = (W[ref] * np.clip(w, 0, None)[..., None]).sum(1)
    fv, fu = quads(a["faceVerts"], a["faceUVs"])
    return pos, weight / np.maximum(weight.sum(1, keepdims=True), 1e-9), fv, fu, a["uvs"].reshape(-1, 2).astype(float), a["deleteVerts"].astype(int)


def normals(pos: np.ndarray, fv: np.ndarray) -> np.ndarray:
    n = np.zeros_like(pos)
    face = np.cross(pos[fv[:, 2]] - pos[fv[:, 0]], pos[fv[:, 3]] - pos[fv[:, 1]])
    for c in range(4):
        np.add.at(n, fv[:, c], face)
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)


def islands(fv: np.ndarray, count: int) -> np.ndarray:
    root = np.arange(count)
    while True:
        low = root[fv].min(1)
        new = root.copy()
        for c in range(4):
            np.minimum.at(new, fv[:, c], low)
        new = new[new]
        if (new == root).all():
            return root
        root = new


def smooth(pos: np.ndarray, fv: np.ndarray, rounds: int, amount: float, fixed: np.ndarray) -> np.ndarray:
    edges = np.concatenate([fv[:, [a, b]] for a, b in ((0, 1), (1, 2), (2, 3), (3, 0))])
    edges = np.concatenate([edges, edges[:, ::-1]])
    for _ in range(rounds):
        total, n = np.zeros_like(pos), np.zeros(len(pos))
        np.add.at(total, edges[:, 0], pos[edges[:, 1]])
        np.add.at(n, edges[:, 0], 1)
        mean = total / np.maximum(n, 1)[:, None]
        pos = np.where(fixed[:, None] | (n == 0)[:, None], pos, pos + (mean - pos) * amount)
    return pos


meshes: list[dict] = []
arrays: list[bytes] = []


def write(name: str, data: np.ndarray) -> dict:
    while sum(map(len, arrays)) % 4:
        arrays.append(b"\0")
    ref = {"at": sum(map(len, arrays)), "n": int(data.size), "type": data.dtype.str}
    arrays.append(data.tobytes())
    return ref


def add(name: str, pos, weight, fv, fu, uvs, normal=None, covered=None) -> None:
    normal = normals(pos, fv) if normal is None else normal
    corner = np.stack([fv.ravel(), fu.ravel()], 1)
    unique, inverse = np.unique(corner, axis=0, return_inverse=True)
    f = inverse.reshape(-1, 4)
    if covered is not None:                                 # giysinin altında kalan yüzler sona: giyinikken çizilmez
        f = np.concatenate([f[~covered], f[covered]])
    tri = np.stack([f[:, [0, 1, 2]], f[:, [0, 2, 3]]], 1).reshape(-1, 3)
    top = np.argsort(-weight[unique[:, 0]], axis=1)[:, :4]
    w = np.take_along_axis(weight[unique[:, 0]], top, 1)
    w = np.round(w / w.sum(1, keepdims=True) * 255).astype(int)
    w[:, 0] += 255 - w.sum(1)
    meshes.append({"name": name, "position": write("p", np.round(pos[unique[:, 0]] * 256).astype("<i2")),
                   "normal": write("n", np.round(normal[unique[:, 0]] * 127).astype("i1")),
                   "uv": write("u", np.round(np.clip(uvs[unique[:, 1]], 0, 1) * 65535).astype("<u2")),
                   "bone": write("b", top.astype("u1")), "weight": write("w", w.astype("u1")), "index": write("i", tri.astype("<u2"))})
    if covered is not None:
        meshes[-1]["dressed"] = int((~covered).sum()) * 6
    print(f"{name}: {len(unique)} nokta, {len(tri)} üçgen")


body_uv = base["uvs"].reshape(-1, 2).astype(float)
face_uv = base["faceUVs"].reshape(-1, 4).astype(int)
body_n = normals(V, faces)

s_pos, s_w, s_f, s_u, s_uv, s_hide = proxy("outfit_male_casualsuit04")
root = islands(s_f, len(s_pos))
groups = [g for g in np.unique(root) if (root == g).sum() > 60]
mean_y = {g: s_pos[root == g][:, 1].mean() for g in groups}
print("giysi parçaları", {int(g): (int((root == g).sum()), round(float(y), 1), s_pos[root == g][:, 1].min().round(1), s_pos[root == g][:, 1].max().round(1)) for g, y in mean_y.items()})
hip, knee = J[at["thigh.L"], 1], J[at["shank.L"], 1]
trouser = np.isin(root, [g for g in groups if s_pos[root == g][:, 1].min() < knee])
shirt_f = ~trouser[s_f[:, 0]] & np.isin(root[s_f[:, 0]], groups)
s_n = normals(s_pos, s_f)
shirt = s_pos + s_n * 0.25
add("shirt", shirt, s_w, s_f[shirt_f], s_u[shirt_f], s_uv)

HEM = knee + 6.0                                            # şort dizin üstünde biter
short = s_pos.copy()
row = trouser & (short[:, 1] < HEM)
keep = trouser[s_f[:, 0]] & (s_pos[s_f, 1].max(1) > HEM)
edge = np.unique(s_f[keep][s_pos[s_f[keep], 1] < HEM])
for v in edge:                                              # kesik kenar düz: komşusunun doğrultusunda etek çizgisine çekilir
    near = np.unique(s_f[keep][(s_f[keep] == v).any(1)])
    up = near[s_pos[near, 1] >= HEM]
    if len(up):
        u = s_pos[up[np.argmin(np.linalg.norm(s_pos[up] - s_pos[v], axis=1))]]
        short[v] = u + (s_pos[v] - u) * ((u[1] - HEM) / max(u[1] - s_pos[v, 1], 1e-6))
short = smooth(short, s_f[keep], 3, 0.4, np.isin(np.arange(len(short)), edge) | (short[:, 1] > hip + 6))
flare = np.clip((hip - short[:, 1]) / (hip - HEM), 0, 1)[:, None]
short = short + s_n * [1, 0, 1] * (0.25 + 1.0 * flare)
add("shorts", short, s_w, s_f[keep], s_u[keep], s_uv)

for name, file in (("shoes", "shoes_shoes05"), ("hair", "hair_short02"), ("eyes", "eyes_low-poly"), ("brows", "eyebrows_eyebrow001"), ("lashes", "eyelashes_eyelashes02")):
    pos, w, fv, fu, uv, hide = proxy(file)
    if name == "shoes":
        shoe_hide = hide
    add(name, pos, w, fv, fu, uv)

hidden = np.zeros(len(V), bool)
hidden[shoe_hide] = True
bare_leg = (V[:, 1] < HEM + 1.5)
hidden_cloth = np.zeros(len(V), bool)
hidden_cloth[s_hide] = True
hidden_cloth &= ~bare_leg
add("body", V, W, faces, face_uv, body_uv, body_n, (hidden | hidden_cloth)[faces].all(1))

arm = W[:, [at[f"{b}.{s}"] for s in "LR" for b in SIDE[:-4]]].sum(1)
for name, inside, out in (
        ("trunks", (V[:, 1] < hip + 7) & (V[:, 1] > hip - 9.5) & (arm < 0.3), 0.35),
        ("socks", (V[:, 1] < J[at["foot.L"], 1] + 3.6) & (V[:, 1] > J[at["foot.L"], 1] - 1), 0.28)):
    f = inside[faces].all(1)
    add(name, V + body_n * out, W, faces[f], face_uv[f], body_uv, body_n)
head = W[:, at["head"]] > 0.5
top, brow = V[seen, 1].max(), V[head & np.isin(np.arange(len(V)), seen), 2].max()
line = top - 6.0 + (V[:, 2] - J[at["head"], 2]) * 0.38     # alından enseye inen kenar
f = (head & (V[:, 1] > line))[faces].all(1)
add("cap", V + body_n * 0.35, W, faces[f], face_uv[f], body_uv, body_n)

header = json.dumps({"bones": BONES, "parents": [at[PARENT[b]] if PARENT[b] else -1 for b in BONES], "joints": J.round(3).tolist(),
                     "ankle": round(float(ankle), 3), "meshes": meshes}, separators=(",", ":")).encode()
header += b" " * (-len(header) % 4)
OUT.mkdir(parents=True, exist_ok=True)
(OUT / "athlete.bin").write_bytes(struct.pack("<I", len(header)) + header + b"".join(arrays))
print("athlete.bin", (OUT / "athlete.bin").stat().st_size)
T = SRC / "textures"
for src, dst, size, q in (("skin_young_caucasian_male.jpg", "skin", 1024, 82), ("outfit_male_casualsuit04_normal.jpg", "cloth", 512, 85), ("outfit_shoes05.jpg", "shoes", 512, 82),
                          ("hair_short02.png", "hair", 512, 82), ("eyes_brown.png", "eyes", 128, 82), ("eyebrows_eyebrow001.png", "brows", 256, 82), ("eyelashes_eyelashes02.png", "lashes", 256, 82)):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(T / src), "-vf", f"scale={size}:{size}:flags=lanczos", "-c:v", "libwebp", "-quality", str(q), str(OUT / f"{dst}.webp")], check=True)
