"""离线预览图：numpy 正交投影 + PIL 光栅化，不依赖 OpenGL。

输出一张 2×2 拼图（front / side / iso / top），让 Agent 和用户
在打开切片器之前就能看到成品形状。
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import trimesh
from PIL import Image, ImageDraw

__all__ = ["render_previews"]

_VIEWS = (
    ("front", np.array([0.0, -1.0, 0.0])),
    ("side", np.array([1.0, 0.0, 0.0])),
    ("iso", np.array([1.0, -1.0, 0.75])),
    ("top", np.array([0.0, 0.0, 1.0])),
)

_BACKGROUND = (246, 246, 248)
_MATERIAL = np.array([196.0, 200.0, 208.0])


def _basis(forward: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    fwd = np.asarray(forward, dtype=float)
    fwd /= np.linalg.norm(fwd)
    up = np.array([0.0, 0.0, 1.0])
    if abs(float(fwd @ up)) > 0.95:
        up = np.array([0.0, 1.0, 0.0])
    right = np.cross(up, fwd)
    right /= np.linalg.norm(right)
    up2 = np.cross(fwd, right)
    return right, up2, fwd


def _preview_mesh(mesh: trimesh.Trimesh, max_faces: int) -> trimesh.Trimesh:
    if len(mesh.faces) <= max_faces:
        return mesh
    try:
        reduced = mesh.simplify_quadric_decimation(face_count=int(max_faces))
    except Exception:
        return mesh
    if reduced is None or len(reduced.faces) == 0:
        return mesh
    return reduced


def _render(mesh: trimesh.Trimesh, name: str, forward: np.ndarray, px: int, ss: int) -> Image.Image:
    verts = np.asarray(mesh.vertices, dtype=float)
    faces = np.asarray(mesh.faces, dtype=np.int64)
    normals = np.asarray(mesh.face_normals, dtype=float)
    right, up, fwd = _basis(forward)

    screen_x = verts @ right
    screen_y = verts @ up
    depth = verts @ fwd

    keep = (normals @ fwd) > 0.12
    if int(keep.sum()) < 20:
        keep = np.ones(len(faces), dtype=bool)
    faces = faces[keep]
    normals = normals[keep]

    span = max(float(screen_x.max() - screen_x.min()), float(screen_y.max() - screen_y.min()), 1e-6)
    size = px * ss
    scale = size * 0.80 / span
    cx = float((screen_x.max() + screen_x.min()) / 2)
    cy = float((screen_y.max() + screen_y.min()) / 2)
    sx = (screen_x - cx) * scale + size / 2
    sy = -(screen_y - cy) * scale + size / 2
    points = np.stack([sx, sy], axis=1)

    # 相机空间法线 + 单方向光，够看清体积和起伏
    n_cam = np.stack([normals @ right, normals @ up, normals @ fwd], axis=1)
    light = np.array([-0.40, 0.50, 0.85])
    light /= np.linalg.norm(light)
    intensity = 0.30 + 0.70 * np.clip(n_cam @ light, 0.0, 1.0)
    colors = np.clip(_MATERIAL[None, :] * intensity[:, None], 0, 255).astype(np.uint8)

    face_depth = depth[faces].mean(axis=1)
    order = np.argsort(face_depth)  # 远的先画

    image = Image.new("RGB", (size, size), _BACKGROUND)
    draw = ImageDraw.Draw(image)
    for index in order:
        tri = points[faces[index]]
        draw.polygon(
            [(float(tri[0, 0]), float(tri[0, 1])),
             (float(tri[1, 0]), float(tri[1, 1])),
             (float(tri[2, 0]), float(tri[2, 1]))],
            fill=tuple(int(v) for v in colors[index]),
        )

    image = image.resize((px, px), Image.LANCZOS)
    label = ImageDraw.Draw(image)
    label.rectangle([0, 0, px, 24], fill=_BACKGROUND)
    label.text((10, 6), name.upper(), fill=(80, 84, 90))
    return image


def render_previews(
    mesh: trimesh.Trimesh,
    out_dir: str | Path,
    stem: str = "model",
    *,
    px: int = 560,
    max_faces: int = 30_000,
    supersample: int = 2,
) -> dict[str, str]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    preview_mesh = _preview_mesh(mesh, max_faces)

    tiles = [
        _render(preview_mesh, name, forward, px=px, ss=supersample)
        for name, forward in _VIEWS
    ]
    gap = 12
    sheet = Image.new("RGB", (px * 2 + gap * 3, px * 2 + gap * 3), (255, 255, 255))
    for index, tile in enumerate(tiles):
        row, col = divmod(index, 2)
        sheet.paste(tile, (gap + col * (px + gap), gap + row * (px + gap)))

    path = out_dir / f"{stem}.preview.png"
    sheet.save(path)
    return {"preview": str(path)}
