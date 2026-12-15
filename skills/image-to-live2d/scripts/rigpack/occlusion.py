"""Continuous overlap of lateral hair with the head during a turn."""
from copy import copy

from .acting import X
from .binary import STEP
from .turn import EXTENT


def bind(model, layout):
    """Replay the occluder's geometry only inside the receding layer.

    The original mesh keeps its order and remains visible outside the
    silhouette. Clipping follows both deformations, including strand sway.
    """
    roles, axis, radius = model.occlusion
    names = {m.name for m in model.meshes}
    entries = [(m.name[7:] if m.name.startswith("ArtMesh") else None, m)
               for m in model.meshes]
    for index, (key, target) in enumerate(entries):
        role = roles.get(key)
        if role not in ("side", "accessory") or target.nm or target.nk != 1:
            continue
        l, t, r, b = layout[key][:4]
        sign = -1 if r < axis else 1 if l > axis else 0
        if not sign or abs((l+r)/2-axis) < radius*.55:
            continue
        covers = []
        for name, mesh in entries[:index]:
            if mesh.nk != 1 or mesh.nm:
                continue
            if roles.get(name) != "bangs":
                continue
            x, y, u, v = layout[name][:4]
            if min(u, r) > max(x, l) and min(v, b) > max(y, t):
                covers.append(mesh)
        for i, mesh in enumerate(covers[1-STEP:], start=1):
            clip = copy(mesh)
            suffix = len(model.meshes)
            while "ArtMeshTurnCover"+str(suffix) in names:
                suffix += 1
            clip.name = "ArtMeshTurnCover"+str(suffix)
            names.add(clip.name)
            clip.band, keys = model.keyset([X])
            clip.k0, clip.nk = len(model.mforms), len(keys)
            clip.mask, clip.nm = len(model.masks), 1
            model.masks.append(index)
            alpha, _, start = model.mforms[mesh.k0]
            clip.uv, clip.tr = len(model.uvs), len(model.tris)
            model.uvs.extend(model.uvs[mesh.uv:mesh.uv+2*mesh.nv])
            model.tris.extend(model.tris[mesh.tr:mesh.tr+mesh.nt])
            points = model.positions[start:start+2*mesh.nv]
            # An accessory can have a cutout in the source silhouette.
            # Extend the lateral edge into its inner half as the head turns.
            parent_width = model.warps[mesh.par].rect[2] if mesh.par >= 0 else model.w
            overlap = min((r-l)*.42, radius*.27) if role == "accessory" else 0
            order = model.mforms[target.k0][1]+i
            for p in keys:
                amount = min(1., max(0., sign*p[X]/EXTENT[X]))
                model.mforms.append((alpha*amount, order, len(model.positions)))
                model.positions.extend(points)
                if amount and overlap:
                    start = model.mforms[-1][2]
                    for j in range(start, start+2*mesh.nv, 2):
                        model.positions[j] += sign*amount*overlap/parent_width
            model.meshes.append(clip)
