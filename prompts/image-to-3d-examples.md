# 图生 3D 提示词示例

两类 prompt 不要混：

- **本文件**：调用图生 3D 模型时，和图片一起传的文字提示。图定几何，文字定“它是什么、什么材质、什么风格”。
- [printable-reference.md](printable-reference.md)：还没有图，先用文生图做参考图时用的 prompt。

公式：`主体 + 形态结构 + 材质 + 风格`，一句话，只写一个物体。不要写场景、光照、镜头参数、多物体、文字或 logo。

prompt 只描述图里已经有的东西，不要加图里没有的道具、姿势或文字。图片本身足够清楚时可以省略 prompt。

## 人物与角色

```text
a chunky stylized cartoon hero figurine, rounded body, short thick limbs, matte vinyl, standing on a flat base
```
手办/玩偶照片，`--height 70 --base 1.2 --smooth 2`

```text
a friendly cartoon robot mascot, round torso, smooth plastic shell, short arms, antenna, matte blue and white
```
机甲、机器人插画，适合做桌面摆件

```text
a chibi anime girl figurine, big head, simplified hair, short thick legs, matte pastel finish
```
动漫角色立绘；头发要写 `simplified`，否则会生成细丝

## 宠物与动物

```text
a chunky cartoon golden retriever puppy, smooth fur-free surface, sitting upright, matte finish
```
宠物照片；`smooth fur-free surface` 是关键，避免毛发变成噪声

```text
a stylized orange tabby cat figurine, rounded body, thick tail, sitting upright, matte ceramic
```

```text
a cute cartoon dinosaur toy, big head, short arms, thick legs, smooth matte green
```

```text
a corgi figurine, short legs, round body, upright ears, smooth matte surface
```
经典柯基造型，轮廓简单，适合第一次试打

## 物件与产品

```text
a sleek wireless earbud case, rounded corners, matte black, minimal design, closed lid
```

```text
a vintage camera, leather body, metal lens ring, thick simplified controls
```

```text
a chunky sneaker, thick sole, simple panels, matte fabric and rubber
```

```text
a retro game controller, rounded grips, simple buttons, matte plastic
```

## 载具

```text
a low-poly sports car, wide body, large wheels, flat surfaces, matte paint
```

```text
a sci-fi cargo drone, compact body, four rotor arms, brushed metal shell
```

```text
a toy rocket, cylindrical body, three thick fins, rounded nose cone, matte white and red
```

## 建筑与道具

```text
a medieval castle tower, stone walls, crenellations, one connected solid structure
```

```text
a tiny house, pitched roof, chimney, simple windows, thick solid walls
```

```text
a medieval sword, broad blade, simple crossguard, thick handle
```

```text
a round keychain charm, embossed paw print, thick rim, flat back
```

## 器皿与家居

```text
a faceted ceramic vase, narrow neck, wide body, matte glaze
```
花瓶/灯罩要加抽壳：`--hollow 1.6 --open-top 4 --drain 3`

```text
a geometric lamp shade, tapered cylinder, open top and bottom, uniform wall
```

```text
a self-watering planter, square body, thick walls, simple lip
```

## 食物与趣味造型

```text
a stylized burger figurine, stacked bun, patty and cheese, thick fused layers
```

```text
a cake slice charm, thick layers, rounded corners, matte finish
```

```text
an avocado chair, chair shaped like half an avocado, thick shell, rounded seat
```
经典趣味造型，适合验证曲面和凹槽

```text
a traffic cone, wide square base, tapered body, two reflective bands as raised geometry
```

## 好 / 坏对照

| 弱 prompt | 强 prompt |
| --- | --- |
| `a robot` | `a friendly cartoon robot mascot, round torso, smooth plastic shell, short arms, matte blue` |
| `a cool sword` | `a medieval sword, broad blade, simple crossguard, thick handle` |
| `a cat on a sofa in warm light` | `a stylized cat figurine, rounded body, sitting upright, matte ceramic` |
| `super detailed realistic fur` | `smooth fur-free surface, simplified forms` |

## 保色提示词

**腾讯云图生 3D 不支持图片 + 提示词**（`Prompt 和 ImageBase64/ImageUrl 不能同时存在`），传了会被拒绝；`texture_style` 风格参数也仅文本输入可用。所以腾讯云的颜色完全由输入图决定，保色靠两件事：

1. **输入图本身颜色分明**（参考 [printable-reference.md](printable-reference.md) 的保色段）
2. 内置的**直方图匹配**在导出前自动把重建贴图拉回原图颜色

给支持提示词的服务商（replicate / fal）或文生图时，可在提示词里追加：

```text
, with the original colors preserved — bright headlight, skin-tone face, silver metal parts, colored bodywork, clear value separation between parts, matte finish
```

## 用法

```bash
./scripts/build.sh ref.png --height 70 \
  --prompt "a chunky cartoon golden retriever puppy, smooth fur-free surface, sitting upright, matte finish"
```

- `--prompt` 目前只透传给腾讯云；其他服务商用 `--cloud-inputs '{"prompt": "..."}'` 按各自文档传。
- prompt 会写进报告，方便复现。
- 浮雕模式不需要 prompt，亮度本身就是信号。

## 参考

- [Tencent Cloud: Hunyuan 3D prompt best practices](https://www.tencentcloud.com/techpedia/146532?lang=en)
- [Tripo: image to 3D tested with 10 images](https://tripo3ds.com/image-to-3d/)
- [3D AI Studio: prompt tips](https://docs.3daistudio.com/3d-generation/prompt-tips)
- [iMini: Hunyuan 3D prompts for usable assets](https://imini.ai/blogs/hunyuan-3d-25-prompts)
