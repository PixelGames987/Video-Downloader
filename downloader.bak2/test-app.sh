#!/bin/bash

# Video Downloader Application Test Script

echo "🎥 Video Downloader Application - Test Script"
echo "=============================================="
echo ""

# Check if Docker is available
if command -v docker &> /dev/null; then
    echo "✅ Docker is available"
    
    # Check if the single container image is built
    if docker images | grep -q "video-downloader-uvicorn"; then
        echo "✅ Single container image is built (video-downloader-uvicorn)"
        echo ""
        echo "🚀 Ready to start the application!"
        echo "Run: docker run -d --name video-downloader -p 8000:8000 -v ./cache:/app/cache video-downloader-uvicorn"
        echo "Or:  docker-compose up -d"
        echo ""
    else
        echo "🔨 Building single container..."
        echo "Run: docker build . -t video-downloader-uvicorn"
        echo "Then: docker run -d --name video-downloader -p 8000:8000 -v ./cache:/app/cache video-downloader-uvicorn"
        echo ""
    fi
    
    echo "Then access:"
    echo "  - Complete App: http://localhost:8000"
    echo "  - API Documentation: http://localhost:8000/docs"
    echo "  - Health Check: http://localhost:8000/health"
    echo ""
else
    echo "⚠️  Docker not available, showing manual setup instructions..."
    echo ""
fi

echo "📋 Manual Development Setup:"
echo ""
echo "1. Backend Setup:"
echo "   cd backend"
echo "   python3 -m venv venv"
echo "   source venv/bin/activate"
echo "   pip install -r requirements.txt"
echo "   python main.py"
echo ""
echo "2. Frontend Setup (in another terminal):"
echo "   cd frontend"
echo "   npm install"
echo "   npm run build"
echo "   # Frontend will be served by the backend at /"
echo ""
echo "3. Test the API:"
echo "   curl http://localhost:8000/health"
echo ""

echo "🔧 Features Included:"
echo "  ✅ Multi-platform video downloading (YouTube, TikTok, Instagram, etc.)"
echo "  ✅ 1080p quality preference with fallback"
echo "  ✅ 5GB smart cache management"
echo "  ✅ 1GB file size limit"
echo "  ✅ Rate limiting (5/minute, 30/hour)"
echo "  ✅ Modern Vue.js frontend served by uvicorn"
echo "  ✅ FastAPI backend with automatic docs"
echo "  ✅ Single container deployment"
echo "  ✅ Security headers and validation"
echo "  ✅ No authentication required"
echo ""

echo "🛡️  Security Features:"
echo "  ✅ Input validation and sanitization"
echo "  ✅ Rate limiting per IP address"
echo "  ✅ File size restrictions"
echo "  ✅ CORS protection"
echo "  ✅ Security headers"
echo "  ✅ Cache size management"
echo ""

echo "📱 Supported Platforms:"
echo "  • YouTube (youtube.com, youtu.be)"
echo "  • TikTok (tiktok.com)"
echo "  • Instagram (instagram.com)"
echo "  • Twitter/X (twitter.com, x.com)"
echo "  • Facebook (facebook.com)"
echo "  • Vimeo (vimeo.com)"
echo "  • Pinterest (pinterest.com)"
echo "  • And many more via yt-dlp"
echo ""

echo "📖 For detailed documentation, see README.md"