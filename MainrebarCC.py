# -*- coding: utf-8 -*-

import os
import math
import codecs
import traceback

import clr
clr.AddReference("RevitAPI")
clr.AddReference("RevitAPIUI")
clr.AddReference("System")
clr.AddReference("System.Windows.Forms")
clr.AddReference("System.Drawing")

from System import Int64
import Autodesk.Revit.DB as DB
import Autodesk.Revit.DB.Structure as DBS
import System.Windows.Forms as WinForms
import System.Drawing as Drawing

from pyrevit import revit, forms


doc = revit.doc
uidoc = revit.uidoc

THIS_DIR = os.path.dirname(__file__)
PUSHBUTTON_DIR = os.path.dirname(THIS_DIR)
LIB_DIR = os.path.join(PUSHBUTTON_DIR, "lib")

RUN_PATH = os.path.join(LIB_DIR, "Run.txt")
INF_PATH = os.path.join(LIB_DIR, "Inf.txt")
DEBUG_PATH = os.path.join(LIB_DIR, "MainrebarCC_debug.txt")

REBAR_SHAPE_NAME = "M_17A"
EXTRA_INSET_MM = 30.0
SHOW_DEBUG_UI = False


# =========================================================
# BASIC
# =========================================================
def mm_to_ft(mm):
    try:
        return DB.UnitUtils.ConvertToInternalUnits(float(mm), DB.UnitTypeId.Millimeters)
    except:
        return float(mm) / 304.8


def ft_to_mm(ft):
    try:
        return DB.UnitUtils.ConvertFromInternalUnits(float(ft), DB.UnitTypeId.Millimeters)
    except:
        return float(ft) * 304.8


def safe_str(v):
    try:
        if v is None:
            return ""
        return str(v).strip()
    except:
        return ""


def parse_float(v, default_value):
    try:
        return float(str(v).replace(",", "."))
    except:
        return float(default_value)


def parse_int(v, default_value):
    try:
        return int(round(parse_float(v, default_value)))
    except:
        return int(default_value)


def make_element_id(v):
    return DB.ElementId(Int64(int(v)))


def normalize_or_none(v):
    try:
        if v is None:
            return None
        if v.GetLength() < 1e-9:
            return None
        return v.Normalize()
    except:
        return None


def get_name(el):
    try:
        return el.Name
    except:
        try:
            return DB.Element.Name.GetValue(el)
        except:
            return ""


def fmt_mm(v):
    try:
        return "{0:.3f}".format(float(v))
    except:
        return safe_str(v)


# =========================================================
# DEBUG
# =========================================================
def write_debug(lines):
    f = codecs.open(DEBUG_PATH, "w", "utf-8")
    try:
        f.write("\r\n".join(lines))
    finally:
        f.close()


def show_debug_ui(title, lines):
    if not SHOW_DEBUG_UI:
        return

    text = "\r\n".join(lines)

    try:
        form = WinForms.Form()
        form.Text = title
        form.Width = 1200
        form.Height = 900
        form.StartPosition = WinForms.FormStartPosition.CenterScreen
        form.TopMost = True

        tb = WinForms.TextBox()
        tb.Multiline = True
        tb.ReadOnly = True
        tb.ScrollBars = WinForms.ScrollBars.Both
        tb.WordWrap = False
        tb.Dock = WinForms.DockStyle.Fill
        tb.Font = Drawing.Font("Consolas", 10.0)
        tb.Text = text

        form.Controls.Add(tb)
        form.ShowDialog()
        return
    except:
        pass

    forms.alert(text, title=title, warn_icon=False)


# =========================================================
# FILE IO
# =========================================================
def read_utf8_lines(path):
    if not os.path.exists(path):
        return []

    f = codecs.open(path, "r", "utf-8")
    try:
        return [x.rstrip("\r\n") for x in f.readlines()]
    finally:
        f.close()


def parse_key_value_file(path):
    data = {}
    for line in read_utf8_lines(path):
        s = line.strip()
        if not s or "=" not in s:
            continue
        k, v = s.split("=", 1)
        data[k.strip()] = v.strip()
    return data


def parse_run_file(path):
    lines = read_utf8_lines(path)

    general = {}
    segments = []

    current_section = None
    current_seg = None

    for raw in lines:
        s = raw.strip()
        if not s:
            continue

        if s == "[GENERAL]":
            current_section = "GENERAL"
            current_seg = None
            continue

        if s == "[SEGMENT]":
            current_section = "SEGMENT"
            current_seg = {
                "meta": {},
                "TC": [],
                "DC": [],
                "DK": []
            }
            segments.append(current_seg)
            continue

        if current_section == "GENERAL":
            if "=" in s:
                k, v = s.split("=", 1)
                general[k.strip()] = v.strip()
            continue

        if current_section == "SEGMENT" and current_seg is not None:
            if s.startswith("TC;"):
                item = {}
                parts = s.split(";")
                for p in parts[1:]:
                    if "=" in p:
                        k, v = p.split("=", 1)
                        item[k.strip()] = v.strip()
                current_seg["TC"].append(item)
                continue

            if s.startswith("DC;"):
                current_seg["DC"].append(s)
                continue

            if s.startswith("DK;"):
                current_seg["DK"].append(s)
                continue

            if "=" in s:
                k, v = s.split("=", 1)
                current_seg["meta"][k.strip()] = v.strip()

    return general, segments


def get_lowest_segment(segments):
    if not segments:
        return None
    return segments[0]


def get_value_with_source(run_general, segment, inf_data, keys, default_value=None):
    if inf_data is not None:
        for k in keys:
            if k in inf_data and safe_str(inf_data.get(k)):
                return inf_data.get(k), "INF", k

    if segment is not None:
        meta = segment.get("meta", {})
        for k in keys:
            if k in meta and safe_str(meta.get(k)):
                return meta.get(k), "SEGMENT.meta", k

    if run_general is not None:
        for k in keys:
            if k in run_general and safe_str(run_general.get(k)):
                return run_general.get(k), "GENERAL", k

    return default_value, "DEFAULT", ""


# =========================================================
# COLUMN
# =========================================================
def get_bbox(el):
    bb = el.get_BoundingBox(None)
    if bb is None:
        try:
            bb = el.get_BoundingBox(doc.ActiveView)
        except:
            bb = None
    return bb


def get_host_base_z_ft(host):
    bb = get_bbox(host)
    if bb is None:
        return 0.0
    return bb.Min.Z


def get_hosts_from_run_ids(run_general):
    hosts = []
    raw_ids = run_general.get("COLUMN_IDS", "")

    if not raw_ids or not safe_str(raw_ids):
        return hosts

    seen = set()

    for s in safe_str(raw_ids).split(","):
        sid = s.strip()
        if not sid:
            continue

        try:
            eid_int = int(sid)
        except:
            continue

        if eid_int in seen:
            continue
        seen.add(eid_int)

        try:
            e = doc.GetElement(make_element_id(eid_int))
            if e is not None:
                hosts.append(e)
        except:
            pass

    return hosts


def get_lowest_host(hosts):
    if not hosts:
        return None
    return sorted(hosts, key=lambda x: get_host_base_z_ft(x))[0]


def get_transform_of_column(col):
    try:
        t = col.GetTransform()
        if t:
            return t
    except:
        pass

    try:
        loc = col.Location
        if isinstance(loc, DB.LocationPoint):
            rot = loc.Rotation
            pt = loc.Point
            return DB.Transform.CreateRotationAtPoint(DB.XYZ.BasisZ, rot, pt)
    except:
        pass

    return DB.Transform.Identity


def _update_minmax(p, data):
    if p.X < data["minx"]:
        data["minx"] = p.X
    if p.Y < data["miny"]:
        data["miny"] = p.Y
    if p.Z < data["minz"]:
        data["minz"] = p.Z
    if p.X > data["maxx"]:
        data["maxx"] = p.X
    if p.Y > data["maxy"]:
        data["maxy"] = p.Y
    if p.Z > data["maxz"]:
        data["maxz"] = p.Z


def _scan_geom_local_extents(geom_elem, inv_t, data):
    for g in geom_elem:
        solid = g if isinstance(g, DB.Solid) else None

        if solid and solid.Volume > 1e-9:
            try:
                for edge in solid.Edges:
                    pts = edge.Tessellate()
                    for p in pts:
                        lp = inv_t.OfPoint(p)
                        _update_minmax(lp, data)
            except:
                pass

        elif isinstance(g, DB.GeometryInstance):
            try:
                inst_geom = g.GetInstanceGeometry()
                _scan_geom_local_extents(inst_geom, inv_t, data)
            except:
                pass


def get_local_extents_of_column(col, t):
    inv_t = t.Inverse

    data = {
        "minx": 1e100, "miny": 1e100, "minz": 1e100,
        "maxx": -1e100, "maxy": -1e100, "maxz": -1e100
    }

    opt = DB.Options()
    opt.ComputeReferences = False
    opt.IncludeNonVisibleObjects = True
    opt.DetailLevel = DB.ViewDetailLevel.Fine

    geom = col.get_Geometry(opt)
    if geom:
        _scan_geom_local_extents(geom, inv_t, data)

    if data["minx"] > data["maxx"]:
        bb = col.get_BoundingBox(None)
        if bb is None:
            raise Exception("Khong doc duoc bounding box cua cot.")

        corners = [
            DB.XYZ(bb.Min.X, bb.Min.Y, bb.Min.Z),
            DB.XYZ(bb.Min.X, bb.Min.Y, bb.Max.Z),
            DB.XYZ(bb.Min.X, bb.Max.Y, bb.Min.Z),
            DB.XYZ(bb.Min.X, bb.Max.Y, bb.Max.Z),
            DB.XYZ(bb.Max.X, bb.Min.Y, bb.Min.Z),
            DB.XYZ(bb.Max.X, bb.Min.Y, bb.Max.Z),
            DB.XYZ(bb.Max.X, bb.Max.Y, bb.Min.Z),
            DB.XYZ(bb.Max.X, bb.Max.Y, bb.Max.Z),
        ]

        for p in corners:
            lp = inv_t.OfPoint(p)
            _update_minmax(lp, data)

    return data


def get_system_length_ft(col):
    try:
        p = col.LookupParameter("System Length")
        if p and p.StorageType == DB.StorageType.Double:
            val = p.AsDouble()
            if val and val > 0:
                return val
    except:
        pass

    for bip in [
        DB.BuiltInParameter.CURVE_ELEM_LENGTH,
        DB.BuiltInParameter.INSTANCE_LENGTH_PARAM
    ]:
        try:
            p = col.get_Parameter(bip)
            if p and p.StorageType == DB.StorageType.Double:
                val = p.AsDouble()
                if val and val > 0:
                    return val
        except:
            pass

    bb = get_bbox(col)
    if bb is not None:
        h = bb.Max.Z - bb.Min.Z
        if h > 0:
            return h

    raise Exception("Khong doc duoc System Length cua cot.")


# =========================================================
# SHAPE / BAR TYPE
# =========================================================
def get_param_str(elem, bip=None, pname=None):
    try:
        p = None
        if bip is not None:
            p = elem.get_Parameter(bip)
        elif pname:
            p = elem.LookupParameter(pname)

        if p is None:
            return ""

        try:
            s = p.AsString()
            if s:
                return s.strip()
        except:
            pass

        try:
            s = p.AsValueString()
            if s:
                return s.strip()
        except:
            pass
    except:
        pass
    return ""


def get_rebar_shape_labels(rs):
    vals = []

    try:
        vals.append(safe_str(rs.Name))
    except:
        pass

    vals.append(get_param_str(rs, DB.BuiltInParameter.SYMBOL_NAME_PARAM))
    vals.append(get_param_str(rs, DB.BuiltInParameter.ALL_MODEL_TYPE_NAME))
    vals.append(get_param_str(rs, pname="Shape"))
    vals.append(get_param_str(rs, pname="Shape Name"))
    vals.append(get_param_str(rs, pname="Type Name"))

    out = []
    seen = set()
    for v in vals:
        key = safe_str(v).lower()
        if key and key not in seen:
            seen.add(key)
            out.append(v)
    return out


def find_rebar_shape_flexible(target_name):
    target = safe_str(target_name).lower()
    all_shapes = list(DB.FilteredElementCollector(doc).OfClass(DBS.RebarShape))

    for rs in all_shapes:
        labels = get_rebar_shape_labels(rs)
        for lb in labels:
            if safe_str(lb).lower() == target:
                return rs

    for rs in all_shapes:
        labels = get_rebar_shape_labels(rs)
        for lb in labels:
            if target in safe_str(lb).lower():
                return rs

    return None


def find_bar_type_by_name_exact(name):
    target = safe_str(name).upper()
    if not target:
        return None

    bars = list(DB.FilteredElementCollector(doc).OfClass(DBS.RebarBarType))
    if not bars:
        return None

    for bt in bars:
        try:
            p = bt.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM)
            if p and safe_str(p.AsString()).upper() == target:
                return bt
        except:
            pass

    for bt in bars:
        try:
            if safe_str(bt.Name).upper() == target:
                return bt
        except:
            pass

    return None


def find_bar_type_by_name_contains(name):
    target = safe_str(name).upper()
    if not target:
        return None

    bars = list(DB.FilteredElementCollector(doc).OfClass(DBS.RebarBarType))
    if not bars:
        return None

    for bt in bars:
        try:
            p = bt.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM)
            if p and target in safe_str(p.AsString()).upper():
                return bt
        except:
            pass

    for bt in bars:
        try:
            if target in safe_str(bt.Name).upper():
                return bt
        except:
            pass

    return None


def get_rebar_bar_diameter_ft(bar_type):
    try:
        p = bar_type.get_Parameter(DB.BuiltInParameter.REBAR_BAR_DIAMETER)
        if p and p.StorageType == DB.StorageType.Double:
            d = p.AsDouble()
            if d and d > 0:
                return d
    except:
        pass

    try:
        p = bar_type.get_Parameter(DB.BuiltInParameter.REBAR_MODEL_BAR_DIAMETER)
        if p and p.StorageType == DB.StorageType.Double:
            d = p.AsDouble()
            if d and d > 0:
                return d
    except:
        pass

    raise Exception("Khong doc duoc duong kinh RebarBarType.")


def parse_bar_name_and_diameter_mm(raw_value):
    s = safe_str(raw_value).upper()
    if not s:
        return None, None

    if s.startswith("D"):
        try:
            return s, float(s[1:].strip())
        except:
            return s, None

    digits = []
    for ch in s:
        if ch.isdigit() or ch == ".":
            digits.append(ch)

    if digits:
        try:
            return None, float("".join(digits))
        except:
            pass

    return s, None


def find_bar_type_by_diameter_mm(dia_mm, tol_mm=1.0):
    if dia_mm is None:
        return None

    bars = list(DB.FilteredElementCollector(doc).OfClass(DBS.RebarBarType))
    if not bars:
        return None

    best = None
    best_diff = None

    for bt in bars:
        try:
            d_ft = get_rebar_bar_diameter_ft(bt)
            d_mm = DB.UnitUtils.ConvertFromInternalUnits(d_ft, DB.UnitTypeId.Millimeters)
        except:
            continue

        diff = abs(d_mm - dia_mm)
        if best is None or diff < best_diff:
            best = bt
            best_diff = diff

    if best is not None and best_diff <= tol_mm:
        return best

    return best


def get_main_bar_type(raw_value, debug_lines):
    debug_lines.append("BAR SEARCH:")
    debug_lines.append("  raw = {}".format(safe_str(raw_value)))

    bar_name, dia_mm = parse_bar_name_and_diameter_mm(raw_value)
    debug_lines.append("  parsed_name = {}".format(bar_name))
    debug_lines.append("  parsed_dia  = {}".format(dia_mm))

    if bar_name:
        bt = find_bar_type_by_name_exact(bar_name)
        if bt is not None:
            debug_lines.append("  SELECT = exact name match")
            return bt

        bt = find_bar_type_by_name_contains(bar_name)
        if bt is not None:
            debug_lines.append("  SELECT = contains name match")
            return bt

    if dia_mm is not None:
        bt = find_bar_type_by_diameter_mm(dia_mm)
        if bt is not None:
            debug_lines.append("  SELECT = nearest diameter match")
            return bt

    debug_lines.append("  SELECT = NONE")
    return None


def set_double_param_if_exists(elem, param_names, value):
    for n in param_names:
        try:
            p = elem.LookupParameter(n)
            if p and (not p.IsReadOnly) and p.StorageType == DB.StorageType.Double:
                p.Set(value)
                return True
        except:
            pass
    return False


# =========================================================
# COUNTS / POINTS
# =========================================================
def infer_counts_from_tc(segment):
    if segment is None:
        return 2, 2

    pts = segment.get("TC", [])
    if not pts:
        return 2, 2

    xs = []
    ys = []

    for item in pts:
        try:
            xs.append(round(parse_float(item.get("X", 0), 0), 6))
            ys.append(round(parse_float(item.get("Y", 0), 0), 6))
        except:
            pass

    cx = len(sorted(set(xs))) if xs else 2
    cy = len(sorted(set(ys))) if ys else 2

    if cx < 2:
        cx = 2
    if cy < 2:
        cy = 2

    return cx, cy


def evenly_spaced_values(v0, v1, count):
    if count <= 1:
        return [(v0 + v1) * 0.5]

    if abs(v1 - v0) < 1e-9:
        return [v0 for _ in range(count)]

    vals = []
    for i in range(count):
        t = float(i) / float(count - 1)
        vals.append(v0 + (v1 - v0) * t)
    return vals


def add_or_keep_point_with_face(out_list, x, y, face, tol_mm=0.5):
    for item in out_list:
        if abs(item["x"] - x) <= tol_mm and abs(item["y"] - y) <= tol_mm:
            return
    out_list.append({"x": x, "y": y, "face": face})


def build_boundary_points_with_faces(min_x_mm, max_x_mm, min_y_mm, max_y_mm, inset_mm, cx_count, cy_count):
    dst_min_x = min_x_mm + inset_mm
    dst_max_x = max_x_mm - inset_mm
    dst_min_y = min_y_mm + inset_mm
    dst_max_y = max_y_mm - inset_mm

    if dst_min_x > dst_max_x:
        midx = (min_x_mm + max_x_mm) * 0.5
        dst_min_x = midx
        dst_max_x = midx

    if dst_min_y > dst_max_y:
        midy = (min_y_mm + max_y_mm) * 0.5
        dst_min_y = midy
        dst_max_y = midy

    x_vals = evenly_spaced_values(dst_min_x, dst_max_x, max(2, int(cx_count)))
    y_vals = evenly_spaced_values(dst_min_y, dst_max_y, max(2, int(cy_count)))

    items = []

    # Quy tac uu tien mat de tranh sai huong:
    # - cx > cy  : uu tien TOP/BOTTOM
    # - cy >= cx : uu tien LEFT/RIGHT
    row_first = (cx_count > cy_count)

    if row_first:
        for x in x_vals:
            add_or_keep_point_with_face(items, x, dst_min_y, "BOTTOM")
            add_or_keep_point_with_face(items, x, dst_max_y, "TOP")

        for y in y_vals:
            add_or_keep_point_with_face(items, dst_min_x, y, "LEFT")
            add_or_keep_point_with_face(items, dst_max_x, y, "RIGHT")
    else:
        for y in y_vals:
            add_or_keep_point_with_face(items, dst_min_x, y, "LEFT")
            add_or_keep_point_with_face(items, dst_max_x, y, "RIGHT")

        for x in x_vals:
            add_or_keep_point_with_face(items, x, dst_min_y, "BOTTOM")
            add_or_keep_point_with_face(items, x, dst_max_y, "TOP")

    return items


# =========================================================
# M_17A COMPENSATION
# =========================================================
def get_face_dir(face_name, basis_x, basis_y):
    if face_name == "LEFT":
        return basis_x.Negate()
    if face_name == "RIGHT":
        return basis_x
    if face_name == "BOTTOM":
        return basis_y.Negate()
    return basis_y


def get_m17a_compensated_local_point(px_ft, py_ft, face_name, bar_radius_ft):
    # Da test tu debug thuc te
    r = bar_radius_ft

    if face_name == "LEFT":
        return px_ft + r, py_ft - r

    if face_name == "RIGHT":
        return px_ft - r, py_ft + r

    if face_name == "TOP":
        return px_ft - (2.0 * r), py_ft

    if face_name == "BOTTOM":
        return px_ft, py_ft + (2.0 * r)

    return px_ft, py_ft


# =========================================================
# CREATE
# =========================================================
def create_main_rebars_m17a(col, bar_type, rebar_shape, point_items, system_length_ft, lb_ft, debug_lines):
    host_data = DBS.RebarHostData.GetRebarHostData(col)
    if host_data is None:
        raise Exception("Element duoc chon khong ho tro host rebar.")

    try:
        if not host_data.IsValidHost():
            raise Exception("Cot hien tai chua la valid rebar host.")
    except:
        pass

    t = get_transform_of_column(col)

    basis_x = normalize_or_none(t.BasisX)
    basis_y = normalize_or_none(t.BasisY)
    basis_z = normalize_or_none(t.BasisZ)

    if basis_x is None:
        basis_x = DB.XYZ.BasisX
    if basis_y is None:
        basis_y = DB.XYZ.BasisY
    if basis_z is None:
        basis_z = DB.XYZ.BasisZ

    ext = get_local_extents_of_column(col, t)
    minz = ext["minz"]

    bar_dia_ft = get_rebar_bar_diameter_ft(bar_type)
    bar_radius_ft = bar_dia_ft * 0.5

    created = []

    tx = DB.Transaction(doc, "CUR - Create Main Rebar M_17A")
    tx.Start()
    try:
        for item in point_items:
            px_mm = item["x"]
            py_mm = item["y"]
            face_name = item["face"]

            px_ft = mm_to_ft(px_mm)
            py_ft = mm_to_ft(py_mm)

            ins_x_ft, ins_y_ft = get_m17a_compensated_local_point(
                px_ft, py_ft, face_name, bar_radius_ft
            )

            local_origin = DB.XYZ(ins_x_ft, ins_y_ft, minz)
            world_origin = t.OfPoint(local_origin)

            x_dir = normalize_or_none(get_face_dir(face_name, basis_x, basis_y))
            y_dir = basis_z

            if x_dir is None:
                raise Exception("Khong xac dinh duoc huong rebar.")

            rb = DBS.Rebar.CreateFromRebarShape(
                doc,
                rebar_shape,
                bar_type,
                col,
                world_origin,
                x_dir,
                y_dir
            )

            if rb is None:
                raise Exception("Tao rebar that bai.")

            set_double_param_if_exists(rb, ["B"], system_length_ft)
            set_double_param_if_exists(rb, ["C"], lb_ft)

            created.append(rb)

            debug_lines.append(
                "  create face={} | expected=({}, {}) | insert=({}, {})".format(
                    face_name,
                    fmt_mm(px_mm), fmt_mm(py_mm),
                    fmt_mm(ft_to_mm(ins_x_ft)), fmt_mm(ft_to_mm(ins_y_ft))
                )
            )

        tx.Commit()
    except:
        tx.RollBack()
        raise

    return created


# =========================================================
# MAIN
# =========================================================
def main():
    debug = []
    try:
        debug.append("========== MAINREBAR DEBUG ==========")
        debug.append("THIS_DIR  = {}".format(THIS_DIR))
        debug.append("LIB_DIR   = {}".format(LIB_DIR))
        debug.append("RUN_PATH  = {}".format(RUN_PATH))
        debug.append("INF_PATH  = {}".format(INF_PATH))
        debug.append("")

        if not os.path.exists(RUN_PATH):
            raise Exception("Khong tim thay Run.txt: {}".format(RUN_PATH))

        if not os.path.exists(INF_PATH):
            raise Exception("Khong tim thay Inf.txt: {}".format(INF_PATH))

        run_general, segments = parse_run_file(RUN_PATH)
        inf_data = parse_key_value_file(INF_PATH)
        segment = get_lowest_segment(segments)

        hosts = get_hosts_from_run_ids(run_general)
        if not hosts:
            raise Exception("Khong doc duoc cot tu Run.txt")

        col = get_lowest_host(hosts)
        if col is None:
            raise Exception("Khong tim duoc cot duoi cung")

        rebar_shape = find_rebar_shape_flexible(REBAR_SHAPE_NAME)
        if rebar_shape is None:
            raise Exception("Khong tim thay RebarShape: {}".format(REBAR_SHAPE_NAME))

        main_bar_raw, main_bar_src, main_bar_key = get_value_with_source(
            run_general, segment, inf_data,
            ["main_bar", "MAIN_BAR"],
            "D18"
        )
        main_bar_name = safe_str(main_bar_raw)

        bar_type = get_main_bar_type(main_bar_name, debug)
        if bar_type is None:
            raise Exception("Khong tim thay RebarBarType tu main_bar = {}".format(main_bar_name))

        bar_dia_ft = get_rebar_bar_diameter_ft(bar_type)
        bar_dia_mm = ft_to_mm(bar_dia_ft)

        cx_count, cy_count = infer_counts_from_tc(segment)

        lb_raw, lb_src, lb_key = get_value_with_source(
            run_general, segment, inf_data,
            ["Lb_mm", "LB_MM", "lb_mm"],
            350
        )
        lb_mm = parse_float(lb_raw, 350)
        lb_ft = mm_to_ft(lb_mm)

        system_length_ft = get_system_length_ft(col)

        t = get_transform_of_column(col)
        ext = get_local_extents_of_column(col, t)

        min_x_mm = ft_to_mm(ext["minx"])
        max_x_mm = ft_to_mm(ext["maxx"])
        min_y_mm = ft_to_mm(ext["miny"])
        max_y_mm = ft_to_mm(ext["maxy"])

        bar_radius_mm = ft_to_mm(bar_dia_ft * 0.5)
        total_inset_mm = bar_radius_mm + EXTRA_INSET_MM

        point_items = build_boundary_points_with_faces(
            min_x_mm, max_x_mm,
            min_y_mm, max_y_mm,
            total_inset_mm,
            cx_count,
            cy_count
        )

        debug.append("")
        debug.append("SUMMARY:")
        debug.append("  Column        = {}".format(col.Id))
        debug.append("  main_bar_raw  = {} | source={} | key={}".format(main_bar_name, main_bar_src, main_bar_key))
        debug.append("  dia_mm        = {}".format(fmt_mm(bar_dia_mm)))
        debug.append("  cx_count      = {}".format(cx_count))
        debug.append("  cy_count      = {}".format(cy_count))
        debug.append("  Lb_mm         = {}".format(fmt_mm(lb_mm)))
        debug.append("  system_len_mm = {}".format(fmt_mm(ft_to_mm(system_length_ft))))
        debug.append("  extra_inset   = {}".format(fmt_mm(EXTRA_INSET_MM)))
        debug.append("  total_inset   = {}".format(fmt_mm(total_inset_mm)))
        debug.append("")

        debug.append("POINTS:")
        for i, item in enumerate(point_items):
            debug.append(
                "  [{}] X={} | Y={} | face={}".format(
                    i + 1,
                    fmt_mm(item["x"]),
                    fmt_mm(item["y"]),
                    item["face"]
                )
            )
        debug.append("")

        created = create_main_rebars_m17a(
            col,
            bar_type,
            rebar_shape,
            point_items,
            system_length_ft,
            lb_ft,
            debug
        )

        debug.append("")
        debug.append("CREATED:")
        debug.append("  total = {}".format(len(created)))
        for i, rb in enumerate(created):
            try:
                rid = rb.Id
            except:
                rid = "?"
            debug.append("  [{}] RebarId={}".format(i + 1, rid))

        debug.append("")
        debug.append("========== END ==========")

        write_debug(debug)
        show_debug_ui("MAINREBAR DEBUG", debug)
        return

    except Exception as ex:
        debug.append("")
        debug.append("ERROR:")
        debug.append(str(ex))
        debug.append("")
        debug.append("TRACEBACK:")
        debug.append(traceback.format_exc())
        write_debug(debug)
        show_debug_ui("MAINREBAR DEBUG - ERROR", debug)
        forms.alert(str(ex), title="THÉP CỘT CUR")
        return


if __name__ == "__main__":
    main()