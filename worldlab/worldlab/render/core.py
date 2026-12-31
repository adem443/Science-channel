"""Blender/Cycles foundation: scene, materials with built-in aerial haze, camera, resumable frame loop."""
import math, os, time
from pathlib import Path
import bpy, bmesh
import numpy as np
from mathutils import Vector, noise

UP = Vector((0, 0, 1))
smooth = lambda a, b, x: (lambda t: t * t * (3 - 2 * t))(np.clip((x - a) / (b - a), 0, 1))
lerp = lambda a, b, t: a + (b - a) * t


def hexc(h, a=1.0):
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(((x + .055) / 1.055) ** 2.4 if x > .04045 else x / 12.92 for x in c) + (a,)


def reset(w=1920, h=1080, spp=16, look="AgX - Medium High Contrast", exposure=0.35, fps=30):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    s.render.engine = "CYCLES"
    c = s.cycles
    c.device = "CPU"; c.samples = spp; c.use_adaptive_sampling = True; c.adaptive_threshold = .04; c.adaptive_min_samples = max(4, spp // 2)
    c.use_light_tree = False; c.max_bounces = 3; c.diffuse_bounces = 2; c.glossy_bounces = 1; c.transmission_bounces = 2; c.transparent_max_bounces = 6; c.volume_bounces = 0
    c.sample_clamp_indirect = 3; c.sample_clamp_direct = 12; c.caustics_reflective = c.caustics_refractive = False
    c.use_denoising = True; c.denoiser = "OPENIMAGEDENOISE"; c.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    for k, v in (("denoising_prefilter", "FAST"), ("denoising_quality", "BALANCED")):
        try: setattr(c, k, v)
        except Exception: pass
    s.render.use_persistent_data = True
    s.render.resolution_x, s.render.resolution_y, s.render.resolution_percentage = w, h, 100
    s.render.fps = fps
    s.render.image_settings.file_format = "PNG"; s.render.image_settings.compression = 15
    s.view_settings.view_transform = "AgX"
    try: s.view_settings.look = look
    except Exception: pass
    s.view_settings.exposure = exposure
    return s


# ------------------------------------------------------------------ materials
class Haze:
    color = (.55, .68, .82, 1); density = 0.0; strength = 1.0


class M:
    """Tiny node-graph builder."""
    def __init__(self, name):
        self.m = bpy.data.materials.new(name); self.m.use_nodes = True
        self.t = self.m.node_tree; self.t.nodes.clear()

    def n(self, typ, inputs=None, **props):
        nd = self.t.nodes.new(typ)
        for k, v in props.items():
            setattr(nd, k, v)
        for k, v in (inputs or {}).items():
            sock = nd.inputs[k]
            if isinstance(v, bpy.types.NodeSocket): self.t.links.new(v, sock)
            else: sock.default_value = v
        return nd

    def math(self, op, a, b=0.0, clamp=False):
        return self.n("ShaderNodeMath", {0: a, 1: b}, operation=op, use_clamp=clamp).outputs[0]

    def mix(self, f, a, b, mode="MIX"):
        nd = self.n("ShaderNodeMix", data_type="RGBA", blend_type=mode)
        cols = [i for i in nd.inputs if i.type == "RGBA"]
        for s, v in ((nd.inputs[0], f), (cols[0], a), (cols[1], b)):
            if isinstance(v, bpy.types.NodeSocket): self.t.links.new(v, s)
            else: s.default_value = v
        return [o for o in nd.outputs if o.type == "RGBA"][0]

    def noise(self, scale, detail=3, coord=None, w=None, rough=.55):
        nd = self.n("ShaderNodeTexNoise", {"Scale": scale, "Detail": detail, "Roughness": rough})
        if w is not None:
            nd.noise_dimensions = "4D"
            if isinstance(w, bpy.types.NodeSocket): self.t.links.new(w, nd.inputs["W"])
            else: nd.inputs["W"].default_value = w
        self.t.links.new(coord or self.pos(), nd.inputs["Vector"])
        return nd.outputs[0]

    def pos(self): return self.n("ShaderNodeNewGeometry").outputs["Position"]
    def obj(self): return self.n("ShaderNodeTexCoord").outputs["Object"]
    def rand(self): return self.n("ShaderNodeObjectInfo").outputs["Random"]
    def attr(self, name, kind="GEOMETRY"): return self.n("ShaderNodeAttribute", attribute_name=name, attribute_type=kind)
    def ramp(self, f, a, b): return self.n("ShaderNodeMapRange", {0: f, 1: a, 2: b}, clamp=True).outputs[0]
    def bump(self, h, strength=.3, dist=.1): return self.n("ShaderNodeBump", {"Height": h, "Strength": strength, "Distance": dist}).outputs[0]
    def value(self, name, v=0.0):
        nd = self.n("ShaderNodeValue"); nd.name = name; nd.outputs[0].default_value = v; return nd.outputs[0]

    def bsdf(self, color, rough=.8, normal=None, sss=0.0, metallic=0.0, spec=.3, emit=None, emit_s=None, transl=0.0, coat=0.0):
        i = {"Base Color": color, "Roughness": rough, "Metallic": metallic, "Specular IOR Level": spec, "Coat Weight": coat}
        if normal is not None: i["Normal"] = normal
        if sss: i.update({"Subsurface Weight": sss, "Subsurface Scale": .03})
        if emit is not None: i.update({"Emission Color": emit, "Emission Strength": emit_s})
        out = self.n("ShaderNodeBsdfPrincipled", i).outputs[0]
        if transl:
            tr = self.n("ShaderNodeBsdfTranslucent", {"Color": color}).outputs[0]
            out = self.n("ShaderNodeMixShader", {0: transl, 1: out, 2: tr}).outputs[0]
        return out

    def done(self, shader, haze=True):
        if haze and Haze.density > 0:
            d = self.n("ShaderNodeCameraData").outputs["View Distance"]
            f = self.math("SUBTRACT", 1.0, self.math("EXPONENT", self.math("MULTIPLY", d, -Haze.density)))
            lp = self.n("ShaderNodeLightPath").outputs["Is Camera Ray"]
            f = self.math("MULTIPLY", f, lp)
            em = self.n("ShaderNodeEmission", {"Color": Haze.color, "Strength": Haze.strength}).outputs[0]
            shader = self.n("ShaderNodeMixShader", {0: f, 1: shader, 2: em}).outputs[0]
        o = self.n("ShaderNodeOutputMaterial"); self.t.links.new(shader, o.inputs[0])
        self.m.cycles.emission_sampling = "NONE"      # glow is seen, real light comes from lamps: huge speed-up
        return self.m


def plain(name, color, rough=.8, var=.12, bump=.0, bscale=20, **k):
    m = M(name); c = hexc(color) if isinstance(color, str) else color
    n = m.noise(bscale, 3, m.obj())
    v = m.n("ShaderNodeHueSaturation", {"Color": c, "Value": m.math("ADD", 1 - var, m.math("ADD", m.math("MULTIPLY", m.rand(), var), m.math("MULTIPLY", n, var * 1.5)))}).outputs[0]
    return m.done(m.bsdf(v, rough, m.bump(n, bump, .05) if bump else None, **k))


def glow(name, color, strength):
    m = M(name); return m.done(m.n("ShaderNodeEmission", {"Color": hexc(color), "Strength": strength}).outputs[0], haze=False)


# ------------------------------------------------------------------ mesh helpers
def mesh_from(verts, faces, name="m", mats=(), mat_idx=None, smooth_=False):
    me = bpy.data.meshes.new(name); me.from_pydata([tuple(v) for v in verts], [], faces)
    for m in mats: me.materials.append(m)
    if mat_idx is not None: me.polygons.foreach_set("material_index", np.asarray(mat_idx, np.int32))
    if smooth_: me.polygons.foreach_set("use_smooth", np.ones(len(me.polygons), bool))
    me.update(); return me


def obj(me, name=None, loc=(0, 0, 0), coll=None):
    o = bpy.data.objects.new(name or me.name, me); o.location = loc
    (coll or bpy.context.scene.collection).objects.link(o); return o


class Build:
    """Accumulates primitives with material slots into one mesh."""
    def __init__(self, seed=0):
        self.bm = bmesh.new(); self.rng = np.random.default_rng(seed)

    def _fin(self, verts, mat, smooth_, T=None):
        if T is not None: bmesh.ops.transform(self.bm, matrix=T, verts=verts)
        for f in {f for v in verts for f in v.link_faces}:
            f.material_index = mat; f.smooth = smooth_
        return verts

    def ico(self, c, r, mat=0, sub=2, scale=(1, 1, 1), jitter=0.0, freq=2.0, smooth_=True, seed=0):
        v = bmesh.ops.create_icosphere(self.bm, subdivisions=sub, radius=1)["verts"]
        for p in v:
            k = 1 + (jitter * noise.noise(p.co * freq + Vector((seed * 7.1, 0, 0))) * 2 if jitter else 0)
            p.co = Vector((p.co.x * scale[0] * r * k + c[0], p.co.y * scale[1] * r * k + c[1], p.co.z * scale[2] * r * k + c[2]))
        return self._fin(v, mat, smooth_)

    def tube(self, pts, radii, mat=0, seg=8, smooth_=True, cap=True):
        rings = []
        for i, p in enumerate(pts):
            p = Vector(p); d = (Vector(pts[min(i + 1, len(pts) - 1)]) - Vector(pts[max(i - 1, 0)])).normalized()
            a = d.cross(Vector((1, 0, 0)) if abs(d.x) < .8 else Vector((0, 1, 0))).normalized(); b = d.cross(a)
            rings.append([self.bm.verts.new(p + (a * math.cos(2 * math.pi * k / seg) + b * math.sin(2 * math.pi * k / seg)) * radii[i]) for k in range(seg)])
        fs = [self.bm.faces.new((r0[k], r0[(k + 1) % seg], r1[(k + 1) % seg], r1[k])) for r0, r1 in zip(rings, rings[1:]) for k in range(seg)]
        if cap:
            fs += [self.bm.faces.new(rings[0][::-1]), self.bm.faces.new(rings[-1])]
        for f in fs: f.material_index = mat; f.smooth = smooth_
        return [v for r in rings for v in r]

    def box(self, c, s, mat=0, rot=0.0):
        v = bmesh.ops.create_cube(self.bm, size=1)["verts"]; ca, sa = math.cos(rot), math.sin(rot)
        for p in v:
            x, y, z = p.co.x * s[0], p.co.y * s[1], p.co.z * s[2]
            p.co = Vector((x * ca - y * sa + c[0], x * sa + y * ca + c[1], z + c[2]))
        return self._fin(v, mat, False)

    def poly(self, pts, faces, mat=0, smooth_=False):
        v = [self.bm.verts.new(p) for p in pts]
        for f in faces:
            q = self.bm.faces.new([v[i] for i in f]); q.material_index = mat; q.smooth = smooth_
        return v

    def mesh(self, name, mats):
        bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces[:])
        me = bpy.data.meshes.new(name); self.bm.to_mesh(me); self.bm.free()
        for m in mats: me.materials.append(m)
        return me


# ------------------------------------------------------------------ instancing
_asset_coll = {}


def asset_collection(name, meshes):
    c = bpy.data.collections.new(name)
    for i, me in enumerate(meshes):
        o = bpy.data.objects.new(f"{name}_{i:03d}", me); c.objects.link(o)
    return c


class Scatter:
    """Point cloud -> instances. Attributes can be rewritten every frame (growth, fire, light)."""
    def __init__(self, name, pts, kind, coll, scale, rot, extra=()):
        n = len(pts); self.n = n
        me = bpy.data.meshes.new(name); me.vertices.add(n); me.vertices.foreach_set("co", np.asarray(pts, np.float32).ravel())
        for a, t in [("scl", "FLOAT"), ("rotz", "FLOAT"), ("kind", "INT")] + [(e, "FLOAT") for e in extra]:
            me.attributes.new(a, t, "POINT")
        self.me = me; self.o = obj(me, name)
        self.set("scl", scale); self.set("rotz", rot); self.set("kind", kind)
        ng = bpy.data.node_groups.new(name, "GeometryNodeTree")
        ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
        ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
        N, L = ng.nodes.new, ng.links.new
        gi, go = N("NodeGroupInput"), N("NodeGroupOutput")
        ci = N("GeometryNodeCollectionInfo"); ci.inputs["Collection"].default_value = coll; ci.inputs["Separate Children"].default_value = True; ci.inputs["Reset Children"].default_value = True
        def at(nm, t):
            a = N("GeometryNodeInputNamedAttribute"); a.data_type = t; a.inputs[0].default_value = nm; return next(o for o in a.outputs if o.enabled and o.name == "Attribute")
        iop = N("GeometryNodeInstanceOnPoints"); iop.inputs["Pick Instance"].default_value = True
        cmpn = N("FunctionNodeCompare"); cmpn.data_type = "FLOAT"; cmpn.operation = "GREATER_THAN"; L(at("scl", "FLOAT"), cmpn.inputs[0]); cmpn.inputs[1].default_value = .02
        eul = N("ShaderNodeCombineXYZ"); L(at("rotz", "FLOAT"), eul.inputs[2])
        L(gi.outputs[0], iop.inputs["Points"]); L(cmpn.outputs[0], iop.inputs["Selection"]); L(ci.outputs[0], iop.inputs["Instance"])
        L(at("kind", "INT"), iop.inputs["Instance Index"]); L(eul.outputs[0], iop.inputs["Rotation"]); L(at("scl", "FLOAT"), iop.inputs["Scale"])
        L(iop.outputs[0], go.inputs[0])
        self.o.modifiers.new("inst", "NODES").node_group = ng

    def set(self, name, v):
        a = self.me.attributes[name]; dt = np.int32 if a.data_type == "INT" else np.float32
        a.data.foreach_set("value", np.broadcast_to(np.asarray(v, dt), (self.n,)).copy()); self.me.update_tag()


# ------------------------------------------------------------------ light + camera
def sky(sun_elev, sun_az, strength=1.0, sun=4.0, sun_color=(1, .9, .76), angle=.6, zenith=None, horizon=None):
    """Gradient sky (cheap, art-directable) + a sun lamp."""
    s = bpy.context.scene; w = s.world or bpy.data.worlds.new("w"); s.world = w; w.use_nodes = True
    t = w.node_tree; t.nodes.clear(); N, L = t.nodes.new, t.links.new
    tc = N("ShaderNodeTexCoord"); sep = N("ShaderNodeSeparateXYZ"); L(tc.outputs["Generated"], sep.inputs[0])
    r = N("ShaderNodeValToRGB"); L(sep.outputs[2], r.inputs[0])
    e = r.color_ramp.elements; e[0].position = 0.0; e[0].color = horizon; e[1].position = .55; e[1].color = zenith
    m = e.new(.12); m.color = tuple(lerp(a, b, .35) for a, b in zip(horizon, zenith))
    bg = N("ShaderNodeBackground"); L(r.outputs[0], bg.inputs[0]); bg.inputs[1].default_value = strength
    o = N("ShaderNodeOutputWorld"); L(bg.outputs[0], o.inputs[0])
    d = bpy.data.lights.new("sun", "SUN"); d.energy = sun; d.color = sun_color; d.angle = math.radians(angle)
    so = obj(d, "sun"); el, az = math.radians(sun_elev), math.radians(sun_az)
    v = Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)))
    so.rotation_euler = v.to_track_quat("Z", "Y").to_euler()
    return so


def point(loc, color, energy, radius=.15):
    d = bpy.data.lights.new("p", "POINT"); d.energy = energy; d.color = color; d.shadow_soft_size = radius
    return obj(d, "p", loc)


class Cam:
    """Catmull-Rom camera path: keys = [(t, pos, target, lens, fstop)]. Focus follows target."""
    def __init__(self, keys, handheld=0.0, dof_scale=1.0):
        d = bpy.data.cameras.new("cam"); d.clip_end = 5000; d.clip_start = .05; d.dof.use_dof = True; d.sensor_width = 36
        self.o = obj(d, "cam"); bpy.context.scene.camera = self.o; self.keys, self.hh = keys, handheld
        self.dof_scale = dof_scale

    def _at(self, i, t):
        K = self.keys
        if t <= K[0][0]: return np.array(K[0][i], float)
        if t >= K[-1][0]: return np.array(K[-1][i], float)
        k = next(j for j in range(len(K) - 1) if K[j + 1][0] >= t); u = (t - K[k][0]) / (K[k + 1][0] - K[k][0])
        P = [np.array(K[min(max(j, 0), len(K) - 1)][i], float) for j in (k - 1, k, k + 1, k + 2)]
        if len(K) == 2: return lerp(P[1], P[2], .82 * u + .18 * u * u * (3 - 2 * u))
        return .5 * (2 * P[1] + (P[2] - P[0]) * u + (2 * P[0] - 5 * P[1] + 4 * P[2] - P[3]) * u ** 2 + (3 * P[1] - P[0] - 3 * P[2] + P[3]) * u ** 3)

    def apply(self, t):
        p, q = Vector(self._at(1, t)), Vector(self._at(2, t))
        if self.hh:
            for i in range(3):
                p[i] += self.hh * noise.noise(Vector((t * .45, i * 9.1, 0))); q[i] += self.hh * noise.noise(Vector((t * .4, i * 5.3, 4)))
        self.o.location = p; self.o.rotation_euler = (q - p).to_track_quat("-Z", "Y").to_euler()
        c = self.o.data; c.lens = float(self._at(3, t)); c.dof.focus_distance = (q - p).length
        # miniature look: scenes in "kilometre units" need a proportionally giant aperture
        c.dof.aperture_fstop = max(.0005, float(self._at(4, t)) / self.dof_scale)


def render_frames(out: Path, frames, update, budget_s=None):
    """Resumable: finished frames are skipped, partial files never count."""
    out = Path(out); out.mkdir(parents=True, exist_ok=True); s = bpy.context.scene; t0 = time.time()
    for f in frames:
        dst = out / f"{f:05d}.png"
        if dst.exists(): continue
        if budget_s and time.time() - t0 > budget_s: return False
        s.frame_current = f; s.cycles.seed = 7; update(f)
        s.render.filepath = str(out / f"tmp_{os.getpid()}.png")
        bpy.ops.render.render(write_still=True); os.replace(s.render.filepath, dst)
    return True
