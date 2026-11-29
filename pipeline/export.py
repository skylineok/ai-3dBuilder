"""导出：STL 给切片器，3MF 带毫米单位，GLB 给网页预览。"""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

import numpy as np
import trimesh

__all__ = ["export_mesh", "write_3mf", "write_report"]

_CONTENT_TYPES = """<?xml version="1.0" encoding="UTF-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>
</Types>"""

_RELS = """<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>
</Relationships>"""


def write_3mf(mesh: trimesh.Trimesh, path: str | Path, name: str = "model") -> Path:
    """写最小可用 3MF：单位毫米 + 单个对象 + 可选每面颜色。

    不用 trimesh 自带的 3MF 导出，是为了把 unit="millimeter" 明确写进去——
    切片器对这个字段的信任程度远高于 STL 的约定俗成。网格带顶点色时，
    把每面平均颜色写成 3MF 颜色资源（p1/p2/p3），Bambu Studio / Windows
    3D 查看器都能显示。
    """
    path = Path(path)
    vertices = np.asarray(mesh.vertices, dtype=float)
    faces = np.asarray(mesh.faces, dtype=np.int64)

    v_lines = [
        f'<vertex x="{v[0]:.4f}" y="{v[1]:.4f}" z="{v[2]:.4f}"/>' for v in vertices
    ]

    palette, face_color_ids = _face_color_palette(mesh)
    f_lines = []
    for i, f in enumerate(faces):
        if face_color_ids is not None:
            cid = face_color_ids[i]
            f_lines.append(
                f'<triangle v1="{f[0]}" v2="{f[1]}" v3="{f[2]}" '
                f'p1="{cid}" p2="{cid}" p3="{cid}"/>'
            )
        else:
            f_lines.append(f'<triangle v1="{f[0]}" v2="{f[1]}" v3="{f[2]}"/>')

    color_resources = ""
    if palette:
        color_resources = "".join(
            f'<color id="{cid}"><srgb>{r / 255:.3f} {g / 255:.3f} {b / 255:.3f} 1</srgb></color>'
            for key, cid in sorted(palette.items(), key=lambda kv: kv[1])
            for r, g, b in (key,)
        )

    model = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<model unit="millimeter" xml:lang="en-US" '
        'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">\n'
        '<resources><object id="1" type="model" name="{name}"><mesh>\n'
        f'<vertices>{"".join(v_lines)}</vertices>\n'
        f'<triangles>{"".join(f_lines)}</triangles>\n'
        '</mesh></object>'
        f'{color_resources}'
        '</resources>\n'
        '<build><item objectid="1"/></build>\n'
        '</model>'
    )

    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", _CONTENT_TYPES)
        zf.writestr("_rels/.rels", _RELS)
        zf.writestr("3D/3dmodel.model", model)
    return path


def _face_color_palette(mesh: trimesh.Trimesh) -> tuple[dict | None, list[int] | None]:
    """顶点色 -> 每面平均色 + 量化调色板（4bit/通道），无颜色返回 (None, None)。"""
    if getattr(mesh.visual, "kind", None) != "vertex":
        return None, None
    vc = np.asarray(mesh.visual.vertex_colors, dtype=np.uint8)
    if len(vc) != len(mesh.vertices):
        return None, None
    fc = vc[mesh.faces].mean(axis=1)[:, :3]
    quantized = (np.round(fc / 16.0) * 16).clip(0, 255).astype(np.uint8)
    palette: dict[int, tuple[int, int, int]] = {}
    ids: list[int] = []
    for row in quantized:
        key = tuple(int(v) for v in row)
        cid = palette.get(key)
        if cid is None:
            cid = len(palette) + 2  # 颜色 id 从 2 开始（1 被 object 占用）
            palette[key] = cid
        ids.append(cid)
    return palette, ids


def export_mesh(
    mesh: trimesh.Trimesh,
    out_dir: str | Path,
    stem: str = "model",
    formats: tuple[str, ...] = ("stl", "3mf", "glb"),
) -> dict[str, str]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    written: dict[str, str] = {}

    for fmt in formats:
        target = out_dir / f"{stem}.{fmt}"
        if fmt == "3mf":
            write_3mf(mesh, target, name=stem)
        elif fmt == "glb":
            mesh.export(target, file_type="glb")
        else:
            mesh.export(target, file_type="stl")
        written[fmt] = str(target)
    return written


def write_report(report: dict, out_dir: str | Path, stem: str = "model") -> dict[str, str]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    json_path = out_dir / f"{stem}.report.json"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    acceptance = report.get("acceptance") or {}
    verdict = {"pass": "通过", "warn": "有风险", "fail": "不通过"}.get(
        acceptance.get("verdict"), "未判定"
    )

    lines = ["# 打印体检", "", f"**验收：{verdict}**", ""]
    size = report.get("size_mm", {})
    lines.append(f"尺寸：{size.get('x')} × {size.get('y')} × {size.get('z')} mm")
    mesh_info = report.get("mesh", {})
    lines.append(f"网格：{mesh_info.get('faces')} 面，水密 {mesh_info.get('watertight')}")
    print_info = report.get("print", {})
    metrics = []
    if print_info.get("contact_ratio") is not None:
        metrics.append(f"接触率：{print_info['contact_ratio']}")
    if print_info.get("overhang_ratio") is not None:
        metrics.append(f"悬垂占比：{print_info['overhang_ratio']}")
    if print_info.get("min_feature_mm") is not None:
        metrics.append(f"最小特征：{print_info['min_feature_mm']} mm")
    if metrics:
        lines.append("　".join(metrics))

    checks = acceptance.get("checks") or []
    if checks:
        status_text = {"pass": "通过", "warn": "注意", "fail": "不通过"}
        lines += ["", "## 验收项", "", "| 检查 | 结果 | 说明 |", "| --- | --- | --- |"]
        lines += [
            f"| {c['id']} | {status_text.get(c['status'], c['status'])} | {c['message']} |"
            for c in checks
        ]

    wall = (report.get("quality") or {}).get("wall") or {}
    topology = (report.get("quality") or {}).get("topology") or {}
    if wall or topology:
        lines += ["", "## 量化指标", ""]
        if topology:
            lines.append(
                f"- 破洞 {topology.get('holes')} 处，边界边 {topology.get('boundary_edges')}，"
                f"非流形边 {topology.get('non_manifold_edges')}，零面积面 {topology.get('degenerate_faces')}，"
                f"独立壳体 {topology.get('components')}"
            )
        if wall.get("p05_mm") is not None:
            lines.append(
                f"- 壁厚：最小 {wall.get('min_mm')} mm，5% 分位 {wall.get('p05_mm')} mm，"
                f"中位 {wall.get('median_mm')} mm；低于建议值的采样点占 {wall.get('thin_ratio')}"
            )

    if report.get("steps"):
        lines += ["", "## 处理步骤"] + [f"- {s}" for s in report["steps"]]
    if report.get("notes"):
        lines += ["", "## 备注"] + [f"- {s}" for s in report["notes"]]

    warnings = print_info.get("warnings") or []
    quality_warnings = (report.get("quality") or {}).get("warnings") or []
    all_warnings = warnings + [w for w in quality_warnings if w not in warnings]
    lines += ["", "## 风险"] + ([f"- {w}" for w in all_warnings] or ["- 未发现明显问题"])

    tips = print_info.get("tips") or []
    if tips:
        lines += ["", "## 打印要点"] + [f"- {t}" for t in tips]

    preview = (report.get("files") or {}).get("preview")
    if preview:
        lines += ["", "## 预览", "", f"![preview]({Path(preview).name})"]

    md_path = out_dir / f"{stem}.report.md"
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"json": str(json_path), "md": str(md_path)}
