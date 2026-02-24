#!/usr/bin/env python3
"""
Test script for duration validation fix
"""

import sys
sys.path.append('/root/downloader/backend')

from main import VideoInfo

def test_duration_validation():
    print("🧪 Testing VideoInfo duration validation fix")
    
    # Test with float duration (like Pinterest: 19.134)
    test_data = {
        'title': 'Test Video',
        'duration': 19.134,  # Float duration
        'thumbnail': 'https://example.com/thumb.jpg',
        'filesize': 1024000
    }
    
    try:
        video_info = VideoInfo.from_info(test_data)
        print(f"✅ Float duration {test_data['duration']} → Integer: {video_info.duration}")
        print(f"✅ Title: {video_info.title}")
        print(f"✅ File size: {video_info.file_size}")
    except Exception as e:
        print(f"❌ Error: {e}")
        return False
    
    # Test with None duration
    test_data_none = {
        'title': 'Test Video 2',
        'duration': None,
        'thumbnail': None,
        'filesize': None
    }
    
    try:
        video_info = VideoInfo.from_info(test_data_none)
        print(f"✅ None duration handled: {video_info.duration}")
    except Exception as e:
        print(f"❌ Error with None: {e}")
        return False
    
    return True

if __name__ == "__main__":
    success = test_duration_validation()
    print(f"\n{'✅ All tests passed!' if success else '❌ Tests failed!'}")