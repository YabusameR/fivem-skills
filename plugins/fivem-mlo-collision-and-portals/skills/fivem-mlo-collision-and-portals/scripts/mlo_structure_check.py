"""MLOのコリジョン・Room・Portal・エンティティを書き出し前に検査する。シーンは変更しない。

Sollumzを有効にしたBlender内（Blender MCPのexecute_blender_code / テキストエディタ）で使う:
    ファイル全文を実行してから、続けて次を実行する。
    print(format_report(check_mlo("vv_shop_col")))      # 名前を省くと、最初のMLOを調べる

CodeWalkerで書き出した .ymap.xml も調べられる（Blenderの外でも動く）:
    print(format_report(check_ymap_xml("vv_shop.ymap.xml", "vv_shop_col", exit_portals=1)))
"""
import xml.etree.ElementTree as ET

try:
    import bpy
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
except ImportError:  # check_ymap_xml だけなら Blender は不要
    bpy = None

MAX_ROOM_ID = 31           # コリジョンの部屋番号は5ビット
MAX_LIMBO_ENTITIES = 12    # Sollumzが警告を出す数
SURFACE_TOLERANCE = 0.15   # コリジョンと見た目のずれを許す距離（m）。階段の斜面を考えた値
GRID = 0.25                # 床を調べる間隔（m）


def _find_mlo(name):
    mlos = [a for y in bpy.context.scene.ytyps for a in y.archetypes if a.type == "sollumz_archetype_mlo"]
    if name:
        mlos = [a for a in mlos if a.name.lower() == name.lower()]
    return mlos[0] if mlos else None


def _faces(objs, to_local):
    """評価後のメッシュを、MLOのローカル座標の三角形にして返す。"""
    dg = bpy.context.evaluated_depsgraph_get()
    verts, tris, info = [], [], []
    for o in objs:
        ev = o.evaluated_get(dg)
        mesh = ev.to_mesh()
        m = to_local @ o.matrix_world
        flip = m.determinant() < 0
        mesh.calc_loop_triangles()
        base = len(verts)
        verts.extend(m @ v.co for v in mesh.vertices)
        for t in mesh.loop_triangles:
            idx = [base + i for i in t.vertices]
            tris.append(idx[::-1] if flip else idx)
            info.append((o, t.material_index))
        ev.to_mesh_clear()
    return verts, tris, info


def _tree(verts, tris):
    return BVHTree.FromPolygons(verts, tris, all_triangles=True) if tris else None


def _inside(p, room, pad=0.05):
    return all(room.bb_min[i] - pad <= p[i] <= room.bb_max[i] + pad for i in range(3))


def _meshes_under(obj):
    return [o for o in [obj, *obj.children_recursive] if o.type == "MESH"]


def portal_arrow(portal):
    """Sollumzの青い矢印と同じ向きの単位ベクトル。角が潰れていれば長さ0。"""
    c = [Vector(getattr(portal, f"corner{i}")) for i in range(1, 5)]
    return -(c[2] - c[0]).cross(c[1] - c[0]).normalized()


def check_mlo(name=None):
    """検査結果を (重要度, 対象, 内容) のリストで返す。"""
    out = []
    add = lambda level, target, msg: out.append((level, str(target), msg))
    bpy.context.view_layer.update()
    arch = _find_mlo(name)
    if arch is None:
        add("ERROR", name or "YTYP", "MLOアーキタイプが見つからない（TypeがMLOか確認する）")
        return out
    asset = arch.asset
    if asset is None or asset.sollum_type != "sollumz_bound_composite":
        add("ERROR", arch.name, "MLOのAssetがBound Compositeではない。コリジョンの親を指定する")
        return out
    if arch.name.lower() != asset.name.lower():
        add("WARN", arch.name, f"アーキタイプ名とコリジョン名 '{asset.name}' が違う。.ybnの名前と合わなくなる")
    if arch.name != arch.name.lower():
        add("WARN", arch.name, "大文字がある。書き出すと小文字になるので、YMAPには小文字で書く")

    to_local = asset.matrix_world.inverted()
    rooms, portals = list(arch.rooms), list(arch.portals)

    # --- Room ---
    if not rooms or rooms[0].name != "limbo":
        found = next((i for i, r in enumerate(rooms) if r.name.lower() == "limbo"), None)
        add("ERROR", arch.name, "先頭の部屋がlimboではない" + (f"（今は{found}番目）" if found else "") + "。0番は必ず小文字の 'limbo' にする")
    if len(rooms) - 1 > MAX_ROOM_ID:
        add("ERROR", arch.name, f"limboを除く部屋が{len(rooms) - 1}個。コリジョンの部屋番号は{MAX_ROOM_ID}まで")
    names = [r.name for r in rooms]
    for n in sorted({n for n in names if names.count(n) > 1}):
        add("WARN", n, "同じ名前の部屋がある")
    real = [(i, r) for i, r in enumerate(rooms) if r.name != "limbo"]
    for i, r in real:
        if any(r.bb_max[a] - r.bb_min[a] < 0.1 for a in range(3)):
            add("ERROR", r.name, "部屋のBoundsが潰れている。角の頂点を選んで Set Bounds From Selection を使う")

    # --- コリジョン ---
    col_objs = _meshes_under(asset)
    cv, ct, cinfo = _faces(col_objs, to_local)
    col_tree = _tree(cv, ct)
    if col_tree is None:
        add("ERROR", asset.name, "コリジョンの面がない。空のコリジョンはゲームを落とすことがある")
        return out
    bad_mat, floor_zero, floor_wrong, high_id = {}, {}, {}, set()
    for tri, (o, mi) in zip(ct, cinfo):
        mat = o.data.materials[mi] if mi < len(o.data.materials) else None
        if mat is None or mat.sollum_type != "sollumz_material_collision":
            bad_mat[o.name] = bad_mat.get(o.name, 0) + 1
            continue
        rid = mat.collision_properties.room_id
        if rid >= len(rooms):
            high_id.add((mat.name, rid))
            continue
        a, b, c = (cv[i] for i in tri)
        n = (b - a).cross(c - a)
        if n.length < 1e-9 or n.normalized().z < 0.7:
            continue
        center = (a + b + c) / 3 + Vector((0, 0, 0.02))
        here = [i for i, r in real if _inside(center, r)]
        if here and rid == 0:
            floor_zero.setdefault((o.name, mat.name), set()).update(here)
        elif here and rid not in here:
            floor_wrong.setdefault((o.name, mat.name, rid), set()).update(here)
    label = lambda ids: "、".join(f"{i}:{rooms[i].name}" for i in sorted(ids))
    for o, n in sorted(bad_mat.items()):
        add("ERROR", o, f"{n}枚の三角形にコリジョン用マテリアルがない")
    for m, rid in sorted(high_id):
        add("ERROR", m, f"Room ID {rid} の部屋がない（部屋は0〜{len(rooms) - 1}）")
    for (o, m), ids in sorted(floor_zero.items()):
        add("ERROR", o, f"床のマテリアル '{m}' のRoom IDが0（limbo）。室内なのに屋外扱いになる。正しくは {label(ids)}")
    for (o, m, rid), ids in sorted(floor_wrong.items()):
        add("ERROR", o, f"床のマテリアル '{m}' のRoom IDが{rid}だが、床があるのは {label(ids)}")

    # --- 見た目とコリジョンの比較 ---
    vis_objs = {m for e in arch.entities if e.linked_object for m in _meshes_under(e.linked_object)
                if "_bound_" not in str(m.sollum_type)}
    vv, vt, _ = _faces(sorted(vis_objs, key=lambda o: o.name), to_local)
    vis_tree = _tree(vv, vt)
    if vis_tree is None:
        add("WARN", arch.name, "エンティティに表示用モデルがない。見た目とコリジョンの比較を飛ばす")
    down = Vector((0, 0, -1))
    for i, r in real:
        holes, ledges, total, worst = 0, 0, 0, 0.0
        first_hole = first_ledge = None
        nx = max(1, int((r.bb_max[0] - r.bb_min[0]) / GRID))
        ny = max(1, int((r.bb_max[1] - r.bb_min[1]) / GRID))
        height = r.bb_max[2] - r.bb_min[2]
        for gx in range(nx):
            for gy in range(ny):
                p = Vector((r.bb_min[0] + (gx + 0.5) * (r.bb_max[0] - r.bb_min[0]) / nx,
                            r.bb_min[1] + (gy + 0.5) * (r.bb_max[1] - r.bb_min[1]) / ny,
                            r.bb_min[2] + min(1.0, height * 0.5)))
                reach = p.z - r.bb_min[2] + 0.5
                hit = col_tree.ray_cast(p, down, reach)[0]
                seen = vis_tree.ray_cast(p, down, reach)[0] if vis_tree else None
                if hit is None:
                    # 見た目の床があるのにコリジョンがなければ穴。見た目もなければL字などの部屋の外
                    if seen is not None or vis_tree is None:
                        holes += 1
                        first_hole = first_hole or p
                    continue
                total += 1
                if vis_tree:
                    dist = vis_tree.find_nearest(hit)[3]
                    if dist is not None and dist > SURFACE_TOLERANCE:
                        ledges += 1
                        worst = max(worst, dist)
                        first_ledge = first_ledge or hit
        xyz = lambda v: "(" + ", ".join(f"{a:.2f}" for a in v) + ")"
        if holes:
            add("ERROR", r.name, f"床のコリジョンがない場所が {holes} 点（{GRID}m間隔）。最初の場所 {xyz(first_hole)}")
        elif not total:
            add("ERROR", r.name, "部屋のBounds内に床のコリジョンが見つからない")
        if ledges:
            add("WARN", r.name, f"見た目から最大 {worst:.2f}m 離れた床のコリジョンが {ledges} 点。見えない段差か、浮いた面。最初の場所 {xyz(first_ledge)}")
    if vis_tree:
        floating = {}
        for tri, (o, _mi) in zip(ct, cinfo):
            dist = vis_tree.find_nearest(sum((cv[i] for i in tri), Vector()) / 3)[3]
            if dist is not None and dist > SURFACE_TOLERANCE:
                floating[o.name] = max(floating.get(o.name, 0), dist)
        for o, dist in sorted(floating.items()):
            add("WARN", o, f"見た目から最大 {dist:.2f}m 離れたコリジョンがある。見えない壁でないか確認する")

    # --- Portal ---
    links = {i: set() for i in range(len(rooms))}
    for k, p in enumerate(portals):
        a, b = p.room_from_index, p.room_to_index
        tag = f"Portal {k}（{rooms[a].name} → {rooms[b].name}）" if rooms else f"Portal {k}"
        if a == b:
            add("ERROR", tag, "Room FromとRoom Toが同じ")
            continue
        links[a].add(b)
        links[b].add(a)
        c = [Vector(getattr(p, f"corner{i}")) for i in range(1, 5)]
        arrow = portal_arrow(p)
        if arrow.length < 0.5 or min((c[i] - c[(i + 1) % 4]).length for i in range(4)) < 0.05:
            add("ERROR", tag, "四隅が潰れている。開口の頂点4つを選んで作り直す")
            continue
        mid = sum(c, Vector()) / 4
        if max(abs((q - mid).dot(arrow)) for q in c) > 0.05:
            add("WARN", tag, "四隅が同じ平面にない")
        if rooms[a].name == "limbo":
            add("ERROR", tag, "limboから始まっている。室内 → limbo にそろえる")
        # 矢印はRoom FromからRoom Toへ向く。室内側の部屋の中心がどちら側かで調べる
        inner, sign = (a, -1) if rooms[a].name != "limbo" else (b, 1)
        center = (Vector(rooms[inner].bb_min) + Vector(rooms[inner].bb_max)) / 2
        side = (center - mid).dot(arrow) * sign
        if side < -0.05:
            add("ERROR", tag, "矢印が逆向き。Flip Direction で Room From から Room To へ向ける")
        elif abs(side) <= 0.05:
            add("WARN", tag, "部屋の中心が開口と同じ面にあり、向きを判定できない。矢印を目で確認する")
        # 開口の中に、通り抜けを邪魔するコリジョンがあるか
        blocked, tested = 0, 0
        for u in (0.1, 0.3, 0.5, 0.7, 0.9):
            for v in (0.1, 0.3, 0.5, 0.7, 0.9):
                q = (c[0] * (1 - u) + c[1] * u) * (1 - v) + (c[3] * (1 - u) + c[2] * u) * v
                tested += 1
                blocked += col_tree.ray_cast(q - arrow * 0.4, arrow, 0.8)[0] is not None
        if blocked == tested:
            add("WARN", tag, "開口がコリジョンで完全にふさがっている。窓なら正常、出入口なら通れない")
        elif blocked:
            add("WARN", tag, f"開口の {blocked}/{tested} 点をコリジョンがふさいでいる。枠や壁のはみ出しを確認する")
    if real and not any(0 in links[i] for i, _ in real):
        add("ERROR", arch.name, "limboにつながるPortalがない。外から中が見えない")
    reached, stack = {0}, [0]
    while stack:
        for j in links.get(stack.pop(), ()):
            if j not in reached:
                reached.add(j)
                stack.append(j)
    for i, r in real:
        if i not in reached:
            add("ERROR", r.name, "Portalをたどってもlimboにつながらない。部屋が表示されない")

    # --- エンティティ ---
    set_ids = {str(s.id) for s in arch.entity_sets}
    valid = {str(r.id) for r in rooms}
    portal_ids = {str(p.id) for p in portals}
    in_limbo = 0
    for e in arch.entities:
        in_room, in_portal = e.attached_room_id in valid, e.attached_portal_id in portal_ids
        if not in_room and not in_portal:
            add("ERROR", e.archetype_name, "RoomにもPortalにも割り当てられていない。表示されない")
        if in_room and rooms and e.attached_room_id == str(rooms[0].id) and e.attached_entity_set_id not in set_ids:
            in_limbo += 1
    if in_limbo > MAX_LIMBO_ENTITIES:
        add("WARN", "limbo", f"エンティティが{in_limbo}個ある。{MAX_LIMBO_ENTITIES}個以下にし、家具は各部屋へ移す")

    add("INFO", arch.name, f"YMAPに書く値: archetypeName = {arch.name.lower()} / numExitPortals = {arch.calc_num_exit_portals()}")
    add("INFO", arch.name, "部屋番号: " + "、".join(f"{i}={r.name}" for i, r in enumerate(rooms)))
    return out


def check_ymap_xml(path, mlo_name, exit_portals=None):
    """CodeWalkerの .ymap.xml にあるMLOの配置を調べる。"""
    out = []
    add = lambda level, target, msg: out.append((level, str(target), msg))
    root = ET.parse(path).getroot()
    items = [e for e in root.iter("Item") if e.get("type") == "CMloInstanceDef"]
    text = lambda e, tag: (e.findtext(tag) or "").strip()
    if not items:
        add("ERROR", path, "MLOの配置（CMloInstanceDef）がない。普通のEntityとして置いていないか確認する")
    match = [e for e in items if text(e, "archetypeName") == mlo_name.lower()]
    if items and not match:
        add("ERROR", path, f"archetypeNameが '{mlo_name.lower()}' の配置がない（今ある名前: {', '.join(text(e, 'archetypeName') for e in items)}）")
    if len(match) > 1:
        add("WARN", mlo_name, f"同じMLOが{len(match)}か所に置かれている")
    for e in match:
        for tag in ("scaleXY", "scaleZ"):
            node = e.find(tag)
            if node is not None and abs(float(node.get("value", 1)) - 1) > 1e-4:
                add("ERROR", mlo_name, f"{tag}が {node.get('value')}。拡縮せず、元のモデルを直す")
        node = e.find("numExitPortals")
        num = int(node.get("value", 0)) if node is not None else 0
        if exit_portals is not None and num != exit_portals:
            add("WARN", mlo_name, f"numExitPortalsが {num}。YTYPでlimboにつながるPortalは {exit_portals}")
    physics = [(i.text or "").strip() for i in root.findall("physicsDictionaries/Item")]
    if match and mlo_name.lower() not in physics:
        add("WARN", mlo_name, "physicsDictionariesにコリジョン名がない。床抜けするときは追加する")
    node = root.find("contentFlags")
    if match and node is not None and not int(node.get("value", 0)) & 8:
        add("WARN", path, f"contentFlagsが {node.get('value')} で、内装の印（8）がない。CodeWalkerで計算し直す")
    if not out:
        add("INFO", mlo_name, "YMAPの配置に問題は見つからない")
    return out


def format_report(report):
    order = {"ERROR": 0, "WARN": 1, "INFO": 2}
    n = {k: sum(r[0] == k for r in report) for k in order}
    lines = [f"ERROR {n['ERROR']} / WARN {n['WARN']} / INFO {n['INFO']}"]
    lines += [f"[{lv}] {t}: {m}" for lv, t, m in sorted(report, key=lambda r: order[r[0]])]
    return "\n".join(lines)
