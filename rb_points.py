# -*- coding: utf-8 -*-


def _evenly_spaced_values(v0, v1, count):
    if count <= 1:
        return [(v0 + v1) * 0.5]

    if abs(v1 - v0) < 1e-9:
        return [v0 for _ in range(count)]

    vals = []
    for i in range(count):
        t = float(i) / float(count - 1)
        vals.append(v0 + (v1 - v0) * t)
    return vals


def _unique_points_mm(points, tol_mm=0.5):
    out = []
    for p in points:
        dup = False
        for q in out:
            if abs(p[0] - q[0]) <= tol_mm and abs(p[1] - q[1]) <= tol_mm:
                dup = True
                break
        if not dup:
            out.append(p)
    return out


def build_boundary_points_by_counts(min_x_mm, max_x_mm, min_y_mm, max_y_mm, inset_mm, cx_count, cy_count):
    """
    cx_count: so thanh theo phuong X => hang tren + hang duoi
    cy_count: so thanh theo phuong Y => canh trai + canh phai
    """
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

    x_vals = _evenly_spaced_values(dst_min_x, dst_max_x, max(2, int(cx_count)))
    y_vals = _evenly_spaced_values(dst_min_y, dst_max_y, max(2, int(cy_count)))

    pts = []

    # tren / duoi
    for x in x_vals:
        pts.append((x, dst_min_y))
        pts.append((x, dst_max_y))

    # trai / phai
    for y in y_vals:
        pts.append((dst_min_x, y))
        pts.append((dst_max_x, y))

    return _unique_points_mm(pts, 0.5)