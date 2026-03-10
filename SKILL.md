---
name: ecommerce-main-image
description: >
  生成电商产品主图的专业工具。当用户说"帮我生成电商主图"、"制作产品主图"、"生成主图"、
  "做电商图"、"产品图生成"、"ecommerce image"、"product main image"、"主图"等时触发。
  输入产品图片和参数（场景、风格、平台），调用 Gemini AI 生成专业电商主图并上传到 R2 CDN。
  只要用户提到产品图、主图、电商图片生成相关需求，都应该使用此 skill。
---

# 电商主图生成 Skill

## 概述

调用 Gemini 图像生成 API，根据产品图和参数生成专业电商主图，自动上传到 Cloudflare R2 CDN。

## 使用方式

用户提供产品图片路径或 URL，以及可选参数。理解用户的中文或英文参数描述，映射到对应的场景/风格英文描述后构建 prompt。

## 参数

| 参数 | 必填 | 默认值 | 说明 |
|------|------|--------|------|
| product_image | ✅ | - | 产品图，本地路径或 URL |
| product_name | ✅ | - | 产品名称（中英文均可）|
| scene | ❌ | 书房桌面 | 场景（见下方列表）|
| style | ❌ | 极简主义 | 风格（见下方列表）|
| platform | ❌ | shopee | 平台（决定默认尺寸）|
| size | ❌ | 由 platform 决定 | 尺寸覆盖：1:1 / 4:3 / 3:4 / 16:9 |
| count | ❌ | 1 | 生成数量（最多 4）|

## 执行步骤

运行 `scripts/generate.py`，传入所有参数。脚本会自动完成整个流程。

```bash
python3 ~/.claude/skills/ecommerce-main-image/scripts/generate.py \
  --product-image <路径或URL> \
  --product-name "<产品名称>" \
  --scene "<场景>" \
  --style "<风格>" \
  --platform <平台> \
  --size <尺寸> \
  --count <数量>
```

脚本输出：
- 每张图的本地保存路径（`./output/` 目录）
- 每张图的公开访问 URL（`https://oss.yeadon.top/ecommerce-images/...`）

## 场景选项

| 中文 | 英文别名 | 英文描述（传给 Gemini）|
|------|---------|----------------------|
| 户外露营 | outdoor camping | outdoor camping setting with tent, campfire, and natural wilderness |
| 自然森林 | natural forest | natural forest with soft dappled sunlight filtering through green leaves |
| 书房桌面 | bookshelf desk（默认）| clean modern desk with books, stationery, and soft natural window light |
| 咖啡馆 | cafe | cozy cafe with warm coffee cups, wooden table, and soft ambient lighting |
| 海边沙滩 | beach | golden beach with ocean waves, blue sky, and warm sunlight |
| 现代家居 | modern home | modern minimalist home interior with clean lines and neutral tones |
| 工业风 | industrial | industrial setting with metal textures, exposed brick, and dramatic lighting |

## 风格选项

| 中文 | 英文别名 | 英文描述（传给 Gemini）|
|------|---------|----------------------|
| 清新日系 | japanese fresh | fresh Japanese photography style: soft pastel colors, natural light, clean and airy |
| 极简主义 | minimalist（默认）| minimalist style: clean white space, simple geometric composition, pure and elegant |
| 夜晚氛围 | night atmosphere | nighttime atmosphere: dark moody background, dramatic soft lighting, mysterious |
| 油画质感 | oil painting | oil painting texture: artistic painterly strokes, rich colors, classical art feel |
| 赛博朋克 | cyberpunk | cyberpunk style: neon lights, dark background, high contrast, futuristic |
| 复古美式 | retro american | retro American style: vintage warm tones, film grain, nostalgic feel |
| 自然田园 | pastoral | natural pastoral style: green organic textures, soft natural light, earthy tones |

## 平台与尺寸

| 平台 | 默认比例 |
|------|---------|
| shopee（默认）| 1:1 |
| taobao / tmall | 1:1 |
| jd | 1:1 |
| amazon | 4:3 |
| shopify | 16:9 |

size 参数可覆盖平台默认值：`1:1` / `4:3` / `3:4` / `16:9`

## 环境配置

脚本从以下路径读取 .env 文件：
`~/.claude/skills/ecommerce-main-image/.env`

```
GEMINI_API_KEY=your_key
R2_BUCKET=auto-short
R2_PUBLIC_URL=https://oss.yeadon.top
CF_ACCOUNT_ID=your_account_id
```

Cloudflare OAuth token 自动从 wrangler 配置文件读取（`~/Library/Preferences/.wrangler/config/default.toml`），无需手动配置。

## 示例对话

用户："帮我生成一张耳机的电商主图，产品图在 ./headphones.jpg，风格要清新日系，场景选海边沙滩，平台是 shopee"

→ 运行脚本，参数：product-image=./headphones.jpg, product-name=耳机, scene=海边沙滩, style=清新日系, platform=shopee

用户："用这张图片 https://example.com/mug.jpg 生成 3 张咖啡杯的主图，极简风格"

→ 运行脚本，参数：product-image=https://example.com/mug.jpg, product-name=咖啡杯, style=极简主义, count=3

## 注意事项

- 生成需要约 30-60 秒，请告知用户等待
- 如果 wrangler OAuth token 过期，提示用户运行 `npx wrangler login` 重新认证
- 本地输出保存在**当前工作目录**的 `output/` 文件夹中
- 生成完成后展示图片 URL，并告知本地路径
