---
name: ecommerce-main-image
description: >
  生成电商产品主图的专业工具。当用户说"帮我生成电商主图"、"制作产品主图"、"生成主图"、
  "做电商图"、"产品图生成"、"ecommerce image"、"product main image"、"主图"等时触发。
  输入产品图片和参数（场景、风格、平台），调用 Gemini AI 生成专业电商主图，并通过
  Cloudflare Worker + R2 上传网关发布成可直接使用的图片链接。
---

# 电商主图生成 Skill

## 概述

调用 Gemini 图像生成 API，根据产品图和参数生成专业电商主图。生成后的图片不再依赖本机 `wrangler login` 上传，而是通过一个可分享的 Cloudflare 上传网关发布。

## 使用方式

用户提供产品图片路径或 URL，以及可选参数。脚本会自动完成：

1. 读取产品图
2. 调用 Gemini 生成主图
3. 保存到本地 `./output`
4. 如果配置了上传网关，则自动上传原图和成品图，返回公开链接

## 参数

| 参数 | 必填 | 默认值 | 说明 |
|------|------|--------|------|
| product_image | ✅ | - | 产品图，本地路径或 URL |
| product_name | ✅ | - | 产品名称（中英文均可） |
| scene | ❌ | 书房桌面 | 场景（见下方列表） |
| style | ❌ | 极简主义 | 风格（见下方列表） |
| platform | ❌ | shopee | 平台（决定默认尺寸） |
| size | ❌ | 由 platform 决定 | 尺寸覆盖：1:1 / 4:3 / 3:4 / 16:9 |
| count | ❌ | 1 | 生成数量（最多 4） |

## 执行步骤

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
- 每张图的公开访问 URL（如果配置了上传网关）

## 环境配置

脚本从以下路径读取 `.env`：

`~/.claude/skills/ecommerce-main-image/.env`

最少需要：

```env
GEMINI_API_KEY=your_key
UPLOAD_API_URL=https://upload.yeadon.top
UPLOAD_API_KEY=your_upload_key
UPLOAD_PREFIX=ecommerce-images
```

也可以把 `GEMINI_API_KEY` 换成 `YUNWU_API_KEY`。

## 为什么这是“适合分享”的版本

- 使用者不需要 Cloudflare 账号登录
- 不需要 `wrangler login`
- 不需要暴露 R2 Access Key / Secret
- 只需要一个应用层 API key 就能上传

## Cloudflare Worker 上传网关

仓库内已经附带 Worker 项目：

- `cloudflare-upload-worker/wrangler.jsonc`
- `cloudflare-upload-worker/src/index.ts`

部署后提供：

- `POST /upload?key=<object-key>`：上传文件
- `GET /files/<object-key>`：公开访问图片
- `GET /healthz`：健康检查

## 注意事项

- 生成需要约 30-60 秒，请告知用户等待
- 未配置上传网关时，脚本只会保存本地文件
- 本地输出保存在当前工作目录的 `output/` 文件夹中
- 生成完成后优先展示公开链接，再展示本地路径
