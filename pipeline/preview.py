"""离线预览图：numpy 正交投影 + PIL 光栅化，不依赖 OpenGL。

输出一张 2×2 拼图（front / side / iso / top），让 Agent 和用户
在打开切片器之前就能看到成品形状。另有 write_viewer 生成一个
自包含的 HTML 3D 查看器（GLB 内嵌 base64 + Three.js 内嵌，
无需联网、无需服务器，file:// 直接打开）。
"""

from __future__ import annotations

import base64
import io
from pathlib import Path

import numpy as np
import trimesh
from PIL import Image, ImageDraw

__all__ = ["render_previews", "write_viewer"]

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


# 占位符替换构建，避免 .format() 与 JS 花括号冲突
_VIEWER_TEMPLATE = """<!DOCTYPE html>
<html lang="zh">
<head>
<meta charset="utf-8">
<title>__TITLE__</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
  html, body { margin: 0; height: 100%; overflow: hidden;
    background: linear-gradient(180deg, #2b2e34 0%, #1e2126 100%); }
  #app { position: fixed; inset: 0; }
  #info {
    position: fixed; top: 12px; left: 12px; z-index: 10;
    font: 13px/1.5 -apple-system, "PingFang SC", sans-serif;
    color: #e8eaee; background: rgba(25,28,33,.85); border: 1px solid #3a3f48;
    border-radius: 8px; padding: 8px 12px; max-width: 60vw; pointer-events: none;
    box-shadow: 0 2px 10px rgba(0,0,0,.35);
  }
  #info b { color: #8fb8ff; }
  #toolbar {
    position: fixed; bottom: 14px; left: 50%; transform: translateX(-50%); z-index: 10;
    display: flex; gap: 8px; padding: 8px; border-radius: 10px;
    background: rgba(25,28,33,.9); border: 1px solid #3a3f48; box-shadow: 0 2px 10px rgba(0,0,0,.35);
  }
  #toolbar button {
    font: 13px -apple-system, "PingFang SC", sans-serif; color: #e8eaee;
    background: #2a2e36; border: 1px solid #3a3f48; border-radius: 7px;
    padding: 6px 12px; cursor: pointer;
  }
  #toolbar button:hover { background: #343a44; }
  #toolbar button.on { background: #4a5dff; border-color: #4a5dff; color: #fff; }
  .hint {
    position: fixed; bottom: 14px; right: 12px; z-index: 10;
    font: 12px/1.4 -apple-system, "PingFang SC", sans-serif; color: #9aa2ac;
    background: rgba(25,28,33,.65); border-radius: 6px; padding: 4px 8px; pointer-events: none;
  }
</style>
</head>
<body>
<div id="app"></div>
<div id="info"><b>__TITLE__</b><br>__META__</div>
<div class="hint">拖拽旋转 · 滚轮缩放 · 右键平移</div>
<div id="toolbar">
  <button data-view="front">前</button>
  <button data-view="side">侧</button>
  <button data-view="top">顶</button>
  <button data-view="iso">45°</button>
  <button data-view="home">复位</button>
  <button id="rotate">自动旋转</button>
  <button id="wire">线框</button>
</div>
<script>__THREE__</script>
<script>__ORBIT__</script>
<script>__GLTFLOADER__</script>
<script>
(function () {
  var scene = new THREE.Scene();
  var camera = new THREE.PerspectiveCamera(45, innerWidth / innerHeight, 0.01, 1000);
  camera.position.set(1.2, 1.0, 1.6);
  var renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setPixelRatio(devicePixelRatio);
  renderer.setSize(innerWidth, innerHeight);
  renderer.setClearColor(0x000000, 0); // 透明，透出 CSS 渐变背景
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  document.getElementById("app").appendChild(renderer.domElement);

  var controls = new THREE.OrbitControls(camera, renderer.domElement);
  controls.target.set(0, 0, 0);

  scene.add(new THREE.HemisphereLight(0xffffff, 0x555b66, 1.0));
  var dir = new THREE.DirectionalLight(0xffffff, 1.4);
  dir.position.set(2, 3, 1);
  dir.castShadow = true;
  dir.shadow.mapSize.width = 2048;
  dir.shadow.mapSize.height = 2048;
  dir.shadow.camera.left = -3; dir.shadow.camera.right = 3;
  dir.shadow.camera.top = 3; dir.shadow.camera.bottom = -3;
  dir.shadow.camera.near = 0.1; dir.shadow.camera.far = 10;
  scene.add(dir);
  scene.add(new THREE.AmbientLight(0xffffff, 0.35));

  var group = new THREE.Group();
  scene.add(group);
  var wireGroup = new THREE.Group();
  scene.add(wireGroup);

  var status = document.getElementById("info");
  var payload = atob("__PAYLOAD__");
  var arr = new Uint8Array(payload.length);
  for (var i = 0; i < payload.length; i++) arr[i] = payload.charCodeAt(i);
  var blob = new Blob([arr], { type: "model/gltf-binary" });
  var url = URL.createObjectURL(blob);

  new THREE.GLTFLoader().load(url,
    function (gltf) {
      var root = gltf.scene;
      var hasColor = false;
      root.traverse(function (o) {
        if (o.isMesh) {
          o.castShadow = true;
          if (o.geometry.attributes && o.geometry.attributes.color) {
            hasColor = true; // 有顶点色就保留颜色
          } else {
            o.material = new THREE.MeshStandardMaterial({ color: 0xf2f4f7, roughness: 0.7, metalness: 0.05 });
          }
          o.geometry.computeVertexNormals();
        }
      });
      // 深色模型（如黑车身）在深底上一团黑：自动换浅色背景 + 加轮廓光勾出形状
      if (hasColor) {
        document.body.style.background = "linear-gradient(180deg, #c2c8d0 0%, #99a0aa 100%)";
        var rim = new THREE.DirectionalLight(0xffffff, 1.3);
        rim.position.set(-2, 1.2, -2.5);
        scene.add(rim);
      }
      var box = new THREE.Box3().setFromObject(root);
      var size = new THREE.Vector3(); box.getSize(size);
      var center = new THREE.Vector3(); box.getCenter(center);
      var maxDim = Math.max(size.x, size.y, size.z);
      var fit = 1.6;
      group.add(root);
      group.scale.multiplyScalar(fit / maxDim);
      group.position.copy(center).multiplyScalar(-fit / maxDim);
      root.updateMatrixWorld(true);
      // 实体地面 + 柔和接触阴影，深色底上用地面衬托白模型
      var ground = new THREE.Mesh(
        new THREE.PlaneGeometry(3, 3),
        new THREE.MeshStandardMaterial({ color: hasColor ? 0x5f6670 : 0x383c44, roughness: 0.9, metalness: 0 })
      );
      ground.rotation.x = -Math.PI / 2;
      ground.position.y = (box.min.y - center.y) * (fit / maxDim) - 0.01;
      ground.receiveShadow = true;
      scene.add(ground);
      var wire = root.clone();
      wire.traverse(function (o) {
        if (o.isMesh) o.material = new THREE.MeshBasicMaterial({ color: 0x59bfff, wireframe: true, transparent: true, opacity: 0.6 });
      });
      wireGroup.add(wire);
      wireGroup.scale.copy(group.scale);
      wireGroup.position.copy(group.position);
      wireGroup.visible = false;
      status.innerHTML = "<b>__TITLE__</b><br>尺寸 X×Y×Z：<b>" +
        size.x.toFixed(1) + " × " + size.y.toFixed(1) + " × " + size.z.toFixed(1) + " mm</b>";
    },
    function (xhr) {
      if (xhr.total) status.textContent = "加载中… " + Math.round(xhr.loaded / xhr.total * 100) + "%";
    },
    function (err) {
      status.textContent = "模型加载失败：" + (err && err.message ? err.message : err) +
        "。可改用 model.preview.png 或在切片器里查看。";
      console.error(err);
    }
  );

  var views = { front: [0, 0, 1], side: [1, 0, 0], top: [0, 1, 0.001], iso: [1, 0.8, 1.3], home: [1.2, 1.0, 1.6] };
  function dist() {
    var v = new THREE.Vector3().subVectors(camera.position, controls.target);
    return v.length();
  }
  document.querySelectorAll("[data-view]").forEach(function (btn) {
    btn.onclick = function () {
      var p = views[btn.dataset.view];
      camera.position.set(p[0] * dist(), p[1] * dist(), p[2] * dist());
      controls.update();
    };
  });

  var autoRotate = false;
  var rotateBtn = document.getElementById("rotate");
  rotateBtn.onclick = function () {
    autoRotate = !autoRotate;
    rotateBtn.classList.toggle("on", autoRotate);
  };
  var wireBtn = document.getElementById("wire");
  wireBtn.onclick = function () {
    wireGroup.visible = !wireGroup.visible;
    group.visible = !wireGroup.visible;
    wireBtn.classList.toggle("on", wireGroup.visible);
  };

  function frame() {
    if (autoRotate) {
      group.rotation.y += 0.006;
      wireGroup.rotation.y += 0.006;
    }
    controls.update();
    renderer.render(scene, camera);
    requestAnimationFrame(frame);
  }
  frame();
  addEventListener("resize", function () {
    camera.aspect = innerWidth / innerHeight;
    camera.updateProjectionMatrix();
    renderer.setSize(innerWidth, innerHeight);
  });
})();
</script>
</body>
</html>
"""


_STATIC_DIR = Path(__file__).resolve().parent / "static"


def write_viewer(
    mesh: trimesh.Trimesh,
    out_dir: str | Path,
    stem: str = "model",
    *,
    title: str = "3D 模型预览",
    meta: str = "",
    max_faces: int = 120_000,
) -> dict[str, str]:
    """生成自包含的 HTML 3D 查看器：GLB + Three.js 全部内嵌，离线可用。

    file:// 直接打开即可：拖拽旋转、滚轮缩放、前/侧/顶/45° 视角、
    线框对比、自动旋转，信息栏显示真实尺寸。不需要联网和服务器。
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    preview_mesh = _preview_mesh(mesh, max_faces)

    buffer = io.BytesIO()
    preview_mesh.export(buffer, file_type="glb")
    payload = base64.b64encode(buffer.getvalue()).decode("ascii")

    html = _VIEWER_TEMPLATE
    for token, value in (
        ("__TITLE__", title),
        ("__META__", meta or f"{len(preview_mesh.faces):,} 面"),
        ("__PAYLOAD__", payload),
        ("__THREE__", (_STATIC_DIR / "three.min.js").read_text(encoding="utf-8")),
        ("__ORBIT__", (_STATIC_DIR / "OrbitControls.js").read_text(encoding="utf-8")),
        ("__GLTFLOADER__", (_STATIC_DIR / "GLTFLoader.js").read_text(encoding="utf-8")),
    ):
        html = html.replace(token, value)
    path = out_dir / f"{stem}.view.html"
    path.write_text(html, encoding="utf-8")
    return {"view": str(path)}
