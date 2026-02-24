#!/usr/bin/env python3

import os
import asyncio
import time
import hashlib
import json
import logging
import re
import uuid
import zipfile
import ipaddress
from pathlib import Path
from typing import Optional, Dict, Any
from datetime import datetime, timedelta
from urllib.parse import urlparse

import yt_dlp
from fastapi import FastAPI, HTTPException, Request, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, HttpUrl
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Configuration
import os
if os.getenv("DOCKER_ENV") == "true":
    CACHE_DIR = Path("/app/cache")
    STATIC_DIR = Path("/app/static")
else:
    CACHE_DIR = Path("../cache")
    STATIC_DIR = Path("../frontend/dist")

MAX_CACHE_SIZE = 5 * 1024 * 1024 * 1024  # 5GB
MAX_FILE_SIZE = 1024 * 1024 * 1024  # 1GB
DOWNLOADS_PER_MINUTE = 5
DOWNLOADS_PER_HOUR = 30

# Ensure cache directory exists
CACHE_DIR.mkdir(exist_ok=True)

# Rate limiter
limiter = Limiter(key_func=get_remote_address)
app = FastAPI(title="Video Downloader API", version="1.0.0")
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# CORS middleware - Restrict origins for production
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # TODO: Change to your domain in production
    allow_credentials=False,  # Important: Keep False for public APIs
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["*"],
)

# Mount static files (frontend)
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    # Also mount assets directly for the built Vue.js app
    app.mount("/js", StaticFiles(directory=STATIC_DIR / "js"), name="js")
    app.mount("/css", StaticFiles(directory=STATIC_DIR / "css"), name="css")
    
    # Serve favicon if it exists
    favicon_path = STATIC_DIR / "favicon.ico"
    if favicon_path.exists():
        @app.get("/favicon.ico")
        async def favicon():
            return FileResponse(favicon_path)

# Store download progress globally (in production, use Redis or database)
download_progress = {}
batch_progress = {}

class ProgressHook:
    def __init__(self, file_id: str):
        self.file_id = file_id
        
    def __call__(self, d):
        if d['status'] == 'downloading':
            downloaded = d.get('downloaded_bytes', 0)
            total = d.get('total_bytes') or d.get('total_bytes_estimate', 0)
            speed = d.get('speed', 0)
            eta = d.get('eta', 0)
            
            progress = {
                'status': 'downloading',
                'downloaded_bytes': downloaded,
                'total_bytes': total,
                'percentage': (downloaded / total * 100) if total > 0 else 0,
                'speed': speed,
                'eta': eta
            }
            download_progress[self.file_id] = progress
        elif d['status'] == 'finished':
            download_progress[self.file_id] = {
                'status': 'finished',
                'percentage': 100,
                'filename': d.get('filename', '')
            }

class BatchProgressHook:
    """Progress hook that mirrors per-video percentage into the batch_progress dict"""
    def __init__(self, batch_id: str, video_index: int):
        self.batch_id = batch_id
        self.video_index = video_index

    def __call__(self, d):
        if self.batch_id not in batch_progress:
            return
        videos = batch_progress[self.batch_id].get('videos', [])
        if self.video_index >= len(videos):
            return
        video = videos[self.video_index]
        if d['status'] == 'downloading':
            downloaded = d.get('downloaded_bytes', 0)
            total = d.get('total_bytes') or d.get('total_bytes_estimate', 0)
            video['percentage'] = (downloaded / total * 100) if total > 0 else 0
            video['speed'] = d.get('speed', 0)
            video['eta'] = d.get('eta', 0)
        elif d['status'] == 'finished':
            video['percentage'] = 100

class DownloadRequest(BaseModel):
    url: HttpUrl
    quality: Optional[str] = "1080p"

class VideoInfo(BaseModel):
    title: str
    duration: Optional[int] = None
    thumbnail: Optional[str] = None
    file_size: Optional[int] = None
    
    @classmethod
    def from_info(cls, info: dict):
        """Create VideoInfo from yt-dlp info dict with proper type conversion"""
        duration = info.get('duration')
        if duration is not None:
            duration = int(float(duration))  # Convert float to int
            
        return cls(
            title=info.get('title', 'Unknown Title'),
            duration=duration,
            thumbnail=info.get('thumbnail'),
            file_size=info.get('filesize')
        )

class DownloadResponse(BaseModel):
    status: str
    message: str
    file_id: Optional[str] = None
    info: Optional[VideoInfo] = None

class BatchDownloadRequest(BaseModel):
    urls: list

def get_cache_size() -> int:
    """Calculate total size of cache directory"""
    total_size = 0
    for file_path in CACHE_DIR.rglob('*'):
        if file_path.is_file():
            total_size += file_path.stat().st_size
    return total_size

def cleanup_cache():
    """Remove oldest files if cache exceeds size limit"""
    while get_cache_size() > MAX_CACHE_SIZE:
        files = [(f, f.stat().st_mtime) for f in CACHE_DIR.rglob('*') if f.is_file()]
        if not files:
            break
        
        oldest_file = min(files, key=lambda x: x[1])[0]
        oldest_file.unlink()
        
        # Also remove associated metadata file
        metadata_file = oldest_file.with_suffix('.json')
        if metadata_file.exists():
            metadata_file.unlink()

def get_file_hash(url: str) -> str:
    """Generate a unique hash for the URL"""
    return hashlib.md5(url.encode()).hexdigest()

def get_ydl_opts(file_path: Path) -> Dict[str, Any]:
    """Get yt-dlp options"""
    return {
        'outtmpl': str(file_path / '%(title)s.%(ext)s'),
        'format': 'bestvideo[vcodec^=avc][height<=1080]+bestaudio/best[vcodec^=avc][height<=1080]/bestvideo[height<=1080]+bestaudio/best[height<=1080]/best',
        'noplaylist': True,
        'extractaudio': False,
        'embed_subs': False,
        'writesubtitles': False,
        'writeautomaticsub': False,
        'ignoreerrors': True,
        'no_warnings': False,
        'quiet': False,
        'max_filesize': MAX_FILE_SIZE,
        'extractor_args': {
            'youtube': {
                'skip': ['hls']
            }
        }
    }

import re
from urllib.parse import urlparse

def validate_url(url: str) -> bool:
    """Validate URL to prevent SSRF attacks"""
    try:
        parsed = urlparse(str(url))
        
        # Must be HTTP/HTTPS
        if parsed.scheme not in ['http', 'https']:
            return False
            
        # Block private/local networks
        if parsed.hostname:
            hostname = parsed.hostname.lower()
            # Block localhost
            if hostname in ['localhost', '0.0.0.0']:
                return False
            # Try to parse as IP address for comprehensive private range checking
            try:
                ip = ipaddress.ip_address(hostname)
                if (ip.is_private or ip.is_loopback or ip.is_link_local or
                        ip.is_reserved or ip.is_unspecified or ip.is_multicast):
                    return False
            except ValueError:
                # Not an IP address, it's a hostname - allow valid hostnames
                pass
                
        return True
    except Exception:
        return False

def validate_file_id(file_id: str) -> str:
    """Validate that a file_id is a safe MD5 hex string to prevent path traversal"""
    if not re.match(r'^[a-f0-9]{32}$', file_id):
        raise HTTPException(status_code=400, detail="Invalid file ID format")
    return file_id

def validate_batch_id(batch_id: str) -> str:
    """Validate that a batch_id is a safe UUID string to prevent path traversal"""
    if not re.match(r'^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$', batch_id):
        raise HTTPException(status_code=400, detail="Invalid batch ID format")
    return batch_id

def sanitize_filename(filename: str) -> str:
    """Sanitize filename to prevent path traversal and shell injection in zip archives"""
    # Strip any directory components
    name = Path(filename).name
    # Replace any character that isn't alphanumeric, space, dash, underscore, or dot
    name = re.sub(r'[^\w\s\-_\.]', '_', name)
    # Prevent hidden files
    name = name.lstrip('.')
    # Limit length
    name = name[:200]
    return name or 'video'

async def extract_video_info(url: str) -> VideoInfo:
    """Extract video information without downloading"""
    # Validate URL to prevent SSRF
    if not validate_url(url):
        raise HTTPException(status_code=400, detail="Invalid or restricted URL")
        
    ydl_opts = {
        'quiet': True,
        'no_warnings': True,
        'extract_flat': False,
        'format': 'bestvideo[vcodec^=avc][height<=1080]+bestaudio/best[vcodec^=avc][height<=1080]/bestvideo[height<=1080]+bestaudio/best[height<=1080]/best',
    }
    
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        try:
            info = ydl.extract_info(url, download=False)
            
            if not info:
                raise HTTPException(status_code=400, detail="Could not extract video information")
            
            return VideoInfo.from_info(info)
        except yt_dlp.DownloadError as e:
            error_msg = str(e)
            if "403" in error_msg or "Forbidden" in error_msg:
                raise HTTPException(status_code=400, detail="Access denied by the platform. This content may be restricted.")
            elif "sigi state" in error_msg or "Unable to extract" in error_msg:
                raise HTTPException(status_code=400, detail="Platform extraction failed. Try a different URL.")
            else:
                raise HTTPException(status_code=400, detail=f"Failed to extract video info: {error_msg}")
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Unexpected error during info extraction: {str(e)}")

async def download_video(url: str, file_id: str, extra_hook=None) -> tuple[Path, VideoInfo]:
    """Download video and return file path and info"""
    # Validate URL to prevent SSRF
    if not validate_url(url):
        raise HTTPException(status_code=400, detail="Invalid or restricted URL")
        
    cache_subdir = CACHE_DIR / file_id
    cache_subdir.mkdir(exist_ok=True)
    
    ydl_opts = get_ydl_opts(cache_subdir)
    hooks = [ProgressHook(file_id)]
    if extra_hook is not None:
        hooks.append(extra_hook)
    ydl_opts['progress_hooks'] = hooks
    
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        try:
            # Extract info first
            info = ydl.extract_info(url, download=False)
            
            if not info:
                raise HTTPException(status_code=400, detail="Could not extract video information for download")
            
            # Check file size
            filesize = info.get('filesize')
            if filesize and filesize > MAX_FILE_SIZE:
                raise HTTPException(status_code=413, detail="File too large (max 1GB)")
            
            # Initialize progress
            download_progress[file_id] = {'status': 'starting', 'percentage': 0}
            
            # Download the video
            ydl.download([url])
            
            # Find the downloaded file
            downloaded_files = list(cache_subdir.glob('*'))
            video_files = [f for f in downloaded_files if f.suffix.lower() in ['.mp4', '.webm', '.mkv', '.avi', '.mov', '.m4v']]
            
            if not video_files:
                raise HTTPException(status_code=500, detail="Download completed but no video file found")
            
            video_file = video_files[0]
            
            # Create video info with proper type conversion
            video_info = VideoInfo.from_info({
                **info,
                'filesize': video_file.stat().st_size  # Use actual file size
            })
            
            # Save metadata
            metadata_file = cache_subdir / 'metadata.json'
            with open(metadata_file, 'w') as f:
                json.dump({
                    'title': video_info.title,
                    'duration': video_info.duration,
                    'thumbnail': video_info.thumbnail,
                    'file_size': video_info.file_size,
                    'download_time': datetime.now().isoformat(),
                    'original_url': url
                }, f)
            
            # Mark progress as complete
            download_progress[file_id] = {'status': 'completed', 'percentage': 100}
            
            return video_file, video_info
            
        except yt_dlp.DownloadError as e:
            download_progress[file_id] = {'status': 'error', 'error': str(e)}
            error_msg = str(e)
            if "403" in error_msg or "Forbidden" in error_msg:
                raise HTTPException(status_code=400, detail="Access denied by the platform. This content may be restricted.")
            elif "sigi state" in error_msg or "Unable to extract" in error_msg:
                raise HTTPException(status_code=400, detail="Platform extraction failed. This platform may have updated their security.")
            else:
                raise HTTPException(status_code=400, detail=f"Download failed: {error_msg}")
        except HTTPException:
            download_progress[file_id] = {'status': 'error', 'error': 'HTTP Exception'}
            raise
        except Exception as e:
            download_progress[file_id] = {'status': 'error', 'error': str(e)}
            raise HTTPException(status_code=500, detail=f"Unexpected download error: {str(e)}")

@app.get("/")
async def serve_frontend():
    """Serve the frontend index.html"""
    if STATIC_DIR.exists():
        response = FileResponse(STATIC_DIR / "index.html")
        # Add security headers
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response
    return {"message": "Video Downloader API", "version": "3.1", "note": "Frontend not available"}

@app.get("/health")
async def health_check():
    cache_size = get_cache_size()
    return {
        "status": "healthy",
        "cache_size_mb": round(cache_size / (1024 * 1024), 2),
        "cache_limit_mb": round(MAX_CACHE_SIZE / (1024 * 1024), 2),
    }

@app.post("/api/info", response_model=DownloadResponse)
@limiter.limit(f"{DOWNLOADS_PER_MINUTE}/minute")
async def get_video_info(request: Request, download_req: DownloadRequest):
    """Get video information without downloading"""
    try:
        info = await extract_video_info(str(download_req.url))
        return DownloadResponse(
            status="success",
            message="Video information extracted",
            info=info
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get video info: {str(e)}")

@app.post("/api/download", response_model=DownloadResponse)
@limiter.limit(f"{DOWNLOADS_PER_MINUTE}/minute")
@limiter.limit(f"{DOWNLOADS_PER_HOUR}/hour")
async def download_video_endpoint(request: Request, download_req: DownloadRequest, background_tasks: BackgroundTasks):
    """Start video download and return file ID"""
    try:
        file_id = get_file_hash(str(download_req.url))
        cache_subdir = CACHE_DIR / file_id
        
        # Check if already cached
        if cache_subdir.exists():
            metadata_file = cache_subdir / 'metadata.json'
            if metadata_file.exists():
                with open(metadata_file, 'r') as f:
                    metadata = json.load(f)
                
                video_files = [f for f in cache_subdir.glob('*') 
                             if f.suffix in ['.mp4', '.webm', '.mkv', '.avi', '.mov']]
                
                if video_files:
                    # Use from_info to handle type conversion for cached data too
                    info = VideoInfo.from_info(metadata)
                    return DownloadResponse(
                        status="success",
                        message="Video retrieved from cache",
                        file_id=file_id,
                        info=info
                    )
        
        # Initialize progress for new download
        download_progress[file_id] = {'status': 'starting', 'percentage': 0}
        
        # Start download in background
        background_tasks.add_task(download_video_task, str(download_req.url), file_id)
        
        # Return immediately with file_id so frontend can start monitoring
        return DownloadResponse(
            status="success",
            message="Download started",
            file_id=file_id,
            info=None  # Will be populated once download starts
        )
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Download failed: {str(e)}")

async def download_video_task(url: str, file_id: str):
    """Background task to download video"""
    try:
        video_file, video_info = await download_video(url, file_id)
        download_progress[file_id] = {
            'status': 'completed', 
            'percentage': 100,
            'info': {
                'title': video_info.title,
                'duration': video_info.duration,
                'thumbnail': video_info.thumbnail,
                'file_size': video_info.file_size
            }
        }
    except Exception as e:
        download_progress[file_id] = {
            'status': 'error',
            'percentage': 0,
            'error': str(e)
        }

@app.get("/api/progress/{file_id}")
async def get_download_progress(file_id: str):
    """Get download progress for a file ID"""
    safe_id = validate_file_id(file_id)
    if safe_id not in download_progress:
        raise HTTPException(status_code=404, detail="Download not found")
    
    return download_progress[safe_id]

@app.get("/api/result/{file_id}")
async def get_download_result(file_id: str):
    """Get download result including video info"""
    safe_id = validate_file_id(file_id)
    if safe_id not in download_progress:
        raise HTTPException(status_code=404, detail="Download not found")
    
    progress = download_progress[safe_id]
    
    if progress['status'] == 'completed' and 'info' in progress:
        return DownloadResponse(
            status="success",
            message="Video downloaded successfully", 
            file_id=file_id,
            info=VideoInfo.from_info(progress['info'])
        )
    elif progress['status'] == 'error':
        raise HTTPException(status_code=400, detail=progress.get('error', 'Download failed'))
    else:
        raise HTTPException(status_code=202, detail="Download still in progress")

@app.get("/api/file/{file_id}")
async def serve_video(file_id: str):
    """Serve downloaded video file"""
    safe_id = validate_file_id(file_id)
    cache_subdir = CACHE_DIR / safe_id
    
    if not cache_subdir.exists():
        raise HTTPException(status_code=404, detail="File not found")
    
    video_files = [f for f in cache_subdir.glob('*') 
                   if f.suffix in ['.mp4', '.webm', '.mkv', '.avi', '.mov']]
    
    if not video_files:
        raise HTTPException(status_code=404, detail="Video file not found")
    
    video_file = video_files[0]
    
    return FileResponse(
        path=video_file,
        filename=video_file.name,
        media_type='video/mp4'
    )

@app.get("/api/thumbnail/{file_id}")
async def serve_thumbnail(file_id: str):
    """Serve video thumbnail if available"""
    safe_id = validate_file_id(file_id)
    cache_subdir = CACHE_DIR / safe_id
    metadata_file = cache_subdir / 'metadata.json'
    
    if not metadata_file.exists():
        raise HTTPException(status_code=404, detail="Metadata not found")
    
    with open(metadata_file, 'r') as f:
        metadata = json.load(f)
    
    thumbnail_url = metadata.get('thumbnail')
    if not thumbnail_url:
        raise HTTPException(status_code=404, detail="Thumbnail not available")
    
    return {"thumbnail_url": thumbnail_url}

@app.delete("/api/file/{file_id}")
async def delete_video(file_id: str):
    """Delete cached video file"""
    safe_id = validate_file_id(file_id)
    cache_subdir = CACHE_DIR / safe_id
    
    if not cache_subdir.exists():
        raise HTTPException(status_code=404, detail="File not found")
    
    # Remove all files in the directory
    for file_path in cache_subdir.iterdir():
        file_path.unlink()
    
    cache_subdir.rmdir()
    
    return {"message": "File deleted successfully"}

@app.post("/api/batch-download")
@limiter.limit("3/minute")
async def batch_download_endpoint(request: Request, batch_req: BatchDownloadRequest, background_tasks: BackgroundTasks):
    """Start downloading multiple videos; returns a batch_id to track progress"""
    raw_urls = batch_req.urls
    if not raw_urls:
        raise HTTPException(status_code=400, detail="At least one URL is required")
    if len(raw_urls) > 20:
        raise HTTPException(status_code=400, detail="Maximum 20 URLs allowed at once")

    # Coerce to strings and validate each URL
    urls: list[str] = []
    for raw in raw_urls:
        url = str(raw).strip()
        if not url:
            continue
        if not validate_url(url):
            raise HTTPException(status_code=400, detail=f"Invalid or restricted URL: {url}")
        urls.append(url)

    if not urls:
        raise HTTPException(status_code=400, detail="No valid URLs provided")

    batch_id = str(uuid.uuid4())
    batch_progress[batch_id] = {
        'status': 'starting',
        'total': len(urls),
        'completed': 0,
        'failed': 0,
        'zip_ready': False,
        'videos': [
            {
                'url': url,
                'file_id': get_file_hash(url),
                'status': 'pending',
                'percentage': 0,
                'title': None,
                'error': None,
            }
            for url in urls
        ]
    }

    background_tasks.add_task(batch_download_task, urls, batch_id)
    return {'status': 'success', 'batch_id': batch_id, 'total': len(urls)}


async def batch_download_task(urls: list[str], batch_id: str):
    """Background task: download each video sequentially, then pack into a zip"""
    cache_batch_dir = CACHE_DIR / f"batch_{batch_id}"
    cache_batch_dir.mkdir(exist_ok=True)

    batch_progress[batch_id]['status'] = 'downloading'

    for i, url in enumerate(urls):
        file_id = get_file_hash(url)
        videos_list = batch_progress[batch_id]['videos']
        videos_list[i]['status'] = 'downloading'

        try:
            # Check cache first
            cache_subdir = CACHE_DIR / file_id
            if cache_subdir.exists():
                video_files = [f for f in cache_subdir.glob('*')
                               if f.suffix.lower() in ['.mp4', '.webm', '.mkv', '.avi', '.mov', '.m4v']]
                if video_files:
                    title = None
                    metadata_file = cache_subdir / 'metadata.json'
                    if metadata_file.exists():
                        with open(metadata_file) as mf:
                            title = json.load(mf).get('title')
                    videos_list[i].update({
                        'status': 'completed',
                        'percentage': 100,
                        'title': title,
                        'file_id': file_id,
                    })
                    batch_progress[batch_id]['completed'] += 1
                    continue

            # Download with both the standard and batch progress hooks
            batch_hook = BatchProgressHook(batch_id, i)
            video_file, video_info = await download_video(url, file_id, extra_hook=batch_hook)

            videos_list[i].update({
                'status': 'completed',
                'percentage': 100,
                'title': video_info.title,
                'file_id': file_id,
            })
            batch_progress[batch_id]['completed'] += 1

        except Exception as e:
            videos_list[i].update({
                'status': 'error',
                'error': str(e),
            })
            batch_progress[batch_id]['failed'] += 1

    # Pack all successfully downloaded videos into a zip
    try:
        zip_path = cache_batch_dir / 'videos.zip'
        seen_names: set[str] = set()
        with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
            for video_entry in batch_progress[batch_id]['videos']:
                if video_entry.get('status') != 'completed':
                    continue
                fid = video_entry.get('file_id', '')
                if not fid:
                    continue
                video_subdir = CACHE_DIR / fid
                if not video_subdir.exists():
                    continue
                video_files = [f for f in video_subdir.glob('*')
                               if f.suffix.lower() in ['.mp4', '.webm', '.mkv', '.avi', '.mov', '.m4v']]
                if not video_files:
                    continue
                safe_name = sanitize_filename(video_files[0].name)
                # Deduplicate names inside the archive
                base_name = safe_name
                counter = 1
                while safe_name in seen_names:
                    stem = Path(base_name).stem
                    suffix = Path(base_name).suffix
                    safe_name = f"{stem}_{counter}{suffix}"
                    counter += 1
                seen_names.add(safe_name)
                zf.write(video_files[0], safe_name)

        batch_progress[batch_id]['status'] = 'completed'
        batch_progress[batch_id]['zip_ready'] = True
    except Exception as e:
        batch_progress[batch_id]['status'] = 'error'
        batch_progress[batch_id]['error'] = f"Failed to create zip: {str(e)}"


@app.get("/api/batch-progress/{batch_id}")
async def get_batch_progress(batch_id: str):
    """Get batch download progress"""
    safe_id = validate_batch_id(batch_id)
    if safe_id not in batch_progress:
        raise HTTPException(status_code=404, detail="Batch download not found")
    return batch_progress[safe_id]


@app.get("/api/batch-file/{batch_id}")
async def serve_batch_zip(batch_id: str):
    """Serve the completed batch zip file"""
    safe_id = validate_batch_id(batch_id)
    if safe_id not in batch_progress:
        raise HTTPException(status_code=404, detail="Batch download not found")
    if not batch_progress[safe_id].get('zip_ready'):
        raise HTTPException(status_code=202, detail="Zip file not ready yet")
    zip_path = CACHE_DIR / f"batch_{safe_id}" / 'videos.zip'
    if not zip_path.exists():
        raise HTTPException(status_code=404, detail="Zip file not found")
    return FileResponse(path=zip_path, filename='videos.zip', media_type='application/zip')


# Catch-all route for Vue.js routing (must be last)
@app.get("/{full_path:path}")
async def serve_spa(full_path: str):
    """Serve SPA for any unmatched routes (Vue.js routing)"""
    # Skip API routes and static assets
    if (full_path.startswith("api/") or 
        full_path.startswith("docs") or 
        full_path.startswith("openapi.json") or
        full_path.startswith("health")):
        raise HTTPException(status_code=404, detail="Not found")
    
    if STATIC_DIR.exists():
        return FileResponse(STATIC_DIR / "index.html")
    raise HTTPException(status_code=404, detail="Frontend not available")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)