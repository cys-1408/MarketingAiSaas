import * as T from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";

export const locations = [
  [0, 0],
  [-6.8, 1.6],
  [5.8, 2.8],
  [-3.3, -6.6],
  [3.9, -6.5],
  [-1, 6.65],
];
// A common vertex-colour material batches the architectural geometry in one draw call.
export function district(dark: boolean, miniature = false) {
  const scene = new T.Scene();
  const cream = dark ? "#988ba7" : "#fffafd",
    violet = "#71548c",
    trim = "#ae98c9",
    plum = "#443553",
    glass = dark ? "#fad78b" : "#574b71",
    gold = "#f3bf4c",
    white = "#fffafa",
    paving = dark ? "#52485f" : "#f6f0f7",
    road = dark ? "#372e45" : "#c2b8d1",
    grass = dark ? "#49435c" : "#ded6e8";
  const pieces: T.BufferGeometry[] = [];
  const V = (x, y, z) => new T.Vector3(x, y, z);
  function add(
    g: T.BufferGeometry,
    c: string,
    x,
    y,
    z,
    rotation = new T.Euler(),
  ) {
    if (g.index) {
      let old = g;
      g = g.toNonIndexed();
      old.dispose();
    }
    g.deleteAttribute("uv");
    g.clearGroups();
    if (rotation instanceof T.Quaternion) g.applyQuaternion(rotation);
    else g.rotateX(rotation.x).rotateY(rotation.y).rotateZ(rotation.z);
    g.translate(x, y, z);
    const color = new T.Color(c),
      arr = new Float32Array(g.attributes.position.count * 3);
    for (let i = 0; i < arr.length; i += 3) color.toArray(arr, i);
    g.setAttribute("color", new T.BufferAttribute(arr, 3));
    pieces.push(g);
  }
  function box(x, y, z, w, h, d, c, r = 0, ry = 0) {
    add(
      r ? new RoundedBoxGeometry(w, h, d, 1, r) : new T.BoxGeometry(w, h, d),
      c,
      x,
      y,
      z,
      new T.Euler(0, ry, 0),
    );
  }
  function cyl(x, y, z, r, h, c, rt = r, n = 32) {
    add(new T.CylinderGeometry(rt, r, h, n), c, x, y, z);
  }
  function ball(x, y, z, r, c, sy = 1) {
    add(new T.SphereGeometry(r, 12, 9).scale(1, sy, 1), c, x, y, z);
  }
  function bar(a: T.Vector3, b: T.Vector3, r, c, rt = r, n = 12) {
    let diff = b.clone().sub(a),
      mid = a.clone().lerp(b, 0.5);
    let g = new T.CylinderGeometry(rt, r, diff.length(), n);
    g.applyQuaternion(
      new T.Quaternion().setFromUnitVectors(V(0, 1, 0), diff.normalize()),
    );
    add(g, c, mid.x, mid.y, mid.z);
  }
  function tree(x, z, h, i) {
    cyl(x, h * 0.29, z, 0.045, h * 0.58, "#836479", 0.035, 7);
    ball(
      x,
      h * 0.73,
      z,
      h * 0.23,
      ["#8e79a5", "#b89bc9", "#ad89b7", "#dbac54", "#807091"][i % 5],
      1.47,
    );
    cyl(x, 0.043, z, 0.25, 0.06, cream, 0.26, 12);
  }
  function lamp(x, z) {
    cyl(x, 0.65, z, 0.029, 1.25, plum, 0.027, 8);
    cyl(x, 0.12, z, 0.075, 0.24, plum);
    ball(x, 1.34, z, 0.105, white);
    cyl(x, 1.45, z, 0.12, 0.07, gold, 0.04);
  }
  // Street grid and the circular pedestrian plaza
  if (miniature) {
    box(0, -0.63, 0, 18.2, 0.8, 18.2, violet, 0.28);
    box(0, -0.21, 0, 18.24, 0.17, 18.24, trim, 0.08);
  } else {
    box(0, -0.22, 0, 160, 0.34, 160, grass);
    for (let i = -2; i <= 2; i++) {
      const a = i * 21 + 10.5;
      box(a, -0.04, 0, 2.7, 0.045, 106, road);
      box(0, -0.04, a, 106, 0.05, 2.7, road);
      for (let j = -29; j < 30; j++) {
        box(a, -0.008, j * 1.55, 0.054, 0.012, 0.77, white);
        box(j * 1.55, -0.009, a, 0.77, 0.012, 0.054, white);
      }
    }
    for (let x of [-1, 1])
      for (let z of [-1, 1]) {
        for (let j = 0; j < 7; j++) {
          box(x * (9.4 + j * 0.35), 0.002, z * 8.35, 0.16, 0.02, 0.74, white);
          box(x * 8.35, 0.001, z * (9.4 + j * 0.35), 0.74, 0.02, 0.16, white);
        }
      }
  }
  box(0, -0.04, 0, 18.15, 0.18, 18.15, paving, 0.09);
  cyl(0, 0.06, 0, 5.04, 0.05, road, 5.04, 80);
  cyl(0, 0.09, 0, 4.28, 0.06, paving, 4.28, 80);
  for (let i = 0; i < 48; i++) {
    let a = (i * Math.PI) / 24;
    box(
      Math.sin(a) * 4.66,
      0.093,
      Math.cos(a) * 4.66,
      0.32,
      0.012,
      0.045,
      cream,
      0,
      a,
    );
  }
  for (let [i, [x, z]] of locations.entries()) {
    if (!i) continue;
    const d = V(x, 0, z).normalize(),
      a = d.clone().multiplyScalar(3),
      b = d.clone().multiplyScalar(Math.hypot(x, z));
    bar(a.setY(0.14), b.setY(0.14), 0.055, trim);
    bar(a.setY(0.184), b.setY(0.184), 0.023, gold);
    box(x, 0.11, z, 4.26, 0.15, 3.66, grass, 0.07);
    box(x, 0.24, z, 3.86, 0.26, 3.24, cream, 0.11);
    box(x, 0.49, z, 3.56, 0.25, 2.93, violet, 0.085);
    box(x, 1.07, z, 3.32, 1, 2.7, glass, 0.13);
    for (let j = -3; j <= 3; j++)
      box(x + j * 0.437, 1.07, z + 1.35, 0.056, 0.98, 0.08, cream);
    for (let j = -2; j <= 2; j++)
      box(x + 1.66, 1.07, z + j * 0.465, 0.08, 0.98, 0.06, cream);
    box(x, 1.56, z, 3.64, 0.22, 3, violet, 0.1);
    box(x, 1.7, z, 3.45, 0.17, 2.86, cream, 0.075);
    box(x, 1.85, z, 3.13, 0.17, 2.57, trim, 0.075);
    box(x, 0.63, z + 1.46, 1.13, 0.1, 0.4, gold, 0.045);
    if (i === 1) {
      box(x, 2.72, z, 2.4, 1.47, 0.42, violet, 0.15);
      box(x, 2.76, z + 0.16, 2.34, 1.41, 0.24, white, 0.1);
      for (let dir of [-1, 1])
        bar(
          V(x + dir * 1.06, 3.32, z + 0.315),
          V(x, 2.55, z + 0.315),
          0.06,
          violet,
        );
      ball(x, 2.59, z + 0.37, 0.15, gold);
    }
    if (i === 2) {
      box(x, 2.8, z, 2.36, 1.48, 0.54, violet, 0.23);
      bar(V(x - 0.6, 2.24, z), V(x - 0.89, 1.86, z), 0.29, violet, 0.01);
      for (let j = -1; j < 2; j++)
        ball(x + j * 0.51, 2.8, z + 0.29, 0.145, j === 0 ? gold : white);
    }
    if (i === 3) {
      add(new T.TorusGeometry(0.71, 0.16, 12, 40), violet, x - 0.19, 3.16, z);
      bar(V(x + 0.29, 2.65, z), V(x + 1, 1.95, z), 0.16, gold);
    }
    if (i === 4) {
      box(x, 2.9, z, 2.83, 1.73, 0.34, plum, 0.15);
      box(x, 2.9, z + 0.17, 2.57, 1.49, 0.1, violet, 0.04);
      add(
        new T.CylinderGeometry(0.51, 0.51, 0.12, 3),
        gold,
        x,
        2.9,
        z + 0.28,
        new T.Euler(Math.PI / 2, 0, Math.PI / 2),
      );
    }
    if (i === 5) {
      box(x, 2.42, z, 2.02, 0.94, 1.08, cream, 0.16);
      for (let j = -2; j <= 2; j++)
        box(
          x + j * 0.407,
          2.92,
          z + 0.34,
          0.411,
          0.32,
          1.04,
          j % 2 ? white : violet,
          0.085,
        );
      box(x, 2.34, z + 0.55, 0.48, 0.7, 0.03, plum);
      for (let j of [-1, 1])
        box(x + j * 0.6, 2.42, z + 0.55, 0.46, 0.36, 0.05, gold);
    }
  }
  // Headquarters, recessed glazing, parapets and a rooftop loudspeaker
  cyl(0, 0.21, 0, 3.15, 0.22, cream, 3.15, 64);
  cyl(0, 0.35, 0, 2.89, 0.18, violet, 2.89, 64);
  for (let floor = 0; floor < 3; floor++) {
    let y = 0.47 + floor * 0.86,
      r = 2.48 - floor * 0.11;
    cyl(0, y + 0.34, 0, r, 0.74, glass, r, 56);
    for (let i = 0; i < 42; i++) {
      const a = (i * Math.PI) / 21;
      box(
        Math.sin(a) * r,
        y + 0.32,
        Math.cos(a) * r,
        0.087,
        0.72,
        0.115,
        trim,
        0,
        a,
      );
    }
    cyl(0, y + 0.76, 0, r + 0.17, 0.19, cream, r + 0.17, 64);
    cyl(
      0,
      y + 0.869,
      0,
      r + 0.1,
      0.035,
      floor === 2 ? gold : violet,
      r + 0.1,
      64,
    );
  }
  cyl(0, 3.11, 0, 2.04, 0.13, violet, 2.04, 64);
  cyl(0, 3.22, 0, 1.46, 0.16, plum, 1.46, 48);
  for (let j = 0; j < 4; j++)
    box(0, 0.14 + j * 0.075, 3.35 - j * 0.19, 1.73, 0.13, 0.3, cream);
  box(0, 0.85, 2.46, 1.66, 0.9, 0.38, violet, 0.06);
  box(0, 0.78, 2.68, 0.92, 0.74, 0.075, glass);
  box(0, 1.32, 2.66, 1.84, 0.14, 0.8, gold, 0.055);
  let axis = V(0.98, 0.28, -0.09).normalize(),
    point = (t) => V(0, 4.44, 0).addScaledVector(axis, t);
  bar(point(-0.32), V(-0.14, 3.22, 0.05), 0.26, cream);
  bar(point(-1.74), point(-1.22), 0.46, plum, 0.46, 32);
  bar(point(-1.32), point(-0.54), 0.63, gold, 0.64, 40);
  bar(point(-0.64), point(1.06), 0.64, white, 1.23, 48);
  bar(point(0.93), point(1.18), 1.22, gold, 1.25, 48);
  bar(point(1.18), point(1.195), 1.04, plum, 1.04, 48);
  bar(point(1.19), point(1.48), 0.47, trim, 0.36, 40);
  bar(point(1.48), point(1.5), 0.25, gold, 0.25, 32);
  for (let i = -1; i < 2; i++)
    bar(
      point(1.81).add(V(0, i * 0.55, 0)),
      point(2.24).add(V(0, i * 0.88, 0)),
      0.058,
      gold,
    );
  let n = 0;
  for (let sign of [-1, 1]) {
    for (let j = -7; j <= 7; j += 2) {
      if (Math.abs(j) > 4 || sign === 1)
        tree(sign * 8.53, j, 1.25 + (n++ % 3) * 0.26, n);
      if (Math.abs(j) > 4 || sign === 1)
        tree(j, sign * 8.5, 1.17 + (n++ % 4) * 0.25, n);
    }
    for (let j of [-7, -3, 0, 4, 7]) {
      lamp(sign * 8.88, j);
      lamp(j, sign * 8.88);
    }
  }
  for (let [x, z] of [
    [-6, -3],
    [-5, -3.4],
    [6, -2],
    [5, -2.8],
    [7, -2.6],
    [-5.5, 5.6],
    [-6.4, 6.3],
    [2.5, 6.8],
    [3, 6.2],
  ])
    tree(x, z, 1.6, n++);
  if (!miniature)
    for (let j = -4; j <= 4; j++)
      for (let k = -4; k <= 4; k++) {
        if (Math.abs(j) < 3 && Math.abs(k) < 3) continue;
        let x = j * 5.3,
          z = k * 5.3;
        if (Math.abs(j) === 2 || Math.abs(k) === 2) continue;
        let h = 1 + (((j + 4) * 7 + (k + 4) * 3) % 5) * 0.47;
        box(x, 0.01, z, 5.26, 0.22, 5.26, paving, 0.1);
        box(x, h / 2, z, 3.7, h, 3.6, dark ? "#453951" : "#e5deed", 0.15);
        box(x, h, z, 3.8, 0.15, 3.69, paving, 0.07);
        box(x - 0.65, h + 0.17, z - 0.49, 1.51, 0.26, 1.2, grass, 0.06);
        tree(x + 2.2, z + 1.6, 1.5, n++);
      }
  const geom = mergeGeometries(pieces, false);
  const mesh = new T.Mesh(
    geom,
    new T.MeshStandardMaterial({ vertexColors: true, roughness: 0.74 }),
  );
  pieces.forEach((g) => g.dispose());
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  scene.add(mesh);
  const sun = new T.DirectionalLight(0xfff7ea, dark ? 1.24 : 2.15);
  sun.position.set(-9, 19, 9);
  sun.castShadow = true;
  sun.shadow.mapSize.set(1536, 1536);
  Object.assign(sun.shadow.camera, {
    left: -17,
    right: 17,
    bottom: -17,
    top: 17,
    near: 0.5,
    far: 60,
  });
  sun.shadow.bias = -0.00032;
  sun.shadow.normalBias = 0.035;
  scene.add(sun, new T.HemisphereLight(0xfffaff, 0xbbb2db, dark ? 1.05 : 1.97));
  scene.fog = new T.Fog(dark ? "#30283b" : "#efe9f4", 40, 64);
  return scene;
}
