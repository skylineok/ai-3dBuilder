"""打印前的量化体检与交付判定。

两件事分开：
  analyze   只算指标（拓扑、壁厚、打印床），不判断能不能交付
  evaluate  按阈值给出 pass / warn / fail，fail 表示不建议直接打印
所有指标都是估算值，用来提前发现明显问题，不替代切片器预览和试打。
"""

from __future__ import annotations

import numpy as np
import trimesh
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

__all__ = ["ACCEPTANCE_VERSION", "analyze", "evaluate"]

ACCEPTANCE_VERSION = 1
THIN_WALL_FAIL_MM = 0.6


def _boundary_loop_count(boundary_edges: np.ndarray, vertex_count: int) -> int:
    """边界边连成的环数，近似等于表面破洞个数。"""
    if len(boundary_edges) == 0:
        return 0
    rows = np.concatenate([boundary_edges[:, 0], boundary_edges[:, 1]])
    cols = np.concatenate([boundary_edges[:, 1], boundary_edges[:, 0]])
    adjacency = coo_matrix(
        (np.ones(len(rows)), (rows, cols)), shape=(vertex_count, vertex_count)
    )
    _, labels = connected_components(adjacency, directed=False)
    used = np.unique(boundary_edges.ravel())
    return int(len(np.unique(labels[used])))


def _topology(mesh: trimesh.Trimesh) -> dict:
    edges = np.asarray(mesh.edges_sorted, dtype=np.int64)
    if len(edges):
        uniq, counts = np.unique(edges, axis=0, return_counts=True)
        boundary = uniq[counts == 1]
        non_manifold = uniq[counts > 2]
    else:
        boundary = np.empty((0, 2), dtype=np.int64)
        non_manifold = np.empty((0, 2), dtype=np.int64)

    areas = np.asarray(mesh.area_faces, dtype=float)
    degenerate = int((areas < 1e-8).sum())

    try:
        components = int(mesh.body_count)
    except Exception:
        components = 1

    return {
        "boundary_edges": int(len(boundary)),
        "holes": _boundary_loop_count(boundary, len(mesh.vertices)),
        "non_manifold_edges": int(len(non_manifold)),
        "degenerate_faces": degenerate,
        "components": components,
    }


def _wall_stats(
    mesh: trimesh.Trimesh, *, samples: int, min_wall_mm: float, seed: int = 0
) -> dict:
    """从表面点沿内法线打射线，量到对侧表面的距离，作为局部壁厚。"""
    areas = np.asarray(mesh.area_faces, dtype=float)
    total = float(areas.sum())
    if len(areas) == 0 or total <= 0:
        return {"min_mm": None, "p05_mm": None, "median_mm": None, "thin_ratio": None}

    count = min(int(samples), len(areas))
    rng = np.random.default_rng(seed)
    picks = rng.choice(len(areas), size=count, replace=False, p=areas / total)
    centers = np.asarray(mesh.triangles_center)[picks]
    normals = np.asarray(mesh.face_normals)[picks]
    origins = centers - normals * 0.01

    try:
        intersector = trimesh.ray.ray_triangle.RayMeshIntersector(mesh)
        locations, ray_ids, _ = intersector.intersects_location(
            origins, -normals, multiple_hits=False
        )
    except Exception as exc:
        return {
            "min_mm": None,
            "p05_mm": None,
            "median_mm": None,
            "thin_ratio": None,
            "error": f"{type(exc).__name__}: {exc}",
        }

    if len(locations) == 0:
        return {
            "min_mm": None,
            "p05_mm": None,
            "median_mm": None,
            "thin_ratio": None,
            "error": "射线全部未命中，模型可能不封闭",
        }

    distances = np.linalg.norm(locations - origins[ray_ids], axis=1)
    distances = distances[distances > 0.05]
    if len(distances) < 10:
        return {"min_mm": None, "p05_mm": None, "median_mm": None, "thin_ratio": None}

    return {
        "min_mm": round(float(distances.min()), 2),
        "p05_mm": round(float(np.percentile(distances, 5)), 2),
        "median_mm": round(float(np.median(distances)), 2),
        "thin_ratio": round(float((distances < min_wall_mm).mean()), 3),
        "samples": int(len(distances)),
    }


def _bed_fit(mesh: trimesh.Trimesh, bed_mm: tuple[float, float, float]) -> dict:
    extents = np.asarray(mesh.extents, dtype=float)
    bed = np.asarray(bed_mm, dtype=float)
    overflow = np.maximum(extents - bed, 0.0)
    return {
        "bed_mm": [round(float(v), 1) for v in bed],
        "extents_mm": [round(float(v), 1) for v in extents],
        "fits": bool(not np.any(overflow > 0)),
        "overflow_mm": [round(float(v), 1) for v in overflow],
    }


def analyze(
    mesh: trimesh.Trimesh,
    *,
    min_wall_mm: float = 0.8,
    bed_mm: tuple[float, float, float] = (256.0, 256.0, 256.0),
    ray_samples: int = 2000,
) -> dict:
    topology = _topology(mesh)
    wall = _wall_stats(mesh, samples=ray_samples, min_wall_mm=min_wall_mm)
    bed = _bed_fit(mesh, bed_mm)

    warnings: list[str] = []
    if topology["holes"]:
        warnings.append(f"表面有 {topology['holes']} 处破洞，共 {topology['boundary_edges']} 条边界边")
    if topology["non_manifold_edges"]:
        warnings.append(f"{topology['non_manifold_edges']} 条非流形边，切片器可能自行修补")
    if topology["degenerate_faces"]:
        warnings.append(f"{topology['degenerate_faces']} 个零面积三角面")
    if topology.get("components", 1) > 1:
        warnings.append(f"模型由 {topology['components']} 个独立壳体组成，确认是否需要合并或分开摆放")
    if wall.get("p05_mm") is not None and wall["p05_mm"] < min_wall_mm:
        warnings.append(f"局部壁厚偏薄：5% 分位 {wall['p05_mm']} mm，低于 {min_wall_mm} mm")
    if wall.get("thin_ratio") is not None and wall["thin_ratio"] > 0.02:
        warnings.append(f"{wall['thin_ratio']:.0%} 的表面采样点壁厚低于 {min_wall_mm} mm")
    if not bed["fits"]:
        warnings.append(
            "超出打印床 "
            + " × ".join(f"{v:g}" for v in bed["overflow_mm"])
            + " mm，需要分件或缩小"
        )

    return {
        "topology": topology,
        "wall": wall,
        "bed": bed,
        "warnings": warnings,
    }


def evaluate(
    *,
    mesh: trimesh.Trimesh,
    quality: dict,
    print_info: dict,
    size_mm: dict,
    target_height_mm: float | None = None,
    min_wall_mm: float = 0.8,
    base_mm: float = 0.0,
) -> dict:
    checks: list[dict] = []

    def add(check_id: str, status: str, message: str, value=None, threshold=None) -> None:
        checks.append(
            {
                "id": check_id,
                "status": status,
                "message": message,
                "value": value,
                "threshold": threshold,
            }
        )

    if mesh.is_watertight:
        add("watertight", "pass", "网格水密")
    else:
        add("watertight", "fail", "网格不水密，切片器可能拒绝或自行修补")

    if target_height_mm is not None:
        # 目标高度指模型本体，底板是额外叠加的
        actual = float(size_mm.get("z", 0.0)) - float(base_mm)
        delta = abs(actual - float(target_height_mm))
        if delta > 0.5:
            add(
                "height",
                "fail",
                f"本体高度 {actual:.2f} mm 与目标 {target_height_mm:.2f} mm 相差 {delta:.2f} mm",
                round(actual, 2),
                round(float(target_height_mm), 2),
            )
        else:
            add("height", "pass", f"本体高度 {actual:.2f} mm 符合目标", round(actual, 2))

    wall = quality.get("wall") or {}
    p05 = wall.get("p05_mm")
    if p05 is None:
        add("wall", "warn", "壁厚无法测量，建议在切片器里确认")
    elif p05 < THIN_WALL_FAIL_MM:
        add(
            "wall",
            "fail",
            f"5% 分位壁厚 {p05} mm，低于可打印下限 {THIN_WALL_FAIL_MM} mm",
            p05,
            THIN_WALL_FAIL_MM,
        )
    elif p05 < min_wall_mm:
        add("wall", "warn", f"5% 分位壁厚 {p05} mm，低于建议值 {min_wall_mm} mm", p05, min_wall_mm)
    else:
        add("wall", "pass", f"5% 分位壁厚 {p05} mm", p05, min_wall_mm)

    contact = print_info.get("contact_ratio")
    if contact is None:
        pass
    elif float(contact) < 0.03:
        add("bed_contact", "warn", f"底面接触率 {float(contact):.1%}，建议加底板或换姿态", contact, 0.03)
    else:
        add("bed_contact", "pass", f"底面接触率 {float(contact):.1%}", contact, 0.03)

    overhang = print_info.get("overhang_ratio")
    if overhang is None:
        pass
    elif float(overhang) > 0.25:
        add("overhang", "warn", f"悬垂面积占比 {float(overhang):.0%}，切片时需要支撑", overhang, 0.25)
    else:
        add("overhang", "pass", f"悬垂面积占比 {float(overhang):.0%}", overhang, 0.25)

    bed = quality.get("bed") or {}
    if bed.get("fits"):
        dims = " × ".join(f"{v:g}" for v in bed.get("bed_mm", []))
        add("bed_fit", "pass", f"尺寸在 {dims} mm 打印床内")
    else:
        add(
            "bed_fit",
            "warn",
            "超出打印床，需要分件或缩小",
            bed.get("overflow_mm"),
        )

    topology = quality.get("topology") or {}
    if topology.get("non_manifold_edges"):
        add(
            "non_manifold",
            "warn",
            f"{topology['non_manifold_edges']} 条非流形边",
            topology["non_manifold_edges"],
            0,
        )
    if topology.get("degenerate_faces"):
        add(
            "degenerate",
            "warn",
            f"{topology['degenerate_faces']} 个零面积三角面",
            topology["degenerate_faces"],
            0,
        )
    if topology.get("components", 1) > 1:
        add(
            "components",
            "warn",
            f"{topology['components']} 个独立壳体，确认是否需要合并或分开摆放",
            topology["components"],
            1,
        )
    if (print_info.get("open_layers") or 0) > 0:
        add(
            "open_layers",
            "warn",
            f"{print_info['open_layers']} 层截面不闭合，可能有自交或裂缝",
            print_info["open_layers"],
            0,
        )

    fails = [c for c in checks if c["status"] == "fail"]
    warns = [c for c in checks if c["status"] == "warn"]
    verdict = "fail" if fails else ("warn" if warns else "pass")
    return {
        "version": ACCEPTANCE_VERSION,
        "verdict": verdict,
        "deliverable": verdict != "fail",
        "checks": checks,
        "blocking": [c["message"] for c in fails],
        "warnings": [c["message"] for c in warns],
    }
