# -*- coding: utf-8 -*-

import os
import sys

THIS_DIR = os.path.dirname(__file__)
if THIS_DIR not in sys.path:
    sys.path.append(THIS_DIR)

import clr
clr.AddReference("RevitAPI")

import Autodesk.Revit.DB as DB
import Autodesk.Revit.DB.Structure as DBS

from rb_common import mm_to_ft, ft_to_mm, normalize_or_none, fmt_mm
from rb_column import get_transform_of_column, get_local_extents_of_column
from rb_shape import set_double_param_if_exists, get_rebar_bar_diameter_ft


def _get_point_bounds_mm(points_mm):
    xs = [p[0] for p in points_mm]
    ys = [p[1] for p in points_mm]
    return min(xs), max(xs), min(ys), max(ys)


def _classify_face_for_point(pt_mm, all_pts_mm, cx_count, cy_count, tol_mm=1.0):
    x, y = pt_mm
    min_x, max_x, min_y, max_y = _get_point_bounds_mm(all_pts_mm)

    on_left = abs(x - min_x) <= tol_mm
    on_right = abs(x - max_x) <= tol_mm
    on_bottom = abs(y - min_y) <= tol_mm
    on_top = abs(y - max_y) <= tol_mm

    if on_top and not on_left and not on_right:
        return "TOP"
    if on_bottom and not on_left and not on_right:
        return "BOTTOM"
    if on_left and not on_top and not on_bottom:
        return "LEFT"
    if on_right and not on_top and not on_bottom:
        return "RIGHT"

    if (on_left or on_right) and (on_top or on_bottom):
        prefer_row = True
        if cy_count > cx_count:
            prefer_row = False

        if prefer_row:
            if on_top:
                return "TOP"
            return "BOTTOM"
        else:
            if on_left:
                return "LEFT"
            return "RIGHT"

    if on_top:
        return "TOP"
    if on_bottom:
        return "BOTTOM"
    if on_left:
        return "LEFT"
    if on_right:
        return "RIGHT"

    return "TOP"


def _get_face_dir(face_name, basis_x, basis_y):
    if face_name == "LEFT":
        return basis_x.Negate()
    if face_name == "RIGHT":
        return basis_x
    if face_name == "BOTTOM":
        return basis_y.Negate()
    return basis_y


def _get_m17a_compensated_local_point(px_ft, py_ft, face_name, bar_radius_ft):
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


def _get_rebar_vertical_leg_local_xy_mm(doc, rebar, inv_t):
    try:
        curves = rebar.GetCenterlineCurves(
            False, False, False,
            DBS.MultiplanarOption.IncludeAllMultiplanarCurves,
            0
        )

        best_len = None
        best_mid = None

        for c in curves:
            try:
                p0 = c.GetEndPoint(0)
                p1 = c.GetEndPoint(1)
            except:
                continue

            v = p1 - p0
            try:
                l = v.GetLength()
            except:
                continue

            if l < 1e-9:
                continue

            d = v.Normalize()
            if abs(d.Z) >= 0.95:
                mid = DB.XYZ(
                    (p0.X + p1.X) * 0.5,
                    (p0.Y + p1.Y) * 0.5,
                    (p0.Z + p1.Z) * 0.5
                )
                if best_mid is None or l > best_len:
                    best_len = l
                    best_mid = mid

        if best_mid is not None:
            lp = inv_t.OfPoint(best_mid)
            return ft_to_mm(lp.X), ft_to_mm(lp.Y)
    except:
        pass

    try:
        bb = rebar.get_BoundingBox(None)
        if bb is None:
            bb = rebar.get_BoundingBox(doc.ActiveView)

        if bb is not None:
            mid = DB.XYZ(
                (bb.Min.X + bb.Max.X) * 0.5,
                (bb.Min.Y + bb.Max.Y) * 0.5,
                (bb.Min.Z + bb.Max.Z) * 0.5
            )
            lp = inv_t.OfPoint(mid)
            return ft_to_mm(lp.X), ft_to_mm(lp.Y)
    except:
        pass

    return None, None


def _build_lr_pairs(points_mm, center_x_mm, tol_y_mm=1.0):
    left = []
    right = []

    for i, pt in enumerate(points_mm):
        if pt[0] < center_x_mm:
            left.append((i, pt))
        elif pt[0] > center_x_mm:
            right.append((i, pt))

    left = sorted(left, key=lambda x: x[1][1])
    right = sorted(right, key=lambda x: x[1][1])

    pairs = []
    used = set()

    for li, lp in left:
        best = None
        best_err = None
        for rj, rp in right:
            if rj in used:
                continue
            err = abs(lp[1] - rp[1])
            if best is None or err < best_err:
                best = (rj, rp)
                best_err = err

        if best is not None:
            used.add(best[0])
            pairs.append((li, best[0]))

    return pairs


def build_symmetry_debug(doc, col, expected_pts_mm, created_rebars):
    lines = []
    try:
        t = get_transform_of_column(col)
        inv_t = t.Inverse
        ext = get_local_extents_of_column(col, t)

        center_x_mm = ft_to_mm((ext["minx"] + ext["maxx"]) * 0.5)
        center_y_mm = ft_to_mm((ext["miny"] + ext["maxy"]) * 0.5)

        actual_pts_mm = []
        for rb in created_rebars:
            ax, ay = _get_rebar_vertical_leg_local_xy_mm(doc, rb, inv_t)
            actual_pts_mm.append((ax, ay))

        lines.append("SYMMETRY DEBUG")
        lines.append("  center_x = {}".format(fmt_mm(center_x_mm)))
        lines.append("  center_y = {}".format(fmt_mm(center_y_mm)))
        lines.append("")

        lines.append("EACH BAR (expected vs actual vertical-leg center)")
        for i in range(min(len(expected_pts_mm), len(actual_pts_mm))):
            ex, ey = expected_pts_mm[i]
            ax, ay = actual_pts_mm[i]
            dx = None if ax is None else (ax - ex)
            dy = None if ay is None else (ay - ey)

            lines.append(
                "  [{}] exp=({}, {})  act=({}, {})  d=({}, {})".format(
                    i + 1,
                    fmt_mm(ex), fmt_mm(ey),
                    fmt_mm(ax), fmt_mm(ay),
                    fmt_mm(dx), fmt_mm(dy)
                )
            )

        lines.append("")
        lines.append("LEFT-RIGHT PAIRS")

        pairs = _build_lr_pairs(expected_pts_mm, center_x_mm, 1.0)
        for k, pair in enumerate(pairs):
            li, ri = pair

            ley = expected_pts_mm[li][1]
            rey = expected_pts_mm[ri][1]

            lay = actual_pts_mm[li][1]
            ray = actual_pts_mm[ri][1]
            lax = actual_pts_mm[li][0]
            rax = actual_pts_mm[ri][0]

            sym_err_x = None
            y_pair_err = None

            if lax is not None and rax is not None:
                sym_err_x = (lax + rax) - (2.0 * center_x_mm)

            if lay is not None and ray is not None:
                y_pair_err = lay - ray

            lines.append(
                "  Pair[{}] L#{} <-> R#{} | expY=({}, {}) | actY=({}, {}) | symXErr={} | pairYErr={}".format(
                    k + 1,
                    li + 1, ri + 1,
                    fmt_mm(ley), fmt_mm(rey),
                    fmt_mm(lay), fmt_mm(ray),
                    fmt_mm(sym_err_x),
                    fmt_mm(y_pair_err)
                )
            )

        lines.append("")
        return lines

    except Exception as ex:
        lines.append("SYMMETRY DEBUG ERROR: {}".format(str(ex)))
        return lines


def create_main_rebars_m17a(doc, col, bar_type, rebar_shape, boundary_pts_mm, system_length_ft, lb_ft, cx_count, cy_count):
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
        for pt_mm in boundary_pts_mm:
            px_ft = mm_to_ft(pt_mm[0])
            py_ft = mm_to_ft(pt_mm[1])

            face_name = _classify_face_for_point(pt_mm, boundary_pts_mm, cx_count, cy_count, 1.0)

            ins_x_ft, ins_y_ft = _get_m17a_compensated_local_point(px_ft, py_ft, face_name, bar_radius_ft)

            local_origin = DB.XYZ(ins_x_ft, ins_y_ft, minz)
            world_origin = t.OfPoint(local_origin)

            x_dir = normalize_or_none(_get_face_dir(face_name, basis_x, basis_y))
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

        tx.Commit()
    except:
        tx.RollBack()
        raise

    return created