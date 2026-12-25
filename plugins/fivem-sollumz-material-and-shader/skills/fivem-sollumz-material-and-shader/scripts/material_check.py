"""SollumzのDrawable用に、マテリアル・UV・頂点カラー・テクスチャを検査する。

check_materials はシーンを変更しない。set_vertex_color だけが、渡したメッシュを変更する。

Blender内（Blender MCPのexecute_blender_code / テキストエディタ）で使う:
    ファイル全文を実行してから、続けて次を実行する。
    print(format_report(check_materials(objs=None, space="interior")))
    set_vertex_color([bpy.data.objects["vv_shop_shell"]], space="interior")

objsを省くと 01_Visual コレクション、それがなければシーン全体を調べる。
"""
import importlib
import struct
from pathlib import Path

import bpy

MIB = 1024 * 1024
TARGET_MIB = 16      # FiveMサーバーが警告を出し始める値
HARD_MIB = 60        # 1プロップに埋め込むテクスチャの上限
MAX_SIZE = 2048
SHADER_MAT = "sollumz_material_shader"
# 色ではなく数値として読むテクスチャ。sRGBのままだとBlenderでの見え方が崩れる
DATA_SAMPLERS = ("bump", "normal")
SPACE_COLOR = {"interior": (0.0, 1.0, 0.0), "exterior": (1.0, 0.0, 0.0)}


def _mesh_helper():
    """有効なSollumzの meshhelper を返す。見つからなければ None。"""
    for key in bpy.context.preferences.addons.keys():
        if "sollumz" in key.lower():
            try:
                return importlib.import_module(f"{key}.tools.meshhelper")
            except ImportError:
                pass
    return None


def _targets(objs):
    if objs is None:
        col = bpy.data.collections.get("01_Visual")
        objs = col.all_objects if col else bpy.context.scene.objects
    return [o for o in objs if o.type == "MESH" and "_bound_" not in str(getattr(o, "sollum_type", ""))]


def _root(obj):
    """メッシュが属するDrawable。変換前なら自分自身。"""
    o = obj
    while o:
        if str(getattr(o, "sollum_type", "")) == "sollumz_drawable":
            return o
        o = o.parent
    return obj


def _dds_bytes(img):
    """(DDSかどうか, バイト列またはNone)。ファイルがなければ (False, None)。"""
    if img.packed_file:
        data = img.packed_file.data
        return data[:4] == b"DDS ", data
    path = Path(bpy.path.abspath(img.filepath, library=img.library))
    if not path.is_file():
        return False, None
    data = path.read_bytes()
    return data[:4] == b"DDS ", data


def _texture_info(img):
    is_dds, data = _dds_bytes(img)
    w, h = img.size
    info = {"dds": is_dds, "missing": data is None, "size": (w, h), "mips": None, "format": None}
    if is_dds and len(data) >= 128:
        h, w = struct.unpack_from("<2I", data, 12)
        info["size"] = (w, h)
        info["mips"] = max(1, struct.unpack_from("<I", data, 28)[0])
        fourcc = data[84:88]
        info["format"] = fourcc.decode("ascii", "replace") if fourcc.strip(b"\0") else "非圧縮"
        info["bytes"] = len(data) - 128
    else:
        info["bytes"] = int(w * h * 4 / 3)  # DXT5＋ミップマップにしたときの見積もり
    return info


def _texture_name(node):
    return getattr(node, "sollumz_texture_name", "") or Path(node.image.name).stem


def check_materials(objs=None, space=None):
    """検査結果を (重要度, 対象, 内容) のリストで返す。spaceは "interior" / "exterior" / None。"""
    out = []
    add = lambda level, target, msg: out.append((level, target, msg))
    helper = _mesh_helper()
    if helper is None:
        add("WARN", "Sollumz", "アドオンが見つからない。必要なUVと頂点カラーを、各1つと仮定して調べる")

    textures = {}   # テクスチャ名 -> {"img", "info", "embedded": {Drawable}, "external": {Drawable}}
    seen_mats = set()
    for obj in _targets(objs):
        mesh, root = obj.data, _root(obj)
        # --- マテリアル ---
        used = {}
        for p in mesh.polygons:
            used[p.material_index] = used.get(p.material_index, 0) + 1
        good = False
        for index, faces in sorted(used.items()):
            mat = mesh.materials[index] if index < len(mesh.materials) else None
            if mat is None:
                add("ERROR", obj.name, f"{faces}面にマテリアルがない。書き出すと面ごと消える")
            elif str(getattr(mat, "sollum_type", "")) != SHADER_MAT:
                add("ERROR", obj.name, f"'{mat.name}' はGTA Vシェーダーではない。{faces}面が書き出しで消える")
            else:
                good = True
        if not good:
            continue

        # --- UVと頂点カラー ---
        uv_idx = helper.get_mesh_used_texcoords_indices(mesh) if helper else {0}
        col_idx = helper.get_mesh_used_colors_indices(mesh) if helper else {0}
        for i in sorted(uv_idx):
            if f"UVMap {i}" not in mesh.uv_layers:
                names = ", ".join(u.name for u in mesh.uv_layers) or "なし"
                add("ERROR", obj.name, f"UVマップ 'UVMap {i}' がない（今ある名前: {names}）")
        for i in sorted(col_idx):
            name = f"Color {i + 1}"
            attr = mesh.color_attributes.get(name)
            if attr is None:
                names = ", ".join(a.name for a in mesh.color_attributes) or "なし"
                add("ERROR", obj.name, f"頂点カラー '{name}' がない（今ある名前: {names}）")
            elif attr.domain != "CORNER" or attr.data_type != "BYTE_COLOR":
                add("ERROR", obj.name, f"'{name}' の形式が {attr.domain} / {attr.data_type}。Face Corner / Byte Color でないと書き出されない")
            elif i == 0 and len(attr.data):
                buf = [0.0] * (len(attr.data) * 4)
                attr.data.foreach_get("color_srgb", buf)
                n = len(attr.data)
                r, g, b = (sum(buf[c::4]) / n for c in range(3))
                rgb = f"平均 R{r * 255:.0f} G{g * 255:.0f} B{b * 255:.0f}"
                if min(buf[0::4] + buf[1::4] + buf[2::4]) > 0.99:
                    add("WARN", obj.name, "Color 1 が初期値の白のまま。内装は緑、外装は赤に塗る")
                elif max(r, g, b) < 0.01:
                    add("WARN", obj.name, "Color 1 が真っ黒。環境光を受けず、暗く見える原因になる")
                elif space == "interior" and r >= g:
                    add("WARN", obj.name, f"内装なのに緑より赤が強い（{rgb}）")
                elif space == "exterior" and g >= r:
                    add("WARN", obj.name, f"外装なのに赤より緑が強い（{rgb}）")

        # --- テクスチャ ---
        for index in used:
            mat = mesh.materials[index] if index < len(mesh.materials) else None
            if mat is None or str(getattr(mat, "sollum_type", "")) != SHADER_MAT or not mat.node_tree:
                continue
            for node in mat.node_tree.nodes:
                if node.type != "TEX_IMAGE" or not getattr(node, "is_sollumz", True):
                    continue
                if node.image is None:
                    if mat.name not in seen_mats:
                        add("ERROR" if "diffuse" in node.name.lower() else "WARN", mat.name, f"{node.name} に画像がない")
                    continue
                name = _texture_name(node)
                rec = textures.setdefault(name, {"img": node.image, "info": _texture_info(node.image),
                                                 "embedded": set(), "external": set(), "samplers": set()})
                a, b = rec["img"], node.image
                if a != b and bpy.path.abspath(a.filepath) != bpy.path.abspath(b.filepath):
                    add("ERROR", name, f"同じテクスチャ名で違う画像がある（'{a.name}' と '{b.name}'）。片方しか使われない")
                rec["samplers"].add(node.name)
                embedded = getattr(getattr(node, "texture_properties", None), "embedded", False)
                rec["embedded" if embedded else "external"].add(root)
                if (mat.name not in seen_mats and node.name.lower().startswith(DATA_SAMPLERS)
                        and node.image.colorspace_settings.name == "sRGB"):
                    add("WARN", mat.name, f"{node.name} の色空間がsRGB。Non-Colorにしないと、Blenderでの見え方が崩れる")
            seen_mats.add(mat.name)

    # --- テクスチャ単位 ---
    for name, rec in sorted(textures.items()):
        info = rec["info"]
        w, h = info["size"]
        if info["missing"]:
            add("ERROR", name, f"画像ファイルが見つからない: {rec['img'].filepath}")
            continue
        if not info["dds"]:
            level = "ERROR" if rec["embedded"] else "WARN"
            add(level, name, "DDSではない。変換設定がなければ、名前だけ書き出されて画像が入らない")
        if any(v < 1 or v & (v - 1) for v in (w, h)):
            add("ERROR", name, f"{w}x{h}。縦横とも2の累乗にする")
        if max(w, h) > MAX_SIZE:
            add("WARN", name, f"{w}x{h}。{MAX_SIZE}px以下に縮める")
        if info["dds"] and info["mips"] == 1 and max(w, h) > 4:
            add("WARN", name, "ミップマップがない。遠くでちらつく")
        if info["format"] == "非圧縮":
            add("WARN", name, "非圧縮のDDS。DXT1かDXT5にする")
        if len(rec["embedded"]) > 1:
            waste = info["bytes"] * (len(rec["embedded"]) - 1) / MIB
            add("WARN", name, f"{len(rec['embedded'])}個のDrawableに重複して埋め込まれている（{waste:.1f}MiB分が無駄）。.ytdに分ける")

    # --- Drawable単位の埋め込み量 ---
    totals = {}
    for rec in textures.values():
        for root in rec["embedded"]:
            totals.setdefault(root, []).append(rec["info"]["bytes"])
    for root, sizes in sorted(totals.items(), key=lambda kv: kv[0].name):
        mib = sum(sizes) / MIB
        level = "ERROR" if mib > HARD_MIB else "WARN" if mib > TARGET_MIB else "INFO"
        note = f"。上限の{HARD_MIB}MiBを超えている" if level == "ERROR" else f"。目標の{TARGET_MIB}MiBを超えている" if level == "WARN" else ""
        add(level, root.name, f"埋め込みテクスチャ {len(sizes)}枚・約{mib:.1f}MiB{note}")

    # --- .ytdが必要な物と、アーキタイプの参照先 ---
    external = {}
    for name, rec in textures.items():
        for root in rec["external"]:
            external.setdefault(root, []).append(name)
    archetypes = {a.asset: a for y in getattr(bpy.context.scene, "ytyps", []) for a in y.archetypes if a.asset}
    for root, names in sorted(external.items(), key=lambda kv: kv[0].name):
        arch = archetypes.get(root)
        if arch is not None and not arch.texture_dictionary:
            add("ERROR", root.name, f"埋め込んでいないテクスチャがあるのに、アーキタイプのTexture Dictionaryが空: {', '.join(sorted(names))}")
        else:
            where = f"'{arch.texture_dictionary}.ytd'" if arch else "外部の.ytd"
            add("INFO", root.name, f"{where} に必要なテクスチャ: {', '.join(sorted(names))}")
    return out


def set_vertex_color(objs, space="interior", strength=1.0, replace_all=False):
    """Color 1 を作り直して塗る。内装は緑、外装は赤。strengthは0〜1（書き出し値は strength×255）。

    replace_all=True は、ほかの頂点カラーも全部消す。Color 2やTintを使うシェーダーでは使わない。
    """
    rgb = SPACE_COLOR[space]
    for mesh in {o.data for o in objs if o.type == "MESH"}:
        attrs = mesh.color_attributes
        for name in [a.name for a in attrs if replace_all or a.name == "Color 1"]:
            attrs.remove(attrs[name])
        attr = attrs.new("Color 1", "BYTE_COLOR", "CORNER")
        # color ではなく color_srgb に入れる。colorだと変換がかかり、0.2が51ではなく124で書き出される
        attr.data.foreach_set("color_srgb", [*(c * strength for c in rgb), 1.0] * len(attr.data))
        mesh.update()


def format_report(report):
    order = {"ERROR": 0, "WARN": 1, "INFO": 2}
    n = {k: sum(r[0] == k for r in report) for k in order}
    lines = [f"ERROR {n['ERROR']} / WARN {n['WARN']} / INFO {n['INFO']}"]
    lines += [f"[{lv}] {t}: {m}" for lv, t, m in sorted(report, key=lambda r: order[r[0]])]
    return "\n".join(lines)
