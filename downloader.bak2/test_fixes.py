#!/usr/bin/env python3
"""
Quick test script for the video downloader
"""

import sys
import asyncio
from pathlib import Path
sys.path.append('/root/downloader/backend')

from main import extract_video_info

async def test_video_info(url):
    print(f"Testing: {url}")
    try:
        info = await extract_video_info(url)
        print(f"✅ Title: {info.title}")
        print(f"✅ Duration: {info.duration}s")
        print(f"✅ Formats available: {len(info.formats)}")
        if info.formats:
            print("Top formats:")
            for fmt in info.formats[:3]:
                print(f"  - {fmt['resolution']} ({fmt['ext']})")
        print()
    except Exception as e:
        print(f"❌ Error: {e}")
        print()

async def main():
    print("🧪 Testing Video Downloader with updated yt-dlp\n")
    
    test_urls = [
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        "https://www.youtube.com/watch?v=jNQXAC9IVRw",  # Short video
    ]
    
    for url in test_urls:
        await test_video_info(url)

if __name__ == "__main__":
    asyncio.run(main())