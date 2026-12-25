"""MLOモデリングの書き出し前検査。シーンは一切変更しない（読み取り専用）。

Blender内（Blender MCPのexecute_blender_code / テキストエディタ）で使う:
    ファイル全文を実行してから、続けて次を実行する。
    report = check_scene(prefix="vv_shop", interior_points=[(2, 2, 1.6)])
    print(format_report(report))
    print(measure_opening((3.0, 0.0, 0.0), axis="X"))

コマンドラインで使う:
    blender -b scene.blend --python mlo_check.py -- --prefix vv_shop --point 2,2,1.6
"""
import math
import re

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

VISUAL, COLLISION, REFERENCE = "01_Visual", "02_Collision", "03_Reference"
TRI_HARD_LIMIT = 150_000      # 1プロップの上限
TRI_SOFT_LIMIT = 25_000       # 通常のプロップで見直しを始める目安
MATERIAL_SOFT_LIMIT = 8       # マテリアルごとに描画が分かれる
COLLISION_VERT_LIMIT = 32_767 # Sollumzが警告を出す、コリジョン1個の頂点上限
WORLD_BAKE_DISTANCE = 200.0   # ローカル原点からこれ以上遠ければ、ワールド座標の焼き込みを疑う

NONE_TYPE = "sollumz_none"
# Sollumzが変換時に自動で付ける接尾辞。命名の検査では外して考える
AUTO_SUFFIX = re.compile(r"(\.(model|bound_geom|bvh|col|poly_mesh)(\.\d{3})?)+$")
DEFAULT_NAME = re.compile(
    r"^(cube|plane|circle|cylinder|cone|sphere|icosphere|torus|grid|suzanne|mesh|object|empty|"
    r"text|curve|node|drawable|bound composite|composite)([ ._]?\d+)*$", re.I)
VALID_NAME = re.compile(r"^[a-z0-9_]+$")
EPS = 1e-4


def _sollum_type(obj):
    return str(getattr(obj, "sollum_type", NONE_TYPE))


def _is_bound(obj):
    return "_bound_" in _sollum_type(obj)


def _objects_in(name):
    col = bpy.data.collections.get(name)
    return list(col.all_objects) if col else []


def _split_visual():
    """01_Visualを、見た目のメッシュとDrawable内に埋め込まれたコリジョンに分ける。"""
    objs = _objects_in(VISUAL)
    return [o for o in objs if not _is_bound(o)], [o for o in objs if _is_bound(o)]


def _root(obj):
    while obj.parent:
        obj = obj.parent
    return obj


def _tri_count(obj, depsgraph):
    ev = obj.evaluated_get(depsgraph)
    mesh = ev.to_mesh()
    try:
        mesh.calc_loop_triangles()
        return len(mesh.loop_triangles), len(mesh.vertices)
    finally:
        ev.to_mesh_clear()


def _world_bounds(objs):
    pts = [o.matrix_world @ Vector(c) for o in objs if o.type == "MESH" for c in o.bound_box]
    if not pts:
        return None
    return (Vector([min(p[i] for p in pts) for i in range(3)]),
            Vector([max(p[i] for p in pts) for i in range(3)]))


def _bvh(objs, depsgraph):
    """対象メッシュを1つにまとめた、ワールド座標のBVHと面ごとの所属オブジェクト名。"""
    verts, polys, owners = [], [], []
    for o in objs:
        if o.type != "MESH":
            continue
        ev = o.evaluated_get(depsgraph)
        mesh = ev.to_mesh()
        mw = o.matrix_world
        flip = mw.determinant() < 0  # 負のスケールは面の向きが反転して見える
        mesh.calc_loop_triangles()
        base = len(verts)
        verts.extend(mw @ v.co for v in mesh.vertices)
        for t in mesh.loop_triangles:
            idx = [base + i for i in t.vertices]
            polys.append(idx[::-1] if flip else idx)
            owners.append(o.name)
        ev.to_mesh_clear()
    return (BVHTree.FromPolygons(verts, polys, all_triangles=True), owners) if polys else (None, owners)


def _directions(n=600):
    golden = math.pi * (3 - math.sqrt(5))
    for i in range(n):
        z = 1 - 2 * (i + 0.5) / n
        r = math.sqrt(1 - z * z)
        yield Vector((math.cos(golden * i) * r, math.sin(golden * i) * r, z))


def _check_transform(obj, add):
    """書き出しで失われる・ずれる元になる回転とスケールを探す。"""
    loc, rot, scale = obj.matrix_basis.decompose()
    st = _sollum_type(obj)
    if any(s < 0 for s in obj.scale):
        add("ERROR", obj.name, f"負のスケール {tuple(round(s, 4) for s in obj.scale)}。適用後に法線の向きを確認する")
    elif any(abs(s - 1) > EPS for s in scale):
        if st in ("sollumz_drawable", "sollumz_bound_composite"):
            add("ERROR", obj.name, "変換後の親にスケールが残っている。標準設定では書き出すモデルに入らず、配置側の拡縮に化けるか消える")
        else:
            add("ERROR", obj.name, f"スケール未適用 {tuple(round(s, 4) for s in scale)}")
    is_origin = st == "sollumz_bound_composite" or "shell" in obj.name
    if is_origin and obj.parent is None and obj.matrix_world.translation.length > 1e-3:
        add("WARN", obj.name, f"MLO原点から {obj.matrix_world.translation.length:.3f}m ずれている。シェルとコリジョンの原点は (0,0,0) にそろえる")
    if rot.angle > 1e-3 and 2 * math.pi - rot.angle > 1e-3:
        if st == "sollumz_drawable":
            add("WARN", obj.name, "Drawable親に回転がある。.ydrには入らないので、MLOの配置側の回転として意図したものか確認する")
        else:
            add("ERROR", obj.name, f"回転未適用（{math.degrees(rot.angle):.2f}度）")


def check_scene(prefix=None, interior_points=()):
    """検査結果を (重要度, 対象, 内容) のリストで返す。重要度は ERROR / WARN / INFO。"""
    out = []
    add = lambda level, target, msg: out.append((level, target, msg))
    scene = bpy.context.scene
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()

    us = scene.unit_settings
    if us.system != "METRIC" or abs(us.scale_length - 1.0) > 1e-6:
        add("ERROR", "Scene", f"単位が 1 unit = 1m ではない（system={us.system}, unit scale={us.scale_length:g}）")

    for name in (VISUAL, COLLISION, REFERENCE):
        if name not in bpy.data.collections:
            add("ERROR" if name != REFERENCE else "WARN", name, "コレクションがない")

    vis, col, ref = _objects_in(VISUAL), _objects_in(COLLISION), _objects_in(REFERENCE)
    vis_set, col_set, ref_set = set(vis), set(col), set(ref)

    # --- 参照物の混入 ---
    for o in ref:
        if _sollum_type(o) != NONE_TYPE:
            add("ERROR", o.name, "参照物にSollumzの型が残っている。Limit to Selectedを切ると、非表示でも書き出される")
        if o in vis_set or o in col_set:
            add("ERROR", o.name, "03_Referenceと書き出し用コレクションの両方に入っている")
        if o.parent and o.parent not in ref_set:
            add("ERROR", o.name, f"書き出し側の '{o.parent.name}' の子になっている")
    for o in vis + col:
        if o.parent and o.parent in ref_set:
            add("ERROR", o.name, f"参照物 '{o.parent.name}' の子になっている")
    for o in vis_set & col_set:
        add("ERROR", o.name, "01_Visualと02_Collisionの両方に入っている")
    for o in scene.objects:
        if o not in vis_set | col_set | ref_set and (o.type == "MESH" or _sollum_type(o) != NONE_TYPE):
            add("WARN", o.name, "3つのコレクションのどれにも入っていない")

    # --- Sollumzの書き出し設定 ---
    for key, addon in bpy.context.preferences.addons.items():
        if "sollumz" in key.lower():
            es = getattr(addon.preferences, "export_settings", None)
            if es is not None and getattr(es, "limit_to_selected", True) is False:
                add("ERROR" if ref else "WARN", "Sollumz設定", "Limit to Selectedが切れている。シーン内の全Sollumz物が書き出される")
            if es is not None and getattr(es, "apply_transforms", False):
                add("WARN", "Sollumz設定", "Apply Parent Transformsが有効。コリジョン側だけ親の移動が焼き込まれる")

    # --- 名前・変換・位置 ---
    for o in sorted(vis_set | col_set, key=lambda x: x.name):
        base = AUTO_SUFFIX.sub("", o.name)
        if DEFAULT_NAME.match(base):
            add("ERROR", o.name, "初期名のまま")
        elif not VALID_NAME.match(base):
            add("ERROR", o.name, "名前は半角小文字・数字・_ だけにする（.001 などの連番も不可）")
        elif prefix and not (base.startswith(prefix) or base.startswith("prop_")):
            add("WARN", o.name, f"接頭辞 '{prefix}' または 'prop_' で始まっていない")
        _check_transform(o, add)
        if o.type == "MESH":
            lo, hi = _world_bounds([o])
            c = (lo + hi) / 2
            if c.length > WORLD_BAKE_DISTANCE:
                add("ERROR", o.name, f"原点から {c.length:.0f}m 離れている。ワールド座標を焼き込んでいないか確認する")

    # --- ポリゴン数（親ごとに合計。埋め込みコリジョンは見た目に数えない） ---
    vis, embedded = _split_visual()
    groups = {}
    for o in vis:
        if o.type == "MESH":
            groups.setdefault(_root(o), []).append(o)
    for root, members in sorted(groups.items(), key=lambda kv: kv[0].name):
        tris = sum(_tri_count(m, dg)[0] for m in members)
        mats = {s.material.name for m in members for s in m.material_slots if s.material}
        if tris > TRI_HARD_LIMIT:
            add("ERROR", root.name, f"{tris:,}三角形。上限 {TRI_HARD_LIMIT:,} を超えている")
        elif tris > TRI_SOFT_LIMIT:
            add("WARN", root.name, f"{tris:,}三角形。目安 {TRI_SOFT_LIMIT:,} を超えている。必要な細かさか見直す")
        else:
            add("INFO", root.name, f"{tris:,}三角形 / マテリアル{len(mats)}個")
        if len(mats) > MATERIAL_SOFT_LIMIT:
            add("WARN", root.name, f"マテリアルが{len(mats)}個ある。統合を検討する")
    for o in col_set | set(embedded):
        if o.type == "MESH":
            n = _tri_count(o, dg)[1]
            if n > COLLISION_VERT_LIMIT:
                add("ERROR", o.name, f"コリジョンの頂点が {n:,} 個。{COLLISION_VERT_LIMIT:,} 以下に分割するか簡略化する")

    # --- 見た目とコリジョンの位置ずれ（シェル同士だけを比べる） ---
    is_shell = lambda o: "shell" in _root(o).name or "shell" in o.name
    vb = _world_bounds([o for o in vis if is_shell(o)])
    cb = _world_bounds(col)
    if vb and cb:
        gap = max(max(abs(vb[0][i] - cb[0][i]), abs(vb[1][i] - cb[1][i])) for i in range(3))
        if gap > 0.5:
            add("WARN", "Visual / Collision", f"外形が最大 {gap:.2f}m ずれている。片方だけ移動・拡縮していないか確認する")

    # --- 内側から見た面の向きと隙間 ---
    if interior_points:
        tree, owners = _bvh(vis, dg)
        for p in interior_points:
            back, miss, total = {}, 0, 0
            for d in _directions():
                total += 1
                hit, normal, idx, _ = tree.ray_cast(Vector(p), d) if tree else (None,) * 4
                if hit is None:
                    miss += 1
                elif normal.dot(d) > 0:
                    back[owners[idx]] = back.get(owners[idx], 0) + 1
            for name, n in sorted(back.items(), key=lambda kv: -kv[1]):
                add("ERROR", name, f"室内の点 {tuple(p)} から裏面が見えている（{n}/{total}本）")
            if miss:
                add("INFO", f"点 {tuple(p)}", f"{miss}/{total}本が外へ抜けた。ドア・窓の開口以外なら壁や床の隙間")
    return out


def measure_opening(point, axis="X", heights=(0.1, 0.5, 1.0, 1.5, 1.9), reach=5.0, collection=None):
    """開口の中央の床面の点から左右を測り、一番狭い有効幅(m)を返す。

    axisは開口の幅の方向（"X"か"Y"、または方向ベクトル）。collectionを省くと見た目とコリジョンの両方で測る。
    heightsは床からの高さ。戻り値の clear_width が None なら、reachの範囲に壁が見つからなかった。
    """
    d = {"X": Vector((1, 0, 0)), "Y": Vector((0, 1, 0))}.get(axis) if isinstance(axis, str) else Vector(axis)
    d = d.normalized()
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    result = {}
    for name in ([collection] if collection else [VISUAL, COLLISION]):
        tree, owners = _bvh(_split_visual()[0] if name == VISUAL else _objects_in(name), dg)
        if tree is None:
            continue
        rows = []
        for h in heights:
            p = Vector(point) + Vector((0, 0, h))
            a, b = tree.ray_cast(p, d, reach), tree.ray_cast(p, -d, reach)
            if a[0] is not None and b[0] is not None:
                rows.append((a[3] + b[3], h, owners[a[2]], owners[b[2]]))
        up = tree.ray_cast(Vector(point) + Vector((0, 0, 0.05)), Vector((0, 0, 1)), 10.0)
        worst = min(rows) if rows else None
        result[name] = {
            "clear_width": round(worst[0], 3) if worst else None,
            "narrowest_at_height": worst[1] if worst else None,
            "limited_by": sorted(set(worst[2:])) if worst else [],
            "clear_height": round(up[3] + 0.05, 3) if up[0] is not None else None,
        }
    return result


def format_report(report):
    order = {"ERROR": 0, "WARN": 1, "INFO": 2}
    n = {k: sum(r[0] == k for r in report) for k in order}
    lines = [f"ERROR {n['ERROR']} / WARN {n['WARN']} / INFO {n['INFO']}"]
    lines += [f"[{lv}] {t}: {m}" for lv, t, m in sorted(report, key=lambda r: order[r[0]])]
    return "\n".join(lines)


if __name__ == "__main__":
    import sys
    if "--" in sys.argv:
        import argparse
        ap = argparse.ArgumentParser()
        ap.add_argument("--prefix")
        ap.add_argument("--point", action="append", default=[], help="室内の点 x,y,z（複数指定可）")
        a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:])
        pts = [tuple(float(v) for v in p.split(",")) for p in a.point]
        print(format_report(check_scene(a.prefix, pts)))
