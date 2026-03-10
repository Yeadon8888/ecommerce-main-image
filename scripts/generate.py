#!/usr/bin/env python3
"""
电商主图生成脚本
使用 Gemini API 生成专业电商主图，上传到 Cloudflare R2
"""

import argparse
import base64
import json
import os
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

# ─── 配置映射 ────────────────────────────────────────────────────────────────

SCENE_MAP = {
    # 中文键
    "户外露营": "outdoor camping setting with tent, campfire, and natural wilderness",
    "自然森林": "natural forest with soft dappled sunlight filtering through green leaves",
    "书房桌面": "clean modern desk with books, stationery, and soft natural window light",
    "咖啡馆":   "cozy cafe with warm coffee cups, wooden table, and soft ambient lighting",
    "海边沙滩": "golden beach with ocean waves, blue sky, and warm sunlight",
    "现代家居": "modern minimalist home interior with clean lines and neutral tones",
    "工业风":   "industrial setting with metal textures, exposed brick, and dramatic lighting",
    # 英文别名
    "outdoor camping": "outdoor camping setting with tent, campfire, and natural wilderness",
    "natural forest":  "natural forest with soft dappled sunlight filtering through green leaves",
    "bookshelf desk":  "clean modern desk with books, stationery, and soft natural window light",
    "desk":            "clean modern desk with books, stationery, and soft natural window light",
    "cafe":            "cozy cafe with warm coffee cups, wooden table, and soft ambient lighting",
    "beach":           "golden beach with ocean waves, blue sky, and warm sunlight",
    "modern home":     "modern minimalist home interior with clean lines and neutral tones",
    "industrial":      "industrial setting with metal textures, exposed brick, and dramatic lighting",
}

STYLE_MAP = {
    # 中文键
    "清新日系": "fresh Japanese photography style: soft pastel colors, natural light, clean and airy",
    "极简主义": "minimalist style: clean white space, simple geometric composition, pure and elegant",
    "夜晚氛围": "nighttime atmosphere: dark moody background, dramatic soft lighting, mysterious",
    "油画质感": "oil painting texture: artistic painterly strokes, rich colors, classical art feel",
    "赛博朋克": "cyberpunk style: neon lights, dark background, high contrast, futuristic",
    "复古美式": "retro American style: vintage warm tones, film grain, nostalgic feel",
    "自然田园": "natural pastoral style: green organic textures, soft natural light, earthy tones",
    # 英文别名
    "japanese fresh":   "fresh Japanese photography style: soft pastel colors, natural light, clean and airy",
    "japanese":         "fresh Japanese photography style: soft pastel colors, natural light, clean and airy",
    "minimalist":       "minimalist style: clean white space, simple geometric composition, pure and elegant",
    "night atmosphere": "nighttime atmosphere: dark moody background, dramatic soft lighting, mysterious",
    "night":            "nighttime atmosphere: dark moody background, dramatic soft lighting, mysterious",
    "oil painting":     "oil painting texture: artistic painterly strokes, rich colors, classical art feel",
    "cyberpunk":        "cyberpunk style: neon lights, dark background, high contrast, futuristic",
    "retro american":   "retro American style: vintage warm tones, film grain, nostalgic feel",
    "retro":            "retro American style: vintage warm tones, film grain, nostalgic feel",
    "pastoral":         "natural pastoral style: green organic textures, soft natural light, earthy tones",
}

PLATFORM_ASPECT = {
    "shopee":  "1:1",
    "taobao":  "1:1",
    "tmall":   "1:1",
    "jd":      "1:1",
    "amazon":  "4:3",
    "shopify": "16:9",
}

# ─── 工具函数 ─────────────────────────────────────────────────────────────────

def load_env(skill_dir: Path) -> dict:
    """从 .env 文件加载配置"""
    env_path = skill_dir / ".env"
    if not env_path.exists():
        print(f"❌ 未找到 .env 文件：{env_path}")
        print("请创建 .env 文件，内容如下：")
        print("GEMINI_API_KEY=your_key")
        print("R2_BUCKET=auto-short")
        print("R2_PUBLIC_URL=https://oss.yeadon.top")
        print("CF_ACCOUNT_ID=your_account_id")
        sys.exit(1)

    config = {}
    with open(env_path) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, _, val = line.partition("=")
                config[key.strip()] = val.strip()
    return config


def get_wrangler_token() -> str:
    """从 wrangler 配置文件读取 OAuth token"""
    config_paths = [
        Path.home() / "Library/Preferences/.wrangler/config/default.toml",
        Path.home() / ".config/wrangler/config/default.toml",
    ]
    for path in config_paths:
        if path.exists():
            with open(path) as f:
                for line in f:
                    if line.strip().startswith("oauth_token"):
                        token = line.split("=", 1)[1].strip().strip('"').strip("'")
                        return token
    print("❌ 未找到 wrangler OAuth token，请运行 `npx wrangler login` 重新认证")
    sys.exit(1)


def slugify(text: str) -> str:
    """将文本转为文件名安全的 slug（支持中文拼音化或直接保留）"""
    import re
    # 移除特殊字符，保留字母、数字、中文、连字符
    text = text.strip().replace(" ", "-")
    # 尝试用拼音库转换（如果有的话），否则保留中文字符
    try:
        from pypinyin import lazy_pinyin
        text = "-".join(lazy_pinyin(text))
    except ImportError:
        # 没有拼音库：保留中文但限制长度，替换空格
        text = re.sub(r"[^\w\-\u4e00-\u9fff]", "", text)
    text = text.lower()[:30]
    return text or "product"


def resolve_scene(scene: str) -> str:
    """将场景参数映射为英文描述"""
    key = scene.strip()
    if key in SCENE_MAP:
        return SCENE_MAP[key]
    key_lower = key.lower()
    if key_lower in SCENE_MAP:
        return SCENE_MAP[key_lower]
    # 模糊匹配
    for k, v in SCENE_MAP.items():
        if key_lower in k.lower() or k.lower() in key_lower:
            return v
    # 直接使用用户输入
    return key


def resolve_style(style: str) -> str:
    """将风格参数映射为英文描述"""
    key = style.strip()
    if key in STYLE_MAP:
        return STYLE_MAP[key]
    key_lower = key.lower()
    if key_lower in STYLE_MAP:
        return STYLE_MAP[key_lower]
    for k, v in STYLE_MAP.items():
        if key_lower in k.lower() or k.lower() in key_lower:
            return v
    return key


def get_aspect_ratio(platform: str, size_override: str | None) -> str:
    """获取最终使用的宽高比"""
    if size_override:
        return size_override
    return PLATFORM_ASPECT.get(platform.lower(), "1:1")


def fetch_image_as_base64(source: str) -> tuple[str, str]:
    """
    获取图片并返回 (base64字符串, mime_type)
    source 可以是本地路径或 URL
    """
    if source.startswith("http://") or source.startswith("https://"):
        # URL：用 curl 下载
        result = subprocess.run(
            ["curl", "-s", "-L", source],
            capture_output=True
        )
        if result.returncode != 0:
            print(f"❌ 下载图片失败：{source}")
            sys.exit(1)
        image_bytes = result.stdout
    else:
        # 本地文件
        path = Path(source)
        if not path.exists():
            print(f"❌ 本地文件不存在：{source}")
            sys.exit(1)
        with open(path, "rb") as f:
            image_bytes = f.read()

    # 检测 MIME 类型
    ext = Path(source.split("?")[0]).suffix.lower()
    mime_map = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
                ".webp": "image/webp", ".gif": "image/gif"}
    mime_type = mime_map.get(ext, "image/jpeg")

    # 检查文件头来确认类型
    if image_bytes[:8] == b'\x89PNG\r\n\x1a\n':
        mime_type = "image/png"
    elif image_bytes[:3] == b'\xff\xd8\xff':
        mime_type = "image/jpeg"
    elif image_bytes[:4] == b'RIFF' and image_bytes[8:12] == b'WEBP':
        mime_type = "image/webp"

    return base64.b64encode(image_bytes).decode("utf-8"), mime_type


def upload_to_r2(local_path: str, r2_key: str, config: dict, cf_token: str) -> str:
    """上传文件到 R2，返回公开 URL"""
    account_id = config["CF_ACCOUNT_ID"]
    bucket = config["R2_BUCKET"]
    public_url = config["R2_PUBLIC_URL"].rstrip("/")

    # 检测 content-type
    ext = Path(local_path).suffix.lower()
    ct_map = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
              ".webp": "image/webp"}
    content_type = ct_map.get(ext, "image/png")

    url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/r2/buckets/{bucket}/objects/{r2_key}"

    result = subprocess.run(
        [
            "curl", "-s", "-X", "PUT", url,
            "-H", f"Authorization: Bearer {cf_token}",
            "-H", f"Content-Type: {content_type}",
            "--data-binary", f"@{local_path}",
        ],
        capture_output=True, text=True
    )

    try:
        resp = json.loads(result.stdout)
        if not resp.get("success"):
            print(f"❌ R2 上传失败：{resp}")
            sys.exit(1)
    except json.JSONDecodeError:
        print(f"❌ R2 响应解析失败：{result.stdout}")
        sys.exit(1)

    return f"{public_url}/{r2_key}"


def call_gemini(
    product_image_b64: str,
    mime_type: str,
    product_name: str,
    scene_desc: str,
    style_desc: str,
    platform: str,
    aspect_ratio: str,
    api_key: str,
) -> bytes:
    """调用 Gemini API 生成图片，返回图片字节数据"""

    prompt = f"""You are a professional e-commerce product photographer and image editor.

Task: Create a high-quality e-commerce main product image for "{product_name}".

Instructions:
- Keep the original product as the primary subject, prominent and clearly recognizable in the foreground
- Scene background: {scene_desc}
- Visual style: {style_desc}
- Platform optimization: This image is for {platform} — make it visually compelling for that platform's product listings
- Lighting: natural and flattering, highlighting the product's key features and details
- Background should beautifully complement but never overpower or obscure the product
- Composition should feel like {aspect_ratio} aspect ratio framing
- Color grading and tone should match the chosen visual style
- The final result must look like a real, professional commercial product photograph — not an illustration or cartoon

Product placement guidelines: center the product, well-lit, occupying approximately 60-70% of the frame. The product should be the clear focal point."""

    payload = {
        "contents": [{
            "parts": [
                {
                    "inlineData": {
                        "mimeType": mime_type,
                        "data": product_image_b64
                    }
                },
                {"text": prompt}
            ]
        }],
        "generationConfig": {
            "responseModalities": ["IMAGE", "TEXT"]
        }
    }

    # 写入临时文件（避免 shell 转义问题）
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as tf:
        json.dump(payload, tf)
        payload_path = tf.name

    try:
        result = subprocess.run(
            [
                "curl", "-s", "-X", "POST",
                "https://yunwu.ai/v1beta/models/gemini-3.1-flash-image-preview:generateContent",
                "-H", "Content-Type: application/json",
                "-H", f"x-goog-api-key: {api_key}",
                "-d", f"@{payload_path}",
            ],
            capture_output=True, text=True
        )
    finally:
        os.unlink(payload_path)

    try:
        resp = json.loads(result.stdout)
    except json.JSONDecodeError:
        print(f"❌ Gemini 响应解析失败：{result.stdout[:500]}")
        sys.exit(1)

    if "error" in resp:
        print(f"❌ Gemini API 错误：{resp['error']}")
        sys.exit(1)

    if "candidates" not in resp:
        print(f"❌ Gemini 未返回结果：{json.dumps(resp)[:500]}")
        sys.exit(1)

    # 提取图片数据
    for part in resp["candidates"][0]["content"]["parts"]:
        if "inlineData" in part:
            return base64.b64decode(part["inlineData"]["data"])

    print("❌ Gemini 未返回图片数据")
    sys.exit(1)


# ─── 主流程 ──────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="电商主图生成工具")
    parser.add_argument("--product-image", required=True, help="产品图片（本地路径或 URL）")
    parser.add_argument("--product-name", required=True, help="产品名称")
    parser.add_argument("--scene", default="书房桌面", help="场景（默认：书房桌面）")
    parser.add_argument("--style", default="极简主义", help="风格（默认：极简主义）")
    parser.add_argument("--platform", default="shopee", help="平台（默认：shopee）")
    parser.add_argument("--size", default=None, help="尺寸覆盖：1:1 / 4:3 / 3:4 / 16:9")
    parser.add_argument("--count", type=int, default=1, help="生成数量（默认：1，最多 4）")
    args = parser.parse_args()

    # 校验
    count = min(max(args.count, 1), 4)

    # 加载配置
    skill_dir = Path(__file__).parent.parent
    config = load_env(skill_dir)
    cf_token = get_wrangler_token()

    # 解析参数
    scene_desc = resolve_scene(args.scene)
    style_desc = resolve_style(args.style)
    aspect_ratio = get_aspect_ratio(args.platform, args.size)

    print(f"\n🛍️  电商主图生成")
    print(f"   产品：{args.product_name}")
    print(f"   场景：{args.scene}")
    print(f"   风格：{args.style}")
    print(f"   平台：{args.platform}  尺寸：{aspect_ratio}")
    print(f"   生成数量：{count} 张")
    print(f"\n⏳ 正在处理产品图片...")

    # 获取产品图 base64
    product_b64, mime_type = fetch_image_as_base64(args.product_image)
    print(f"✅ 产品图读取完成（{mime_type}）")

    # 如果是本地文件，先上传到 R2（供记录，Gemini 用 base64）
    source_url = args.product_image
    if not args.product_image.startswith("http"):
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        source_key = f"ecommerce-images/source_{slugify(args.product_name)}_{ts}.png"
        source_url = upload_to_r2(args.product_image, source_key, config, cf_token)
        print(f"✅ 产品原图已上传：{source_url}")

    # 创建本地 output 目录
    output_dir = Path.cwd() / "output"
    output_dir.mkdir(exist_ok=True)

    results = []

    for i in range(count):
        if count > 1:
            print(f"\n🎨 正在生成第 {i+1}/{count} 张...")
        else:
            print(f"\n🎨 正在调用 Gemini 生成主图...")

        image_bytes = call_gemini(
            product_image_b64=product_b64,
            mime_type=mime_type,
            product_name=args.product_name,
            scene_desc=scene_desc,
            style_desc=style_desc,
            platform=args.platform,
            aspect_ratio=aspect_ratio,
            api_key=config["GEMINI_API_KEY"],
        )

        # 保存本地
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        style_slug = slugify(args.style)
        platform_slug = args.platform.lower()
        name_slug = slugify(args.product_name)
        filename = f"{name_slug}_{platform_slug}_{style_slug}_{ts}_{i+1}.png"

        local_path = output_dir / filename
        with open(local_path, "wb") as f:
            f.write(image_bytes)
        print(f"✅ 本地保存：{local_path}")

        # 上传到 R2
        r2_key = f"ecommerce-images/{filename}"
        public_url = upload_to_r2(str(local_path), r2_key, config, cf_token)
        print(f"✅ CDN URL：{public_url}")

        results.append({
            "index": i + 1,
            "local_path": str(local_path),
            "url": public_url,
        })

        # 多张时稍作间隔
        if i < count - 1:
            time.sleep(1)

    # 汇总输出
    print(f"\n{'='*50}")
    print(f"🎉 生成完成！共 {len(results)} 张主图")
    print(f"{'='*50}")
    for r in results:
        if count > 1:
            print(f"\n📸 第 {r['index']} 张")
        print(f"   本地路径：{r['local_path']}")
        print(f"   公开链接：{r['url']}")
    print()


if __name__ == "__main__":
    main()
