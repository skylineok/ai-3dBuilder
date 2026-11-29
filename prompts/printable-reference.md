# 可打印参考图 Prompt

给 `solid` 模式准备参考图时用这套模板：先让图像模型生成一张“看起来就能打印”的单物体图，再交给 3D 重建。
人像、照片、平面画不要用这套，直接走 `lithophane`。

## 模板

```text
A single [object category], [appearance and style], with [main shape and distinguishing features], in [pose or structure], resting on a flat integrated base.

Designed as one fused 3D-printable solid: a continuous closed silhouette, thick connected limbs and supports, rounded transitions, large simple forms, no separate or floating parts, every decorative element attached to the body. Keep the smallest detail at least 2% of the total height; no paper-thin edges, no long thin protrusions, no deep undercuts.

Slightly turned three-quarter front view, camera at eye level, 50 mm lens, minimal perspective. The full object is visible from top to base with a small margin, centered, filling about 85% of a square frame, feet and base clearly visible.

Matte uniform light-gray material, soft even studio lighting, one soft contact shadow under the base, plain seamless mid-gray background with clear silhouette contrast.

No text, no logo, no watermark, no extra objects, no hands, no props, no multiple views, no collage.
```

## 负向提示词

单独填到 negative prompt 字段：

```text
thin spindly limbs, floating parts, disconnected accessories, overlapping limbs, delicate lace, chains, hair strands, fur, transparent or glass material, mirror-like reflections, harsh shadows, dramatic lighting, depth of field, motion blur, cropped object, top-down view, side-only view, multiple objects, text, logo, watermark, cluttered background
```

## 示例

```text
A single stylized cat figurine, smooth matte light-gray finish, with a rounded body, short thick legs and a simple curved tail, sitting upright with the head slightly turned, resting on a flat integrated oval base.

Designed as one fused 3D-printable solid: a continuous closed silhouette, thick connected limbs and supports, rounded transitions, large simple forms, no separate or floating parts, every decorative element attached to the body. Keep the smallest detail at least 2% of the total height; no paper-thin edges, no long thin protrusions, no deep undercuts.

Slightly turned three-quarter front view, camera at eye level, 50 mm lens, minimal perspective. The full object is visible from top to base with a small margin, centered, filling about 85% of a square frame, feet and base clearly visible.

Matte uniform light-gray material, soft even studio lighting, one soft contact shadow under the base, plain seamless mid-gray background with clear silhouette contrast.

No text, no logo, no watermark, no extra objects, no hands, no props, no multiple views, no collage.
```

## 怎么填四个槽位

| 槽位 | 写什么 | 不要写 |
| --- | --- | --- |
| `[object category]` | 一个可数名词，如 `a toy robot`、`a cartoon dinosaur` | 场景、多个物体 |
| `[appearance and style]` | 材质、颜色、风格，统一用哑光 | 金属、玻璃、毛绒、写实毛发 |
| `[main shape and distinguishing features]` | 2–4 个决定轮廓的特征 | 花纹、文字、细小装饰 |
| `[pose or structure]` | 稳定站姿、坐姿，脚和底座完整 | 跳跃、奔跑、四肢交叠、半身 |

## 出图与交接规则

- 比例 1:1，长边至少 1024px。
- 只出一张单视角，不要三视图或拼图；单图重建会把多份物体揉在一起。
- 主体占画面 80–90%，不要裁切，底座完整可见。
- 中灰背景 + 浅灰材质，保证轮廓对比。
- 出图后直接跑：

  ```bash
  ./scripts/build.sh reference.png --height 70
  ```

- 如果生成图仍有文字、道具、悬浮部件，重新生成，不要靠后处理硬修。
