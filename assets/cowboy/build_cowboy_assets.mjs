// High Noon Cabal — AAA 3D Cowboy Asset Pipeline (Baku / Blender 5.3 Psychoscript)
// Builds sculpted PBR models with exact (0,0,0) origins, exports clean Y-up GLBs,
// verifies exact mm-level contact clearances, and renders 4-angle contact sheet + AAA Cycles Metal hero shot.
//
// Run from the repository root:
//   ba script assets/cowboy/build_cowboy_assets.mjs --params "{\"assets_dir\":\"$PWD/assets/cowboy\"}"

// Absolute path of the directory to write the assets to. Required, because Baku runs this program in
// its own process, where neither this file's location nor the caller's directory is known.
const ROOT = typeof params === "undefined" ? undefined : params?.assets_dir;
if (typeof ROOT !== "string" || !ROOT.startsWith("/")) {
  throw new Error(`params.assets_dir must be the absolute path of assets/cowboy, got ${JSON.stringify(ROOT)}`);
}

await ba.session.reset({ width: 1280, height: 720, fps: 30 });

for (const ob of Array.from(D.objects)) {
  D.objects.remove(ob, { do_unlink: true });
}

// --- Helper: PBR Principled BSDF Material Factory with Procedural Surface Detail ---
function makeMat(name, opts) {
  const mat = D.materials.new({ name });
  mat.use_nodes = true;
  const nt = mat.node_tree;
  const bsdf = nt.nodes.get("Principled BSDF");
  if (bsdf) {
    bsdf.inputs.get("Base Color").default_value = [...opts.color, 1.0];
    bsdf.inputs.get("Metallic").default_value = opts.metallic ?? 0.0;
    bsdf.inputs.get("Roughness").default_value = opts.roughness ?? 0.5;
    if (opts.transmission !== undefined) {
      const tw = bsdf.inputs.get("Transmission Weight");
      if (tw) tw.default_value = opts.transmission;
    }
    if (opts.ior !== undefined) {
      const ior = bsdf.inputs.get("IOR");
      if (ior) ior.default_value = opts.ior;
    }
    if (opts.coat !== undefined) {
      const cw = bsdf.inputs.get("Coat Weight");
      if (cw) cw.default_value = opts.coat;
    }
    if (opts.noiseRough !== undefined) {
      const texCoord = nt.nodes.new("ShaderNodeTexCoord");
      const noise = nt.nodes.new("ShaderNodeTexNoise");
      noise.inputs.get("Scale").default_value = opts.noiseScale ?? 18.0;
      noise.inputs.get("Detail").default_value = 7.0;
      const mapRange = nt.nodes.new("ShaderNodeMapRange");
      mapRange.inputs.get("To Min").default_value = Math.max(0.02, (opts.roughness ?? 0.5) - opts.noiseRough);
      mapRange.inputs.get("To Max").default_value = Math.min(0.98, (opts.roughness ?? 0.5) + opts.noiseRough);
      nt.links.new(texCoord.outputs.get("Object"), noise.inputs.get("Vector"));
      nt.links.new(noise.outputs.get("Fac"), mapRange.inputs.get("Value"));
      nt.links.new(mapRange.outputs.get("Result"), bsdf.inputs.get("Roughness"));

      if (opts.colorVar !== undefined) {
        const mix = nt.nodes.new("ShaderNodeMix");
        mix.data_type = "RGBA";
        mix.inputs.get("Factor").default_value = opts.colorVar;
        mix.inputs.get("A").default_value = [...opts.color, 1.0];
        const dark = opts.color.map(c => Math.max(0.0, c * 0.52));
        mix.inputs.get("B").default_value = [...dark, 1.0];
        nt.links.new(noise.outputs.get("Fac"), mix.inputs.get("Factor"));
        nt.links.new(mix.outputs.get("Result"), bsdf.inputs.get("Base Color"));
      }
      if (opts.bumpStrength !== undefined) {
        const bump = nt.nodes.new("ShaderNodeBump");
        bump.inputs.get("Strength").default_value = opts.bumpStrength;
        bump.inputs.get("Distance").default_value = 0.012;
        nt.links.new(noise.outputs.get("Fac"), bump.inputs.get("Height"));
        nt.links.new(bump.outputs.get("Normal"), bsdf.inputs.get("Normal"));
      }
    }
  }
  return mat;
}

const MAT = {
  bluedSteel: makeMat("BluedSteel", { color: [0.09, 0.11, 0.16], metallic: 0.94, roughness: 0.22, noiseRough: 0.05, noiseScale: 30 }),
  brightSteel: makeMat("BrightSteel", { color: [0.56, 0.59, 0.64], metallic: 0.96, roughness: 0.15, noiseRough: 0.04, noiseScale: 36 }),
  agedBrass: makeMat("AgedBrass", { color: [0.78, 0.55, 0.18], metallic: 0.93, roughness: 0.25, noiseRough: 0.07, noiseScale: 24 }),
  walnutGrip: makeMat("WalnutGrip", { color: [0.24, 0.10, 0.04], metallic: 0.0, roughness: 0.38, coat: 0.30, noiseRough: 0.09, noiseScale: 16, colorVar: 0.45, bumpStrength: 0.08 }),
  amberGlass: makeMat("AmberGlass", { color: [0.74, 0.28, 0.03], metallic: 0.0, roughness: 0.05, transmission: 0.90, ior: 1.52, coat: 0.5 }),
  emeraldGlass: makeMat("EmeraldGlass", { color: [0.05, 0.48, 0.18], metallic: 0.0, roughness: 0.05, transmission: 0.90, ior: 1.52, coat: 0.5 }),
  rubyGlass: makeMat("RubyGlass", { color: [0.78, 0.05, 0.12], metallic: 0.0, roughness: 0.04, transmission: 0.90, ior: 1.54, coat: 0.6 }),
  cork: makeMat("Cork", { color: [0.52, 0.36, 0.20], metallic: 0.0, roughness: 0.88, noiseRough: 0.08, noiseScale: 45, bumpStrength: 0.15 }),
  parchment: makeMat("ParchmentLabel", { color: [0.76, 0.66, 0.46], metallic: 0.0, roughness: 0.80, noiseRough: 0.08, noiseScale: 24, colorVar: 0.25 }),
  waxRed: makeMat("WaxRed", { color: [0.58, 0.05, 0.06], metallic: 0.0, roughness: 0.28, coat: 0.25 }),
  goldFoil: makeMat("GoldFoil", { color: [0.88, 0.66, 0.18], metallic: 0.96, roughness: 0.18 }),
  weatheredWood: makeMat("WeatheredWood", { color: [0.22, 0.13, 0.07], metallic: 0.0, roughness: 0.82, noiseRough: 0.12, noiseScale: 11, colorVar: 0.50, bumpStrength: 0.22 }),
  barrelOak: makeMat("BarrelOak", { color: [0.30, 0.17, 0.08], metallic: 0.0, roughness: 0.74, noiseRough: 0.10, noiseScale: 14, colorVar: 0.45, bumpStrength: 0.18 }),
  ironHoop: makeMat("IronHoop", { color: [0.11, 0.11, 0.12], metallic: 0.88, roughness: 0.44, noiseRough: 0.08, noiseScale: 22 }),
  cactusGreen: makeMat("CactusGreen", { color: [0.14, 0.28, 0.11], metallic: 0.0, roughness: 0.72, noiseRough: 0.08, noiseScale: 16, colorVar: 0.35, bumpStrength: 0.12 }),
  mesaRed: makeMat("MesaRed", { color: [0.46, 0.18, 0.09], metallic: 0.0, roughness: 0.90, noiseRough: 0.09, noiseScale: 3.5, colorVar: 0.55, bumpStrength: 0.30 }),
  desertSand: makeMat("DesertSand", { color: [0.48, 0.30, 0.16], metallic: 0.0, roughness: 0.92, noiseRough: 0.08, noiseScale: 6.0, colorVar: 0.40, bumpStrength: 0.20 }),
};

// --- Helper: Lathe Mesh Builder (Revolved Profile around Z axis) ---
async function buildLatheObject(name, profileZR, segs, mat, col, smooth = true, wobble = 0.0) {
  const mesh = D.meshes.new(name + "_Mesh");
  const ob = D.objects.new(name, mesh);
  col.objects.link(ob);

  const rings = profileZR.length;
  const positions = [];
  const faceVertices = [];
  const faceSizes = [];

  for (let i = 0; i < rings; i++) {
    const [z, r] = profileZR[i];
    for (let s = 0; s < segs; s++) {
      const a = (s / segs) * Math.PI * 2;
      const rw = wobble > 0.0 ? r * (1.0 + wobble * Math.sin(a * 3.0 + i * 1.1) * Math.cos(a * 2.0 - i * 0.7)) : r;
      positions.push(Math.cos(a) * rw, Math.sin(a) * rw, z);
    }
  }
  const bottomCenterIdx = rings * segs;
  positions.push(0, 0, profileZR[0][0]);
  const topCenterIdx = bottomCenterIdx + 1;
  positions.push(0, 0, profileZR[rings - 1][0]);

  for (let i = 0; i < rings - 1; i++) {
    for (let s = 0; s < segs; s++) {
      const sNext = (s + 1) % segs;
      const v0 = i * segs + s;
      const v1 = i * segs + sNext;
      const v2 = (i + 1) * segs + sNext;
      const v3 = (i + 1) * segs + s;
      faceVertices.push(v0, v1, v2, v3);
      faceSizes.push(4);
    }
  }
  for (let s = 0; s < segs; s++) {
    const sNext = (s + 1) % segs;
    faceVertices.push(bottomCenterIdx, sNext, s);
    faceSizes.push(3);
  }
  const topRing = (rings - 1) * segs;
  for (let s = 0; s < segs; s++) {
    const sNext = (s + 1) % segs;
    faceVertices.push(topCenterIdx, topRing + s, topRing + sNext);
    faceSizes.push(3);
  }

  await bulk.mesh_upload({
    object: ob.name,
    positions: new Float32Array(positions),
    face_vertices: new Int32Array(faceVertices),
    face_sizes: new Int32Array(faceSizes),
  });
  ob.data.materials.append(mat);
  for (const poly of ob.data.polygons) poly.use_smooth = smooth;
  return ob;
}

function addBox(name, size, loc, rot, mat, col, bevelW = 0.0) {
  bpy.ops.mesh.primitive_cube_add({ size: 1.0, location: loc, rotation: rot });
  const ob = C.active_object;
  ob.name = name;
  ob.scale = size;
  bpy.ops.object.transform_apply({ location: true, rotation: true, scale: true });
  if (bevelW > 0.0) {
    const bv = ob.modifiers.new({ name: "Bevel", type: "BEVEL" });
    bv.width = bevelW;
    bv.segments = 2;
    bpy.ops.object.modifier_apply({ modifier: "Bevel" });
    for (const poly of ob.data.polygons) poly.use_smooth = true;
  }
  ob.data.materials.append(mat);
  for (const c of Array.from(ob.users_collection)) c.objects.unlink(ob);
  col.objects.link(ob);
  return ob;
}

function addCyl(name, radius, depth, verts, loc, rot, mat, col) {
  bpy.ops.mesh.primitive_cylinder_add({ vertices: verts, radius, depth, location: loc, rotation: rot });
  const ob = C.active_object;
  ob.name = name;
  bpy.ops.object.transform_apply({ location: true, rotation: true, scale: true });
  ob.data.materials.append(mat);
  for (const poly of ob.data.polygons) poly.use_smooth = true;
  for (const c of Array.from(ob.users_collection)) c.objects.unlink(ob);
  col.objects.link(ob);
  return ob;
}

// Joins all meshes in a collection while preserving exact world origin (0, 0, 0)!
function joinCollectionAtOrigin(col, targetName) {
  const objs = Array.from(col.objects).filter(o => o.type === "MESH");
  if (objs.length === 0) return null;
  bpy.ops.object.select_all({ action: "DESELECT" });
  for (const o of objs) {
    o.select_set(true);
  }
  C.view_layer.objects.active = objs[0];
  // Ensure EVERY piece has its transform baked to world (0,0,0) before join!
  bpy.ops.object.transform_apply({ location: true, rotation: true, scale: true });
  if (objs.length > 1) {
    bpy.ops.object.join({});
  }
  const merged = C.active_object;
  merged.name = targetName;
  merged.location = [0, 0, 0];
  merged.rotation_euler = [0, 0, 0];
  merged.scale = [1, 1, 1];
  return merged;
}

function makeCol(name) {
  const c = D.collections.new(name);
  C.scene.collection.children.link(c);
  return c;
}

// =========================================================================
// 1. WHISKEY BOTTLE (Amber Saloon Classic — height 0.34m, base z = 0)
// =========================================================================
const colWhiskey = makeCol("Asset_WhiskeyBottle");
await buildLatheObject("Whiskey_Glass", [
  [0.000, 0.044],
  [0.010, 0.048],
  [0.180, 0.048],
  [0.205, 0.044],
  [0.228, 0.032],
  [0.246, 0.018],
  [0.296, 0.017],
  [0.304, 0.022],
  [0.318, 0.022],
  [0.324, 0.016],
], 16, MAT.amberGlass, colWhiskey);

await buildLatheObject("Whiskey_Label", [
  [0.058, 0.0492],
  [0.158, 0.0492],
], 16, MAT.parchment, colWhiskey);

await buildLatheObject("Whiskey_Cork", [
  [0.312, 0.014],
  [0.340, 0.016],
  [0.345, 0.013],
], 12, MAT.cork, colWhiskey);

const whiskeyObj = joinCollectionAtOrigin(colWhiskey, "WhiskeyBottle");

// =========================================================================
// 2. EMERALD BOTTLE (Tall Cactus-Gin — height 0.38m, base z = 0)
// =========================================================================
const colEmerald = makeCol("Asset_EmeraldBottle");
await buildLatheObject("Emerald_Glass", [
  [0.000, 0.039],
  [0.010, 0.042],
  [0.215, 0.042],
  [0.238, 0.039],
  [0.264, 0.021],
  [0.338, 0.016],
  [0.346, 0.021],
  [0.360, 0.021],
  [0.365, 0.015],
], 16, MAT.emeraldGlass, colEmerald);

await buildLatheObject("Emerald_Label", [
  [0.075, 0.0432],
  [0.190, 0.0432],
], 16, MAT.parchment, colEmerald);

await buildLatheObject("Emerald_WaxSeal", [
  [0.320, 0.0178],
  [0.362, 0.0222],
  [0.376, 0.0170],
], 14, MAT.waxRed, colEmerald);

const emeraldObj = joinCollectionAtOrigin(colEmerald, "EmeraldBottle");

// =========================================================================
// 3. RUBY BOTTLE (Bonus Saloon Decanter — height 0.33m, wide bulbous belly)
// =========================================================================
const colRuby = makeCol("Asset_RubyBottle");
await buildLatheObject("Ruby_Glass", [
  [0.000, 0.046],
  [0.014, 0.058],
  [0.072, 0.068],
  [0.138, 0.065],
  [0.185, 0.046],
  [0.212, 0.020],
  [0.268, 0.019],
  [0.280, 0.027],
  [0.294, 0.025],
], 16, MAT.rubyGlass, colRuby);

await buildLatheObject("Ruby_GoldSeal", [
  [0.208, 0.0215],
  [0.246, 0.0205],
], 14, MAT.goldFoil, colRuby);

await buildLatheObject("Ruby_Stopper", [
  [0.288, 0.015],
  [0.308, 0.024],
  [0.324, 0.020],
  [0.332, 0.010],
], 14, MAT.agedBrass, colRuby);

const rubyObj = joinCollectionAtOrigin(colRuby, "RubyBottle");

// =========================================================================
// 4. COLT PEACEMAKER .45 REVOLVER (Origin at cylinder center, barrel along +Y!)
// =========================================================================
const colRevolver = makeCol("Asset_Revolver");
const PI = Math.PI;
addCyl("Rev_Barrel", 0.012, 0.215, 8, [0, 0.135, 0.032], [PI / 2, 0, 0], MAT.bluedSteel, colRevolver);
addCyl("Rev_MuzzleCrown", 0.0132, 0.009, 12, [0, 0.242, 0.032], [PI / 2, 0, 0], MAT.brightSteel, colRevolver);
addCyl("Rev_EjectorTube", 0.0068, 0.155, 10, [0.0085, 0.115, 0.016], [PI / 2, 0, 0], MAT.bluedSteel, colRevolver);
addBox("Rev_FrontSight", [0.0038, 0.020, 0.016], [0, 0.228, 0.049], [0.22, 0, 0], MAT.agedBrass, colRevolver, 0.0008);
addBox("Rev_TopStrap", [0.019, 0.092, 0.011], [0, 0.006, 0.045], [0, 0, 0], MAT.bluedSteel, colRevolver, 0.0022);
addBox("Rev_FrameBottom", [0.023, 0.088, 0.023], [0, 0.003, -0.008], [0, 0, 0], MAT.bluedSteel, colRevolver, 0.0028);
addCyl("Rev_RecoilShield", 0.025, 0.019, 18, [0, -0.037, 0.018], [PI / 2, 0, 0], MAT.bluedSteel, colRevolver);
addCyl("Rev_Cylinder", 0.0235, 0.050, 18, [0, 0.004, 0.020], [PI / 2, 0, 0], MAT.brightSteel, colRevolver);
for (let k = 0; k < 6; k++) {
  const a = (k / 6) * PI * 2 + PI / 6;
  const cx = Math.cos(a) * 0.014;
  const cz = 0.020 + Math.sin(a) * 0.014;
  addCyl(`Rev_Bullet_${k}`, 0.0054, 0.009, 10, [cx, -0.022, cz], [PI / 2, 0, 0], MAT.agedBrass, colRevolver);
}
addBox("Rev_HammerBody", [0.0095, 0.030, 0.030], [0, -0.053, 0.037], [-0.42, 0, 0], MAT.brightSteel, colRevolver, 0.0018);
addBox("Rev_HammerSpur", [0.012, 0.022, 0.008], [0, -0.070, 0.052], [-0.25, 0, 0], MAT.agedBrass, colRevolver, 0.0015);
addBox("Rev_GuardFront", [0.011, 0.008, 0.029], [0, 0.021, -0.028], [0.25, 0, 0], MAT.agedBrass, colRevolver, 0.0016);
addBox("Rev_GuardBottom", [0.011, 0.046, 0.007], [0, -0.002, -0.042], [0, 0, 0], MAT.agedBrass, colRevolver, 0.0016);
addBox("Rev_GuardBack", [0.011, 0.008, 0.027], [0, -0.025, -0.028], [-0.25, 0, 0], MAT.agedBrass, colRevolver, 0.0016);
addBox("Rev_Trigger", [0.0055, 0.0075, 0.021], [0, -0.006, -0.025], [-0.35, 0, 0], MAT.brightSteel, colRevolver, 0.0012);
addBox("Rev_GripUpper", [0.028, 0.036, 0.064], [0, -0.058, -0.033], [0.38, 0, 0], MAT.walnutGrip, colRevolver, 0.0065);
addBox("Rev_GripLower", [0.031, 0.040, 0.060], [0, -0.080, -0.078], [0.46, 0, 0], MAT.walnutGrip, colRevolver, 0.0070);
addBox("Rev_BackStrap", [0.015, 0.011, 0.118], [0, -0.083, -0.053], [0.42, 0, 0], MAT.agedBrass, colRevolver, 0.0025);
addBox("Rev_ButtCap", [0.028, 0.042, 0.011], [0, -0.094, -0.106], [0.46, 0, 0], MAT.agedBrass, colRevolver, 0.0025);

const revolverObj = joinCollectionAtOrigin(colRevolver, "Revolver");

// =========================================================================
// 5. SALOON OAK BARREL (Origin at base center z = 0, top exact z = 0.90m)
// =========================================================================
const colBarrel = makeCol("Asset_SaloonBarrel");
await buildLatheObject("Barrel_Body", [
  [0.00, 0.24],
  [0.08, 0.268],
  [0.25, 0.296],
  [0.45, 0.310],
  [0.65, 0.296],
  [0.82, 0.268],
  [0.90, 0.24],
], 16, MAT.barrelOak, colBarrel);

for (const [idx, [hz, hr]] of [[0, [0.10, 0.276]], [1, [0.30, 0.305]], [2, [0.60, 0.305]], [3, [0.80, 0.276]]]) {
  await buildLatheObject(`Barrel_Hoop_${idx}`, [
    [hz - 0.022, hr],
    [hz + 0.022, hr],
  ], 16, MAT.ironHoop, colBarrel);
}
const barrelObj = joinCollectionAtOrigin(colBarrel, "SaloonBarrel");

// =========================================================================
// 6. WEATHERED TIMBER SHOOTING FENCE (Centered at x = 0, base z = 0, top exact z = 1.00m!)
// =========================================================================
const colFence = makeCol("Asset_TimberFence");
addBox("Fence_PostL", [0.16, 0.16, 1.02], [-2.15, 0, 0.51], [0, 0, 0], MAT.weatheredWood, colFence, 0.012);
addBox("Fence_PostC", [0.16, 0.16, 0.96], [0.00, 0, 0.48], [0, 0, 0], MAT.weatheredWood, colFence, 0.012);
addBox("Fence_PostR", [0.16, 0.16, 1.02], [2.15, 0, 0.51], [0, 0, 0], MAT.weatheredWood, colFence, 0.012);
// Top bottle shelf plank (top surface EXACTLY at z = 1.00m!)
addBox("Fence_TopRail", [4.60, 0.26, 0.08], [0, 0, 0.96], [0, 0, 0], MAT.barrelOak, colFence, 0.008);
addBox("Fence_MidRail", [4.45, 0.10, 0.12], [0, 0, 0.46], [0, 0, 0], MAT.weatheredWood, colFence, 0.008);
addBox("Fence_BracketL", [0.18, 0.28, 0.03], [-2.15, 0, 0.96], [0, 0, 0], MAT.ironHoop, colFence, 0.003);
addBox("Fence_BracketR", [0.18, 0.28, 0.03], [2.15, 0, 0.96], [0, 0, 0], MAT.ironHoop, colFence, 0.003);
const fenceObj = joinCollectionAtOrigin(colFence, "TimberFence");

// =========================================================================
// 7. SONORAN SAGUARO CACTUS (Base exact z = 0, height 3.2m)
// =========================================================================
const colCactus = makeCol("Asset_SaguaroCactus");
await buildLatheObject("Cactus_Trunk", [
  [0.00, 0.20],
  [0.40, 0.22],
  [2.80, 0.18],
  [3.05, 0.14],
  [3.20, 0.04],
], 12, MAT.cactusGreen, colCactus);
addCyl("Cactus_ArmL_Horiz", 0.11, 0.55, 10, [-0.36, 0, 1.45], [0, PI / 2, 0], MAT.cactusGreen, colCactus);
addCyl("Cactus_ArmL_Vert", 0.115, 0.95, 10, [-0.62, 0, 1.92], [0, 0, 0], MAT.cactusGreen, colCactus);
addCyl("Cactus_ArmR_Horiz", 0.105, 0.50, 10, [0.34, 0, 1.85], [0, PI / 2, 0], MAT.cactusGreen, colCactus);
addCyl("Cactus_ArmR_Vert", 0.11, 0.85, 10, [0.58, 0, 2.28], [0, 0, 0], MAT.cactusGreen, colCactus);
const cactusObj = joinCollectionAtOrigin(colCactus, "SaguaroCactus");

// =========================================================================
// 8. MONUMENT VALLEY STRATIFIED DESERT MESA (Flat-topped faceted rock cliffs!)
// =========================================================================
const colMesa = makeCol("Asset_DesertMesa");
await buildLatheObject("Mesa_Butte", [
  [0.0, 6.2],
  [0.5, 5.2],
  [1.0, 4.4],
  [1.5, 4.0],
  [2.0, 3.3],
  [2.4, 3.1],
  [2.9, 2.7],
  [3.4, 2.6],
  [3.9, 2.45],
  [4.4, 2.38],
  [4.8, 2.25],
], 28, MAT.mesaRed, colMesa, false, 0.12);
const mesaObj = joinCollectionAtOrigin(colMesa, "DesertMesa");

// =========================================================================
// EXPORT CLEAN INDIVIDUAL Y-UP GLB ASSETS AT EXACT (0, 0, 0) ORIGIN
// =========================================================================
const exports = {};
const assetList = [
  ["whiskey_bottle.glb", whiskeyObj],
  ["emerald_bottle.glb", emeraldObj],
  ["ruby_bottle.glb", rubyObj],
  ["revolver.glb", revolverObj],
  ["saloon_barrel.glb", barrelObj],
  ["timber_fence.glb", fenceObj],
  ["saguaro_cactus.glb", cactusObj],
  ["desert_mesa.glb", mesaObj],
];

for (const [filename, ob] of assetList) {
  ob.location = [0, 0, 0];
  ob.rotation_euler = [0, 0, 0];
  C.view_layer.update();
  exports[filename] = await ba.export.glb({
    path: `${ROOT}/${filename}`,
    objects: [ob.name],
  });
}

// =========================================================================
// STAGE HERO WESTERN SHOOTING RANGE SCENE FOR AAA CYCLES METAL GPU RENDER
// =========================================================================
const colStage = makeCol("Stage_HeroRange");

bpy.ops.mesh.primitive_plane_add({ size: 120.0, location: [0, 20, 0] });
const ground = C.active_object;
ground.name = "DesertGround";
ground.data.materials.append(MAT.desertSand);
for (const c of Array.from(ground.users_collection)) c.objects.unlink(ground);
colStage.objects.link(ground);

// Timber Fence centered at y = 4.2m, z = 0!
fenceObj.location = [0, 4.2, 0];

// Bottles sitting FLUSH ON the fence top shelf (z = 1.00m)!
whiskeyObj.location = [-1.40, 4.2, 1.00];
emeraldObj.location = [0.00, 4.2, 1.00];
rubyObj.location = [1.40, 4.2, 1.00];

function cloneAt(src, name, loc, rotZ, scale = [1, 1, 1]) {
  const cp = src.copy();
  cp.data = src.data;
  cp.name = name;
  cp.location = loc;
  cp.rotation_euler = [0, 0, rotZ];
  cp.scale = scale;
  colStage.objects.link(cp);
  return cp;
}

cloneAt(whiskeyObj, "Whiskey_Extra1", [-0.70, 4.2, 1.00], 0.4);
cloneAt(emeraldObj, "Emerald_Extra1", [0.70, 4.2, 1.00], -0.3);

// Flanking Oak Barrels at y = 4.1m, z = 0 + bonus bottles sitting flush at z = 0.90m!
barrelObj.location = [-2.75, 4.1, 0];
cloneAt(whiskeyObj, "Whiskey_OnBarrelL", [-2.75, 4.1, 0.90], 0.5);
cloneAt(barrelObj, "SaloonBarrel_R", [2.75, 4.1, 0], 0.8);
cloneAt(rubyObj, "Ruby_OnBarrelR", [2.75, 4.1, 0.90], 0.2);

// Distant Saguaro Cacti & Monument Valley Mesas framing the horizon cleanly!
cactusObj.location = [-5.2, 10.5, 0];
cloneAt(cactusObj, "Saguaro_R", [5.8, 12.0, 0], 1.3);
mesaObj.location = [-13.5, 34.0, 0];
mesaObj.scale = [2.2, 1.8, 2.2];
cloneAt(mesaObj, "DesertMesa_R", [15.5, 38.0, 0], 0.8, [2.6, 2.0, 2.5]);
cloneAt(mesaObj, "DesertMesa_Far", [1.5, 52.0, 0], 1.7, [3.2, 2.2, 1.8]);

// Hero Colt Peacemaker in first-person right-hand aim!
revolverObj.location = [0.22, 0.68, 1.21];
revolverObj.rotation_euler = [0.02, -0.05, 0.08];

// --- AAA Golden-Hour Physical Sunset Sky (Properly Exposed!) ---
const world = D.worlds.new("HighNoonSunset");
C.scene.world = world;
world.use_nodes = true;
const wnt = world.node_tree;
wnt.nodes.clear();
const wOut = wnt.nodes.new("ShaderNodeOutputWorld");
const wBg = wnt.nodes.new("ShaderNodeBackground");
const wSky = wnt.nodes.new("ShaderNodeTexSky");
wSky.sky_type = "MULTIPLE_SCATTERING";
wSky.sun_disc = true;
wSky.sun_elevation = 0.095; // Dramatic golden hour sunset (~5.5 deg)
wSky.sun_rotation = 2.25;   // Rich raking backlight/sidelight through glass bottles!
wSky.air_density = 1.8;
wSky.dust_density = 3.2;    // Warm golden Western haze!
wBg.inputs.get("Strength").default_value = 0.14;
wnt.links.new(wSky.outputs.get("Color"), wBg.inputs.get("Color"));
wnt.links.new(wBg.outputs.get("Background"), wOut.inputs.get("Surface"));

// Subtle warm gun-rim accent light so the blued steel & brass glint in foreground!
const rimData = D.lights.new({ name: "GoldenRim", type: "AREA" });
rimData.energy = 28.0;
rimData.color = [1.0, 0.72, 0.36];
rimData.size = 1.6;
const rimOb = D.objects.new("GoldenRim", rimData);
colStage.objects.link(rimOb);
rimOb.location = [-1.4, 0.2, 2.2];
rimOb.rotation_euler = Vector([0.2, 0.9, 1.2]).sub(rimOb.location).to_track_quat("-Z", "Y").to_euler();

// Main Hero Camera (First-Person Cowboy Shooter View)
const camData = D.cameras.new("HeroCam");
camData.lens = 34.0;
const camOb = D.objects.new("HeroCam", camData);
colStage.objects.link(camOb);
camOb.location = [0.0, 0.0, 1.36];
camOb.rotation_euler = Vector([0.0, 4.2, 1.12]).sub(camOb.location).to_track_quat("-Z", "Y").to_euler();
C.scene.camera = camOb;

// Configure Cycles Metal GPU + AgX Filmic Punchy Sunset Exposure
C.scene.render.engine = "CYCLES";
C.scene.cycles.device = "GPU";
C.scene.cycles.samples = 64;
C.scene.cycles.use_denoising = true;
C.scene.render.resolution_x = 1280;
C.scene.render.resolution_y = 720;
C.scene.view_settings.view_transform = "AgX";
C.scene.view_settings.look = "AgX - Medium High Contrast";
C.scene.view_settings.exposure = -1.2;

C.view_layer.update();

// Verify mm-exact grounding contacts!
const whiskeyClearance = await ba.spatial.clearance({ a: "WhiskeyBottle", b: "TimberFence" });
const barrelClearance = await ba.spatial.clearance({ a: "SaloonBarrel", b: "DesertGround" });
const fenceClearance = await ba.spatial.clearance({ a: "TimberFence", b: "DesertGround" });

await ba.session.save({ path: `${ROOT}/cowboy_range.blend` });

const sheet = await ba.render.contact_sheet({
  path: `${ROOT}/contact_sheet.png`,
  preset: "workbench",
  tile_width: 480,
  tile_height: 320,
  views: [
    { label: "FPS View", location: [0.0, 0.0, 1.36], target: [0.0, 4.2, 1.12], lens: 40 },
    { label: "Peacemaker Close", location: [-0.08, 0.44, 1.30], target: [0.22, 0.72, 1.21], lens: 55 },
    { label: "Bottles & Fence", location: [0.0, 2.35, 1.22], target: [0.0, 4.2, 1.12], lens: 48 },
    { label: "Range Overview", location: [-5.2, -1.2, 3.4], target: [0.0, 4.2, 1.0], lens: 35 },
  ],
});

const heroStill = await ba.render.frame({
  path: `${ROOT}/hero_cycles.png`,
  device: "GPU",
});

return {
  exports,
  whiskeyClearance,
  barrelClearance,
  fenceClearance,
  sheetPath: sheet.path,
  heroPath: heroStill.path,
  heroDevice: heroStill.device,
  heroStats: heroStill.stats,
};
