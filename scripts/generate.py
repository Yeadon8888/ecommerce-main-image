#!/usr/bin/env python3
"""
电商主图生成脚本
使用 Gemini API 生成专业电商主图，并通过 Cloudflare Worker 上传网关发布。
"""

import argparse
import base64
import json
import mimetypes
import os
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode


DEFAULT_UPLOAD_PREFIX = "ecommerce-images"

SCENE_MAP = {
    "户外露营": "outdoor camping setting with tent, campfire, and natural wilderness",
    "自然森林": "natural forest with soft dappled sunlight filtering through green leaves",
    "书房桌面": "clean modern desk with books, stationery, and soft natural window light",
    "咖啡馆": "cozy cafe with warm coffee cups, wooden table, and soft ambient lighting",
    "海边沙滩": "golden beach with ocean waves, blue sky, and warm sunlight",
    "现代家居": "modern minimalist home interior with clean lines and neutral tones",
    "工业风": "industrial setting with metal textures, exposed brick, and dramatic lighting",
    "outdoor camping": "outdoor camping setting with tent, campfire, and natural wilderness",
    "natural forest": "natural forest with soft dappled sunlight filtering through green leaves",
    "bookshelf desk": "clean modern desk with books, stationery, and soft natural window light",
    "desk": "clean modern desk with books, stationery, and soft natural window light",
    "cafe": "cozy cafe with warm coffee cups, wooden table, and soft ambient lighting",
    "beach": "golden beach with ocean waves, blue sky, and warm sunlight",
    "modern home": "modern minimalist home interior with clean lines and neutral tones",
    "industrial": "industrial setting with metal textures, exposed brick, and dramatic lighting",
}

STYLE_MAP = {
    "清新日系": "fresh Japanese photography style: soft pastel colors, natural light, clean and airy",
    "极简主义": "minimalist style: clean white space, simple geometric composition, pure and elegant",
    "夜晚氛围": "nighttime atmosphere: dark moody background, dramatic soft lighting, mysterious",
    "油画质感": "oil painting texture: artistic painterly strokes, rich colors, classical art feel",
    "赛博朋克": "cyberpunk style: neon lights, dark background, high contrast, futuristic",
    "复古美式": "retro American style: vintage warm tones, film grain, nostalgic feel",
    "自然田园": "natural pastoral style: green organic textures, soft natural light, earthy tones",
    "japanese fresh": "fresh Japanese photography style: soft pastel colors, natural light, clean and airy",
    "japanese": "fresh Japanese photography style: soft pastel colors, natural light, clean and airy",
    "minimalist": "minimalist style: clean white space, simple geometric composition, pure and elegant",
    "night atmosphere": "nighttime atmosphere: dark moody background, dramatic soft lighting, mysterious",
    "night": "nighttime atmosphere: dark moody background, dramatic soft lighting, mysterious",
    "oil painting": "oil painting texture: artistic painterly strokes, rich colors, classical art feel",
    "cyberpunk": "cyberpunk style: neon lights, dark background, high contrast, futuristic",
    "retro american": "retro American style: vintage warm tones, film grain, nostalgic feel",
    "retro": "retro American style: vintage warm tones, film grain, nostalgic feel",
    "pastoral": "natural pastoral style: green organic textures, soft natural light, earthy tones",
}

PLATFORM_ASPECT = {
    "shopee": "1:1",
    "taobao": "1:1",
    "tmall": "1:1",
    "jd": "1:1",
    "amazon": "4:3",
    "shopify": "16:9",
}


def load_env(skill_dir: Path) -> dict:
    env_path = skill_dir / ".env"
    if not env_path.exists():
        print(f"❌ 未找到 .env 文件：{env_path}")
        print("请创建 .env 文件，最少包含以下内容：")
        print("GEMINI_API_KEY=your_key")
        print("UPLOAD_API_URL=https://upload.yeadon.top")
        print("UPLOAD_API_KEY=your_upload_key")
        sys.exit(1)

    config = {}
    with open(env_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, _, val = line.partition("=")
                config[key.strip()] = val.strip()
    return config


def slugify(text: str) -> str:
    import re

    text = text.strip().replace(" ", "-")
    try:
        from pypinyin import lazy_pinyin

        text = "-".join(lazy_pinyin(text))
    except ImportError:
        text = re.sub(r"[^\w\-\u4e00-\u9fff]", "", text)
    text = text.lower()[:30]
    return text or "product"


def resolve_scene(scene: str) -> str:
    key = scene.strip()
    if key in SCENE_MAP:
        return SCENE_MAP[key]
    key_lower = key.lower()
    if key_lower in SCENE_MAP:
        return SCENE_MAP[key_lower]
    for candidate, value in SCENE_MAP.items():
        if key_lower in candidate.lower() or candidate.lower() in key_lower:
            return value
    return key


def resolve_style(style: str) -> str:
    key = style.strip()
    if key in STYLE_MAP:
        return STYLE_MAP[key]
    key_lower = key.lower()
    if key_lower in STYLE_MAP:
        return STYLE_MAP[key_lower]
    for candidate, value in STYLE_MAP.items():
        if key_lower in candidate.lower() or candidate.lower() in key_lower:
            return value
    return key


def get_aspect_ratio(platform: str, size_override: str | None) -> str:
    if size_override:
        return size_override
    return PLATFORM_ASPECT.get(platform.lower(), "1:1")


def fetch_image_as_base64(source: str) -> tuple[str, str]:
    if source.startswith(("http://", "https://")):
        result = subprocess.run(["curl", "-s", "-L", source], capture_output=True)
        if result.returncode != 0:
            print(f"❌ 下载图片失败：{source}")
            sys.exit(1)
        image_bytes = result.stdout
    else:
        path = Path(source)
        if not path.exists():
            print(f"❌ 本地文件不存在：{source}")
            sys.exit(1)
        with open(path, "rb") as f:
            image_bytes = f.read()

    ext = Path(source.split("?")[0]).suffix.lower()
    mime_map = {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".webp": "image/webp",
        ".gif": "image/gif",
    }
    mime_type = mime_map.get(ext, "image/jpeg")
    if image_bytes[:8] == b"\x89PNG\r\n\x1a\n":
        mime_type = "image/png"
    elif image_bytes[:3] == b"\xff\xd8\xff":
        mime_type = "image/jpeg"
    elif image_bytes[:4] == b"RIFF" and image_bytes[8:12] == b"WEBP":
        mime_type = "image/webp"

    return base64.b64encode(image_bytes).decode("utf-8"), mime_type


def guess_mime_type(path: Path) -> str:
    mime_type, _ = mimetypes.guess_type(path.name)
    return mime_type or "application/octet-stream"


def build_upload_key(prefix: str, folder: str, product_name: str, path: Path) -> str:
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    stem = slugify(product_name)
    extension = path.suffix.lower() or ".bin"
    parts = [prefix.strip("/"), folder.strip("/"), f"{timestamp}_{stem}{extension}"]
    return "/".join(part for part in parts if part)


def upload_via_gateway(local_path: str, object_key: str, config: dict) -> str:
    upload_api_url = config.get("UPLOAD_API_URL", "").rstrip("/")
    upload_api_key = config.get("UPLOAD_API_KEY", "")
    if not upload_api_url or not upload_api_key:
        print("❌ 缺少上传网关配置：UPLOAD_API_URL / UPLOAD_API_KEY")
        sys.exit(1)

    content_type = guess_mime_type(Path(local_path))
    url = f"{upload_api_url}/upload?{urlencode({'key': object_key})}"

    result = subprocess.run(
        [
            "curl",
            "-s",
            "-X",
            "POST",
            url,
            "-H",
            f"X-Upload-Key: {upload_api_key}",
            "-H",
            f"Content-Type: {content_type}",
            "--data-binary",
            f"@{local_path}",
        ],
        capture_output=True,
        text=True,
    )

    try:
        response = json.loads(result.stdout)
    except json.JSONDecodeError:
        print(f"❌ 上传网关响应解析失败：{result.stdout}")
        sys.exit(1)

    if not response.get("success"):
        print(f"❌ 上传失败：{response}")
        sys.exit(1)

    return response["url"]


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
        "contents": [
            {
                "parts": [
                    {
                        "inlineData": {
                            "mimeType": mime_type,
                            "data": product_image_b64,
                        }
                    },
                    {"text": prompt},
                ]
            }
        ],
        "generationConfig": {"responseModalities": ["IMAGE", "TEXT"]},
    }

    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as tf:
        json.dump(payload, tf)
        payload_path = tf.name

    try:
        result = subprocess.run(
            [
                "curl",
                "-s",
                "-X",
                "POST",
                "https://yunwu.ai/v1beta/models/gemini-3.1-flash-image-preview:generateContent",
                "-H",
                "Content-Type: application/json",
                "-H",
                f"x-goog-api-key: {api_key}",
                "-d",
                f"@{payload_path}",
            ],
            capture_output=True,
            text=True,
        )
    finally:
        os.unlink(payload_path)

    try:
        response = json.loads(result.stdout)
    except json.JSONDecodeError:
        print(f"❌ Gemini 响应解析失败：{result.stdout[:500]}")
        sys.exit(1)

    if "error" in response:
        print(f"❌ Gemini API 错误：{response['error']}")
        sys.exit(1)

    if "candidates" not in response:
        print(f"❌ Gemini 未返回结果：{json.dumps(response)[:500]}")
        sys.exit(1)

    for part in response["candidates"][0]["content"]["parts"]:
        if "inlineData" in part:
            return base64.b64decode(part["inlineData"]["data"])

    print("❌ Gemini 未返回图片数据")
    sys.exit(1)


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

    count = min(max(args.count, 1), 4)
    skill_dir = Path(__file__).parent.parent
    config = load_env(skill_dir)
    image_api_key = config.get("YUNWU_API_KEY") or config.get("GEMINI_API_KEY")
    if not image_api_key:
        print("❌ 缺少 GEMINI_API_KEY 或 YUNWU_API_KEY")
        sys.exit(1)

    upload_enabled = bool(config.get("UPLOAD_API_URL") and config.get("UPLOAD_API_KEY"))
    upload_prefix = config.get("UPLOAD_PREFIX", DEFAULT_UPLOAD_PREFIX)

    scene_desc = resolve_scene(args.scene)
    style_desc = resolve_style(args.style)
    aspect_ratio = get_aspect_ratio(args.platform, args.size)

    print("\n🛍️  电商主图生成")
    print(f"   产品：{args.product_name}")
    print(f"   场景：{args.scene}")
    print(f"   风格：{args.style}")
    print(f"   平台：{args.platform}  尺寸：{aspect_ratio}")
    print(f"   生成数量：{count} 张")
    if upload_enabled:
        print(f"   上传网关：{config['UPLOAD_API_URL']}")
    else:
        print("   上传网关：未配置，将只保存本地文件")

    print("\n⏳ 正在处理产品图片...")
    product_b64, mime_type = fetch_image_as_base64(args.product_image)
    print(f"✅ 产品图读取完成（{mime_type}）")

    if upload_enabled and not args.product_image.startswith("http"):
        source_path = Path(args.product_image).resolve()
        source_key = build_upload_key(upload_prefix, "source", args.product_name, source_path)
        source_url = upload_via_gateway(str(source_path), source_key, config)
        print(f"✅ 产品原图已上传：{source_url}")

    output_dir = Path.cwd() / "output"
    output_dir.mkdir(exist_ok=True)

    results = []
    for index in range(count):
        if count > 1:
            print(f"\n🎨 正在生成第 {index + 1}/{count} 张...")
        else:
            print("\n🎨 正在调用 Gemini 生成主图...")

        image_bytes = call_gemini(
            product_image_b64=product_b64,
            mime_type=mime_type,
            product_name=args.product_name,
            scene_desc=scene_desc,
            style_desc=style_desc,
            platform=args.platform,
            aspect_ratio=aspect_ratio,
            api_key=image_api_key,
        )

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{slugify(args.product_name)}_{args.platform.lower()}_{slugify(args.style)}_{timestamp}_{index + 1}.png"
        local_path = output_dir / filename
        local_path.write_bytes(image_bytes)
        print(f"✅ 本地保存：{local_path}")

        public_url = ""
        if upload_enabled:
            object_key = build_upload_key(upload_prefix, "generated", args.product_name, local_path)
            public_url = upload_via_gateway(str(local_path), object_key, config)
            print(f"✅ 公开链接：{public_url}")

        results.append(
            {
                "index": index + 1,
                "local_path": str(local_path),
                "url": public_url,
            }
        )

        if index < count - 1:
            time.sleep(1)

    print(f"\n{'=' * 50}")
    print(f"🎉 生成完成！共 {len(results)} 张主图")
    print(f"{'=' * 50}")
    for result in results:
        if count > 1:
            print(f"\n📸 第 {result['index']} 张")
        print(f"   本地路径：{result['local_path']}")
        if result["url"]:
            print(f"   公开链接：{result['url']}")
    print()


if __name__ == "__main__":
    main()
