---
name: ai-3d-builder
version: "0.5.0"
display_name: 图片转 3D 打印模型
display_name_en: AI 3D Builder
description: Turn a photo into a printable 3D file (solid figurine or lithophane relief) and open it in Bambu Studio. Use for 3D打印, 照片转3D, 浮雕, 拓竹, or any 3D print from an image. Do not use for CAD modeling.
description_zh: 把一张图片变成可打印的 3D 文件，支持实心手办与透光浮雕两种模式，并能直接交给 Bambu Studio 切片。适用于 3D打印、照片转3D、浮雕、拓竹等场景，不用于 CAD 建模。
description_en: Turn one photo into a printable 3D file, either a solid figurine or a lithophane relief, then hand it to Bambu Studio. Use for 3D printing, photo-to-3D, lithophane, Bambu Studio workflows; not for CAD modeling.
---

# ai-3d-builder

Photo in, printable model out. Two modes with one decision rule, and a checked pipeline in between.

## Setup

```bash
git clone <repo> && cd ai-3d-builder
./scripts/install.sh            # venv + deps + .env + offline self-test
WITH_REMBG=1 ./scripts/install.sh   # optional: + background removal (~200 MB)
```

`install.sh` runs a lithophane build at the end, so a green run means the geometry stack works. Solid mode needs a key in `.env`:

```
TENCENT_API_KEY=sk-...        # 腾讯云，免费额度有限，用完需开后付费
REPLICATE_API_TOKEN=r8_...    # 可选：Replicate + TRELLIS（开源模型，约 $0.057/次，需在 billing 充值）
```

Keys are only read from the environment or `.env`; never hardcode one.

## Pick the mode first

| Image | Mode | Why |
| --- | --- | --- |
| Person, portrait, photo, artwork, flat graphic | `lithophane` | Facial detail lives in luminance, not depth |
| Toy, object, statue, product, lone animal | `solid` (default) | Needs a real 3D body |

Ask: does the user care that it *looks like the person/picture*, or that it *has the object's shape*? The first is lithophane, the second is solid.

Never run solid on a portrait, and never try to build a relief from a depth map — monocular depth gives you a silhouette, so the face turns into a blob. Luminance is the signal that carries faces.

## Confirm the style first

Before any build, lock four fields with the user. Ask once, in one compact message, and only for what is missing — no four rounds of questions. If a field is already given, echo it instead of re-asking.

| Field | Ask | Drives |
| --- | --- | --- |
| Subject | 做什么？人物 / 宠物 / 物件 / 照片 | Mode and reference prompt |
| Style | 卡通手办 / 写实 / 低多边形 / 复古玩具 / 极简 | Reference prompt, `--smooth`, detail level |
| Finish | 单色哑光？想要的颜色或材质 | Reference prompt, filament advice |
| Use and size | 摆件 / 花瓶 / 灯罩 / 浮雕；多高 | `--height`, `--hollow`, `--open-top`, `--base` |

If the user has no preference, propose: solid, 70 mm, chunky stylized, matte single colour, 1.2 mm base. State the defaults and wait for a yes or "默认" before spending a cloud call.

Starting points from style (adjust to the model):

| Style | Flags |
| --- | --- |
| 卡通手办 | `--height 70 --base 1.2 --smooth 2` |
| 写实/细节多 | `--height 80–100 --smooth 1 --supports` |
| 低多边形 | `--height 70 --smooth 0` |
| 花瓶/灯罩 | `--hollow 1.6 --open-top 4 --drain 3` |
| 浮雕 | `--mode lithophane --width 100–120` |

When generating a reference image, carry these fields into the slots in `prompts/printable-reference.md`. For the 3D call itself, adapt a line from `prompts/image-to-3d-examples.md` and pass it with `--prompt`. Repeat the four fields back in the delivery message so the user can see what was built. Never start the cloud call before the style is confirmed or explicitly defaulted.

## Solid mode

```bash
./scripts/build.sh photo.jpg --height 70 [--model hy-3d-3.1] [--supports]
```

Tencent free quota is per model and runs out quickly; once `402` appears, switch the backend to the open-source TRELLIS on Replicate (needs `REPLICATE_API_TOKEN`):

```bash
./scripts/build.sh photo.jpg --provider replicate --height 70   # 默认 firtoz/trellis
.venv/bin/python cli.py --image photo.jpg --provider replicate --model tencent/hunyuan3d-2 -o outputs/x
```

Runs cloud reconstruction, then repairs, orients, scales to the target height, optionally shells, and exports. Takes 2–4 minutes and one cloud call.

Only have a text idea? Generate a reference image first with `prompts/printable-reference.md` — one object, fused solid, 3/4 view, flat base, mid-gray background. Never use that prompt for portraits.

Useful flags passed straight to `cli.py`:

| Flag | Effect |
| --- | --- |
| `--hollow 1.4` | Shell with a wall thickness, for vases and light parts |
| `--wall-top 1.2` | Thicker at the bottom, thinner at the top |
| `--open-top 4` | Cut an opening, turning a sealed vase into a vessel |
| `--drain 3` | Vertical drain hole through the bottom wall |
| `--base 1.2` | Base plate, raises bed contact |
| `--smooth 3` | Laplacian smoothing, 5+ erases detail |
| `--prompt "..."` | Text hint for the 3D model. Tencent image-to-3D rejects prompt + image together, so it only reaches providers that accept prompts |
| `--enhance-color` | Stretch input-image contrast/saturation before the cloud call — the real way to keep colours with Tencent |
| `--color-ref img.png` | Reference image for histogram matching on `--mesh` reruns, restores colour separation lost by the cloud texture |

Re-running post-processing is cheap: `--mesh outputs/<name>/model.raw.glb` skips the cloud call entirely.

Accept before delivering: read `acceptance.verdict` in the report. `pass` ships; `warn` needs the listed checks reviewed; `fail` must not be delivered as-is. The verdict covers watertightness, target height, wall thickness, bed contact, overhang, bed fit and topology.

Every build also writes `model.preview.png` (front / side / iso / top) and `model.view.html`, a self-contained 3D viewer you can open in any browser — drag to rotate, scroll to zoom, view buttons, wireframe toggle. Cloud texture colours are preserved onto the final mesh: `model.glb` carries vertex colours, `model.3mf` carries per-face colours (Bambu Studio shows them). Sources without a texture stay neutral. Exit code `4` means the model was exported but failed acceptance; `build.sh` will not open the viewer or the slicer in that case. Tune with `--min-wall 0.8`, `--bed 256,256,256`, `--no-preview`.

If bed contact is under 3%, add a base plate; if the thinnest feature is under 0.8 mm, scale up.

## Lithophane mode

```bash
./scripts/build.sh portrait.png --mode lithophane --width 120
```

About 10 seconds, no key, no cloud. Thickness maps to brightness (dark = thick), inside a raised frame.

Tell the user these print settings — they are not optional:

- Print it standing up, panel perpendicular to the bed, so the thickness axis stays horizontal
- 100% infill, white or light PLA, 0.16–0.2 mm layers
- 5–10 mm brim against tipping, no supports
- View from the textured side toward the light; the back reads mirrored

Reject if `acceptance.verdict` is `fail`; a wall 5th percentile below 0.6 mm or a non-watertight mesh is a hard fail.

## An existing mesh

```bash
.venv/bin/python cli.py --mesh broken.stl --height 80 --base 1.2 -o outputs/fixed
```

Same repair chain without reconstruction: weld vertices, drop loose shells, fill holes, fall back to voxels when a hole is too large to patch, then orient, size, optionally shell, export. Seconds, not minutes.

Works on a model that will not slice, has flipped normals, or has no sensible scale. The voxel fallback keeps it watertight but smooths detail — read `repair.notes` in the report to see which path ran.

## Preview the 3D file

The final step of every successful build is a real look at the model, not just a number in a report.

```bash
./scripts/build.sh photo.jpg            # 成功后会先打开 model.view.html
.venv/bin/python cli.py --mesh x.glb --open-view ...   # 单独复跑时也可
```

`model.view.html` is a standalone page: no server, no install. Drag to rotate, scroll to zoom, right-drag to pan; buttons switch front / side / top / 45°, toggle auto-rotate and wireframe, and the info bar shows the true X×Y×Z in mm. Open it yourself when the agent cannot see it (non-multimodal session):

```bash
open outputs/<name>/model.view.html
```

`model.preview.png` (front / side / iso / top) stays as the fallback when a browser is not available.

## Hand off to the slicer

```bash
open -a BambuStudio outputs/<name>/model.3mf
```

Prefer 3MF (carries millimetre units). Otherwise try `OrcaSlicer`, `PrusaSlicer`, `Cura`; if none is installed, hand over the file path. A generic 3MF triggers "not from Bambu Lab, only geometry and colour" — that is expected, not an error. Confirm the model actually landed on the plate; do not trust the exit code alone.

Deliver: dimensions, face count, bed contact, overhang share, whether supports are needed.

## Limits worth stating out loud

- Single-image reconstruction invents whatever the camera could not see, so hands merge, backs are smooth, and faces are generic.
- Hollow shells decimate poorly; the simplifier falls back to a topology-preserving one and may keep more than 120k faces. That is correct behaviour, not a failure.
- Free cloud quota is per model. If one model returns `402`, try another before assuming the key is bad. See `references/troubleshooting.md`.
