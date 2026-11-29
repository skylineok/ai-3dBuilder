"""图 -> 网格：调用云端三维生成服务。

后处理链不关心网格从哪来，这里只约定一件事：
输入一张图，输出一个 trimesh.Trimesh（任意单位、脏、不水密都可以）。
"""

from __future__ import annotations

from pathlib import Path

import trimesh

__all__ = ["MESH_SUFFIXES", "load_input", "reconstruct", "available", "enhance_image"]

MESH_SUFFIXES = {".obj", ".stl", ".ply", ".glb", ".gltf", ".3mf"}

ROOT = Path(__file__).resolve().parent.parent


def enhance_image(image_path: str | Path, out_path: str | Path) -> Path:
    """发送到云端前增强输入图的颜色分离。

    重建贴图是带光照烘焙的再渲染，会把暗色区域直接压黑（大灯、人脸、
    发动机的亮暗区分会丢）。先把输入图做每通道百分位拉伸 + 轻微提饱和
    和对比度，让亮暗拉开，颜色信息才留得住。
    """
    import numpy as np
    from PIL import Image, ImageEnhance

    image_path = Path(image_path)
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    arr = np.asarray(Image.open(image_path).convert("RGB"))
    low = np.percentile(arr, 1, axis=(0, 1))
    high = np.percentile(arr, 99, axis=(0, 1))
    span = high - low
    stretched = (arr.astype(float) - low) / np.where(span > 1, span, 255) * 255
    arr = np.clip(stretched, 0, 255).astype(np.uint8)
    image = Image.fromarray(arr)
    image = ImageEnhance.Color(image).enhance(1.12)
    image = ImageEnhance.Contrast(image).enhance(1.06)
    image.save(out_path)
    print(f"[预处理] 已增强颜色分离：{out_path.name}")
    return out_path


def _replicate(
    image_path: Path,
    *,
    model: str = "firtoz/trellis",
    inputs: dict | None = None,
    image_field: str = "images",
    **_: object,
) -> trimesh.Trimesh:
    """Replicate 上跑开源图生 3D（默认 TRELLIS，微软 MIT 开源，约 $0.057/次）。

    免费试用约 $10 额度，TRELLIS 输出带贴图的 GLB。换模型用 --model
    （如 tencent/hunyuan3d-2）。需要 REPLICATE_API_TOKEN 写进 .env。
    注意：TRELLIS 的输入字段是 images（复数），不是 image。
    注意：Replicate 新账号不再自动送试用额度，需在 billing 充值才能调用。
    """
    from .cloud import download_mesh, load_mesh_file, run_replicate

    prepared = _cloud_image(image_path)
    urls = run_replicate(model, prepared, inputs=inputs, image_field=image_field)
    local = download_mesh(urls[0], ROOT / "outputs" / "cloud", stem="cloud")
    print(f"[云端] {model} 输出：{urls[0]}")
    return load_mesh_file(local)


def _fal(
    image_path: Path,
    *,
    model: str = "fal-ai/hunyuan3d/v2",
    inputs: dict | None = None,
    image_field: str = "image_url",
    **_: object,
) -> trimesh.Trimesh:
    from .cloud import download_mesh, load_mesh_file, run_fal

    prepared = _cloud_image(image_path)
    urls = run_fal(model, prepared, inputs=inputs, image_field=image_field)
    local = download_mesh(urls[0], ROOT / "outputs" / "cloud", stem="cloud")
    print(f"[云端] {model} 输出：{urls[0]}")
    return load_mesh_file(local)


def _tencent(
    image_path: Path,
    *,
    model: str = "hy-3d-3.1",
    inputs: dict | None = None,
    **_: object,
) -> trimesh.Trimesh:
    from .cloud import load_mesh_file
    from .tencent import generate, to_z_up

    local = generate(image_path, model=model, **(inputs or {}))
    return to_z_up(load_mesh_file(local))


def _cloud_image(image_path: Path) -> Path:
    """上传前抠图：透明底能明显提高云端重建的成功率和轮廓准确度。抠图失败就用原图。"""
    from PIL import Image

    image = Image.open(image_path).convert("RGBA")
    try:
        import rembg

        if image.getextrema()[3][0] == 255:
            image = rembg.remove(image)
    except Exception as exc:
        print(f"[预处理] 抠图跳过：{type(exc).__name__}: {exc}")

    out = ROOT / "outputs" / "cloud_input.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    image.save(out)
    return out


_PROVIDERS = {
    "tencent": _tencent,
    "replicate": _replicate,
    "fal": _fal,
}


def available() -> list[str]:
    return sorted(_PROVIDERS)


def reconstruct(image_path: str | Path, provider: str = "tencent", **kwargs) -> trimesh.Trimesh:
    image_path = Path(image_path)
    if not image_path.exists():
        raise FileNotFoundError(f"找不到图片：{image_path}")
    if provider not in _PROVIDERS:
        raise ValueError(f"未知 provider：{provider}，可选 {available()}")
    return _PROVIDERS[provider](image_path, **kwargs)


def load_input(path: str | Path) -> trimesh.Trimesh:
    """直接读一个已有网格（调后处理参数时用）。"""
    path = Path(path)
    if path.suffix.lower() not in MESH_SUFFIXES:
        raise ValueError(f"不是网格文件：{path.name}，请用 --image 走重建")
    mesh = trimesh.load(path, process=False, force="mesh")
    if not isinstance(mesh, trimesh.Trimesh):
        raise ValueError(f"读不出三角网格：{path.name}")
    return mesh
