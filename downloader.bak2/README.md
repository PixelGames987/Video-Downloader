# Video Downloader Web App

A production-ready video downloader web application built with Vue.js and FastAPI. Download videos from YouTube, TikTok, Instagram, Twitter, Pinterest, and many more platforms.

## Features

- 🎥 **Multi-Platform Support**: YouTube, TikTok, Instagram, Twitter, Facebook, Vimeo, Pinterest, and more
- 🔄 **Smart Caching**: 5GB cache with automatic cleanup of oldest files
- 📏 **Quality Control**: Automatic 1080p selection (when available) or highest quality fallback
- 🛡️ **Security First**: Rate limiting, file size limits (1GB max), input validation
- 🚀 **Production Ready**: Docker containers, health checks, proper error handling
- 💡 **User Friendly**: Modern UI with real-time feedback and video information preview
- 🔒 **No Authentication**: Simple, anonymous usage with fair usage policies

## Architecture

### Backend (FastAPI + yt-dlp)
- RESTful API with automatic documentation
- Rate limiting (5 downloads/minute, 30 downloads/hour)
- Smart caching system with size management
- Security headers and input validation
- Health monitoring endpoints

### Frontend (Vue.js 3 + Tailwind CSS)
- Modern, responsive interface
- Real-time download progress
- Video information preview
- Error handling with user-friendly messages
- Mobile-optimized design

## Quick Start with Docker

✅ **Single Container with uvicorn** - All working correctly!

**Quick Start:**
```bash
# Option 1: Direct run
docker run -d --name video-downloader -p 8000:8000 -v ./cache:/app/cache video-downloader-uvicorn

# Option 2: Your custom port (e.g., 8004)
docker run -d --name video-downloader -p 8004:8000 -v ./cache:/app/cache video-downloader-uvicorn

# Option 3: Docker Compose
docker-compose up -d
```

2. **Access the application:**
   - Frontend & API: http://localhost:8000
   - API Documentation: http://localhost:8000/docs
   - Health Check: http://localhost:8000/health

3. **Stop the application:**
   ```bash
   docker stop video-downloader
   # or
   docker-compose down
   ```

### 🔧 **Version 3.2 - Improved UI Flow**

✅ **Enhanced User Flow**: Download button moved to video information card  
✅ **Streamlined Input**: Single "Get Video Info" button (now blue) in URL box  
✅ **Logical Workflow**: Get info first, then download from video details  
✅ **Fixed Pinterest Downloads**: Resolved validation error with float durations  
✅ **H.264 Only Downloads**: Forces H.264 codec for maximum device compatibility  
✅ **Real-time Progress Tracking**: Live progress bar with download speed and ETA  
✅ **Production Security**: SSRF protection, enhanced headers, request logging

## Development Setup

### Backend Development

1. **Create Python virtual environment:**
   ```bash
   cd backend
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

2. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

3. **Run the backend:**
   ```bash
   python main.py
   # or
   uvicorn main:app --reload --host 0.0.0.0 --port 8000
   ```

### Frontend Development

1. **Install Node.js dependencies:**
   ```bash
   cd frontend
   npm install
   ```

2. **Start development server:**
   ```bash
   npm run serve
   ```

3. **Build for production:**
   ```bash
   npm run build
   ```

## API Endpoints

### Core Endpoints

- `GET /` - API information
- `GET /health` - Health check with cache statistics
- `POST /api/info` - Get video information without downloading
- `POST /api/download` - Download video and return file ID
- `GET /api/file/{file_id}` - Serve downloaded video file
- `GET /api/thumbnail/{file_id}` - Get video thumbnail URL
- `DELETE /api/file/{file_id}` - Delete cached video file

### Example Usage

```bash
# Get video information
curl -X POST "http://localhost:8000/api/info" \
     -H "Content-Type: application/json" \
     -d '{"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"}'

# Download video
curl -X POST "http://localhost:8000/api/download" \
     -H "Content-Type: application/json" \
     -d '{"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"}'
```

## Security Features

### Rate Limiting
- 5 downloads per minute per IP
- 30 downloads per hour per IP
- Automatic IP-based throttling

### File Security
- Maximum file size: 1GB per download
- Input URL validation
- Secure file serving
- Automatic cache cleanup

### HTTP Security Headers
- X-Frame-Options: SAMEORIGIN
- X-XSS-Protection: 1; mode=block
- X-Content-Type-Options: nosniff
- Content Security Policy
- Referrer Policy: strict-origin-when-cross-origin

### Additional Security
```bash
# Run security configuration
./setup-security.sh
```

## Configuration

### Environment Variables

**Backend:**
- `MAX_CACHE_SIZE`: Cache size limit (default: 5GB)
- `MAX_FILE_SIZE`: Maximum file size (default: 1GB)
- `DOWNLOADS_PER_MINUTE`: Rate limit per minute (default: 5)
- `DOWNLOADS_PER_HOUR`: Rate limit per hour (default: 30)

**Frontend:**
- `VUE_APP_API_URL`: Backend API URL (default: http://localhost:8000)

### Docker Configuration

The application includes production-ready Docker configuration:

- **Multi-stage builds** for optimized image sizes
- **Health checks** for both frontend and backend
- **Volume mounting** for persistent cache storage
- **Security-focused** nginx configuration
- **Automatic restarts** on failure

## Supported Platforms

The application supports video downloads from:

- YouTube (youtube.com, youtu.be)
- TikTok (tiktok.com)
- Instagram (instagram.com)
- Twitter/X (twitter.com, x.com)
- Facebook (facebook.com)
- Vimeo (vimeo.com)
- Pinterest (pinterest.com)
- Reddit (reddit.com)
- Dailymotion (dailymotion.com)
- And many more via yt-dlp

## Monitoring and Maintenance

### Health Monitoring
```bash
# Check backend health
curl http://localhost:8000/health

# Check frontend health
curl http://localhost/
```

### Cache Management
```bash
# View cache statistics
curl http://localhost:8000/health

# Manual cache cleanup (if needed)
docker-compose exec backend find /app/cache -type f -atime +7 -delete
```

### Log Monitoring
```bash
# View application logs
docker-compose logs -f backend
docker-compose logs -f frontend
```

## Production Deployment

### Recommended Production Setup

1. **Use HTTPS**: Configure SSL/TLS certificates
2. **Reverse Proxy**: Use nginx or similar with proper security headers
3. **Monitoring**: Implement logging and monitoring solutions
4. **Backups**: Regular cache cleanup and monitoring
5. **Updates**: Keep yt-dlp and dependencies updated

### Docker Production Deployment

```bash
# Production deployment
docker-compose -f docker-compose.yaml up -d

# With custom environment
docker-compose --env-file .env.production up -d
```

## Troubleshooting

### Common Issues

1. **Download Fails**: Check if the URL is supported and accessible
2. **Rate Limited**: Wait for the rate limit window to reset
3. **File Too Large**: Files over 1GB are automatically rejected
4. **Cache Full**: Old files are automatically deleted when cache exceeds 5GB

### Debug Mode

```bash
# Backend debug mode
cd backend
uvicorn main:app --reload --log-level debug

# Frontend debug mode
cd frontend
npm run serve -- --mode development
```

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests if applicable
5. Submit a pull request

## License

This project is open source and available under the MIT License.

## Disclaimer

This tool is for personal use and educational purposes. Please respect copyright laws and terms of service of the platforms you download content from. The developers are not responsible for any misuse of this tool.