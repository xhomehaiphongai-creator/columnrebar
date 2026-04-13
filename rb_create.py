# -*- coding: utf-8 -*-

import clr
clr.AddReference("RevitAPI")

import Autodesk.Revit.DB as DB
import Autodesk.Revit.DB.Structure as DBS

from rb_common import mm_to_ft, normalize_or_none
from rb_column import get_transform_of_column, get_local_extents_of_column
from rb_shape import set_double_param_if_exists


def _get_face_outward_dir(local_x, local_y, minx, maxx, miny, maxy, basis_x, basis_y):
    dx_min = abs(local_x - minx)
    dx_max = abs(local_x - maxx)
    dy_min = abs(local_y - miny)
    dy_max = abs(local_y - maxy)

    dmin = min(dx_min, dx_max, dy_min, dy_max)

    if dmin == dx_min:
        return basis_x.Negate()
    if dmin == dx_max:
        return basis_x
    if dmin == dy_min:
        return basis_y.Negate()
    return basis_y


def create_main_rebars_m17a(doc, col, bar_type, rebar_shape, boundary_pts_mm, system_length_ft, lb_ft):
    """
    Baseline on dinh cho M_17A:
    - Khong rotate
    - Khong move
    - Dat theo boundary cot
    - Chieu dung theo truc Z
    - x_dir lay theo mat cot gan nhat
    - Set:
        B = System Length
        C = Lb
    """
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
    minx = ext["minx"]
    miny = ext["miny"]
    minz = ext["minz"]
    maxx = ext["maxx"]
    maxy = ext["maxy"]

    created = []

    tx = DB.Transaction(doc, "CUR - Create Main Rebar M_17A")
    tx.Start()
    try:
        for pt_mm in boundary_pts_mm:
            px_ft = mm_to_ft(pt_mm[0])
            py_ft = mm_to_ft(pt_mm[1])

            local_origin = DB.XYZ(px_ft, py_ft, minz)
            world_origin = t.OfPoint(local_origin)

            # huong shape theo mat gan nhat cua cot
            x_dir = normalize_or_none(
                _get_face_outward_dir(
                    px_ft, py_ft, minx, maxx, miny, maxy, basis_x, basis_y
                )
            )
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

            # Theo logic baseline hien tai
            set_double_param_if_exists(rb, ["B"], system_length_ft)
            set_double_param_if_exists(rb, ["C"], lb_ft)

            created.append(rb)

        tx.Commit()
    except:
        tx.RollBack()
        raise

    return created