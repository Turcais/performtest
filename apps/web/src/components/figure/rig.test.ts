import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { Vector3 } from "three";
import { Motion, Rig, type FigureTrack, type RigData } from "./rig.ts";

const file = readFileSync(new URL("../../../public/figure/athlete.bin", import.meta.url));
const rig = new Rig(JSON.parse(file.subarray(4, 4 + file.readUInt32LE(0)).toString()) as RigData);
const GROUND = 116;
const still = { x: 100, y: 71, s: 1, turn: 1, g: 0, curl: 0, head: 0, u1: 8.8, b1: -2.6, a1: 90, u2: 1.8, b2: -8.2, a2: 90, k1: 8, o1: 8, k2: -7, o2: -7, h1: 0, h2: 0, grip: 0, hips: 0 };
const track = (ch: Record<string, number | number[]>, t = [0, 1], extra: Partial<FigureTrack> = {}): FigureTrack =>
  ({ role: "olculen", view: "side", water: false, spin: null, t, ch: { ...still, ...ch }, ...extra });
const at = (m: Motion, t: number, bone: string) => {
  const p = m.sample(t);
  return p.y - p.bones[rig.index.get(bone)!]!.position.y * p.scale;         // sahne y'si
};

test("ayakta duran sporcunun bileği taban kalınlığı kadar yukarıda, eli yanında", () => {
  const m = new Motion(rig, track({}), GROUND, 1);
  for (const s of ["L", "R"]) {
    assert.ok(Math.abs(GROUND - at(m, 0.5, `foot.${s}`) - rig.data.ankle) < 1.2);
    assert.ok(at(m, 0.5, `hand.${s}`) > 70);
  }
});

test("çömelirken basan ayak yerinden oynamaz, diz öne bükülür", () => {
  const m = new Motion(rig, track({ y: [71, 86], g: [0, 40], u1: [8.8, 80], b1: [-2.6, -24], u2: [1.8, 76], b2: [-8.2, -28] }), GROUND, 1);
  const p = m.sample(1);
  for (const s of ["L", "R"]) {
    const [hip, knee, foot] = ["thigh", "shank", "foot"].map((b) => p.bones[rig.index.get(`${b}.${s}`)!]!.position) as [Vector3, Vector3, Vector3];
    assert.ok(knee.z > (hip.z + foot.z) / 2 + 5);
  }
});

test("kemik boyu değişmez; uzuv tek karede atlamaz (el birden yer değiştirse de)", () => {
  const m = new Motion(rig, track({ k1: [8, 8, 170, 170], o1: [8, 8, 170, 170] }, [0, 0.5, 0.502, 1]), GROUND, 2);
  const [a, b] = ["uarm.R", "larm.R"].map((n) => rig.index.get(n)!) as [number, number];
  const long = new Vector3(...rig.data.joints[a]!).distanceTo(new Vector3(...rig.data.joints[b]!));
  let last = m.sample(0);
  for (let i = 1; i <= 80; i++) {
    const p = m.sample(i / 80);
    assert.ok(Math.abs(p.bones[a]!.position.distanceTo(p.bones[b]!.position) - long) < 1e-3);
    const turn = (p.bones[a]!.quaternion.angleTo(last.bones[a]!.quaternion) * 180) / Math.PI;
    assert.ok(turn < 45, `${i}: ${turn.toFixed(0)}°`);
    last = p;
  }
});

test("yatan bedenin kalçası zemine gömülmez", () => {
  const m = new Motion(rig, track({ y: 113.5, g: -88, u1: 60, b1: -40, u2: 60, b2: -40 }), GROUND, 1);
  assert.ok(GROUND - m.sample(0.5).y >= 6.9);
});
