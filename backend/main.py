#!/usr/bin/env python3

import os
import asyncio
import hashlib
import json
import logging
import re
import uuid
import zipfile
import ipaddress
from pathlib import Path
from typing import Optional, Dict, Any
from datetime import datetime
from urllib.parse import urlparse

import yt_dlp
from fastapi import FastAPI, HTTPException, Request, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, HttpUrl
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

if os.getenv("DOCKER_ENV") == "true":
    CACHE_DIR = Path("/app/cache")
    STATIC_DIR = Path("/app/static")
else:
    CACHE_DIR = Path("../cache")
    STATIC_DIR = Path("../frontend/dist")

MAX_CACHE_SIZE = 5 * 1024 * 1024 * 1024  # 5GB
MAX_FILE_SIZE = 1024 * 1024 * 1024  # 1GB
MAX_REQUEST_BODY = 10 * 1024 * 1024  # 10MB
DOWNLOADS_PER_MINUTE = 5
DOWNLOADS_PER_HOUR = 30

CACHE_DIR.mkdir(exist_ok=True)

limiter = Limiter(key_func=get_remote_address)
app = FastAPI(title="Video Downloader API", version="1.0.0")
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

ALLOWED_ORIGINS = os.getenv("ALLOWED_ORIGINS", "").split(",") if os.getenv("ALLOWED_ORIGINS") else []
if not ALLOWED_ORIGINS:
    ALLOWED_ORIGINS = ["*"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["*"],
)

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    (STATIC_DIR / "js").mkdir(exist_ok=True)
    (STATIC_DIR / "css").mkdir(exist_ok=True)
    app.mount("/js", StaticFiles(directory=STATIC_DIR / "js"), name="js")
    app.mount("/css", StaticFiles(directory=STATIC_DIR / "css"), name="css")
    favicon_path = STATIC_DIR / "favicon.ico"
    if favicon_path.exists():
        @app.get("/favicon.ico")
        async def favicon():
            return FileResponse(favicon_path)

download_progress: Dict[str, Dict] = {}
batch_progress: Dict[str, Dict] = {}

SECURITY_HEADERS = {
    "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff",
    "X-XSS-Protection": "1; mode=block",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Content-Security-Policy": "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' https: data:; media-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'",
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
}


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    response = await call_next(request)
    for header, value in SECURITY_HEADERS.items():
        response.headers[header] = value
    return response


@app.middleware("http")
async def body_size_limit_middleware(request: Request, call_next):
    if request.method in ("POST", "PUT", "PATCH"):
        content_length = request.headers.get("content-length")
        if content_length and int(content_length) > MAX_REQUEST_BODY:
            return JSONResponse(
                status_code=413,
                content={"detail": "Request body too large"}
            )
    return await call_next(request)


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
        duration = info.get('duration')
        if duration is not None:
            duration = int(float(duration))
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
    total_size = 0
    for file_path in CACHE_DIR.rglob('*'):
        if file_path.is_file():
            total_size += file_path.stat().st_size
    return total_size


def cleanup_cache():
    while get_cache_size() > MAX_CACHE_SIZE:
        files = [(f, f.stat().st_mtime) for f in CACHE_DIR.rglob('*') if f.is_file()]
        if not files:
            break
        oldest_file = min(files, key=lambda x: x[1])[0]
        oldest_file.unlink()
        metadata_file = oldest_file.with_suffix('.json')
        if metadata_file.exists():
            metadata_file.unlink()


def get_file_hash(url: str) -> str:
    return hashlib.md5(url.encode()).hexdigest()


def detect_platform(url: str) -> Optional[str]:
    hostname = urlparse(str(url)).hostname or ""
    hostname = hostname.lower().lstrip("www.")
    platform_map = {
        'instagram.com': 'instagram',
        'instagr.am': 'instagram',
        'tiktok.com': 'tiktok',
        'vm.tiktok.com': 'tiktok',
        'twitter.com': 'twitter',
        'x.com': 'twitter',
        'xvd.com': 'twitter',
        'reddit.com': 'reddit',
        'redd.it': 'reddit',
        'v.redd.it': 'reddit',
        'facebook.com': 'facebook',
        'fb.watch': 'facebook',
        'youtube.com': 'youtube',
        'youtu.be': 'youtube',
        'twitch.tv': 'twitch',
        'vimeo.com': 'vimeo',
        'dailymotion.com': 'dailymotion',
        'tumblr.com': 'tumblr',
        'twitchclip.com': 'twitch',
        'clips.twitch.tv': 'twitch',
    }
    for domain, platform in platform_map.items():
        if hostname == domain or hostname.endswith('.' + domain):
            return platform
    return None


def get_ydl_opts(file_path: Path, url: str = None) -> Dict[str, Any]:
    platform = detect_platform(url) if url else None

    if platform == 'instagram':
        format_str = (
            'best[ext=mp4]/best[height<=1080]/best'
        )
        extractor_args = {}
    elif platform == 'tiktok':
        format_str = (
            'bestvideo[vcodec^=avc][height<=1080]+bestaudio/best[ext=mp4][height<=1080]/best'
        )
        extractor_args = {}
    elif platform == 'twitter':
        format_str = (
            'bestvideo[vcodec^=avc][height<=1080]+bestaudio/best[ext=mp4]/best'
        )
        extractor_args = {}
    elif platform == 'facebook':
        format_str = (
            'bestvideo[vcodec^=avc][height<=1080]+bestaudio/best[ext=mp4][height<=1080]/best'
        )
        extractor_args = {}
    elif platform == 'reddit':
        format_str = (
            'bestvideo[vcodec^=avc][height<=1080]+bestaudio/best[ext=mp4][height<=1080]/best[height<=1080]/best'
        )
        extractor_args = {}
    elif platform == 'youtube':
        format_str = (
            'bestvideo[vcodec^=avc][height<=1080]+bestaudio/best[vcodec^=avc][height<=1080]'
            '/bestvideo[height<=1080]+bestaudio/best[height<=1080]/best'
        )
        extractor_args = {
            'youtube': {
                'skip': ['hls']
            }
        }
    else:
        format_str = (
            'bestvideo[vcodec^=avc][height<=1080]+bestaudio/best[ext=mp4][height<=1080]'
            '/bestvideo[height<=1080]+bestaudio/best[height<=1080]'
            '/best[ext=mp4]/best'
        )
        extractor_args = {}

    opts = {
        'outtmpl': str(file_path / '%(title)s.%(ext)s'),
        'format': format_str,
        'noplaylist': True,
        'extract_audio': False,
        'embed_subs': False,
        'writesubtitles': False,
        'writeautomaticsub': False,
        'ignoreerrors': True,
        'no_warnings': False,
        'quiet': False,
        'max_filesize': MAX_FILE_SIZE,
    }

    if extractor_args:
        opts['extractor_args'] = extractor_args

    if platform == 'instagram':
        opts['http_headers'] = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Referer': 'https://www.instagram.com/',
        }
    elif platform == 'facebook':
        opts['http_headers'] = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Referer': 'https://www.facebook.com/',
        }

    return opts


def validate_url(url: str) -> bool:
    try:
        parsed = urlparse(str(url))
        if parsed.scheme not in ['http', 'https']:
            return False
        if parsed.hostname:
            hostname = parsed.hostname.lower()
            if hostname in ['localhost', '0.0.0.0']:
                return False
            try:
                ip = ipaddress.ip_address(hostname)
                if (ip.is_private or ip.is_loopback or ip.is_link_local or
                        ip.is_reserved or ip.is_unspecified or ip.is_multicast):
                    return False
            except ValueError:
                pass
            # Block metadata endpoints (cloud, local)
            blocked_suffixes = [
                '.metadata.google.internal',
                '.internal',
                '169.254.169.254',
            ]
            for suffix in blocked_suffixes:
                if hostname == suffix or hostname.endswith(suffix):
                    return False
        return True
    except Exception:
        return False


def validate_file_id(file_id: str) -> str:
    if not re.match(r'^[a-f0-9]{32}$', file_id):
        raise HTTPException(status_code=400, detail="Invalid file ID format")
    return file_id


def validate_batch_id(batch_id: str) -> str:
    if not re.match(r'^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$', batch_id):
        raise HTTPException(status_code=400, detail="Invalid batch ID format")
    return batch_id


def sanitize_filename(filename: str) -> str:
    name = Path(filename).name
    name = re.sub(r'[^\w\s\-_\.]', '_', name)
    name = name.lstrip('.')
    name = name[:200]
    return name or 'video'


def sanitize_error_message(error: Exception, context: str = "") -> str:
    error_str = str(error).lower()
    if "403" in error_str or "forbidden" in error_str:
        return "Access denied by the platform. This content may be private or restricted."
    elif "sigi state" in error_str or "unable to extract" in error_str:
        return "Platform extraction failed. Try a different URL or a direct link to the content."
    elif "video unavailable" in error_str or "not available" in error_str:
        return "This video is unavailable or has been removed."
    elif "login" in error_str or "sign in" in error_str or "cookie" in error_str:
        return "This content requires authentication. It cannot be downloaded without a login."
    elif "geo" in error_str or "region" in error_str:
        return "This content is not available in your region."
    elif "private" in error_str:
        return "This content is private and cannot be downloaded."
    elif "__413__" in error_str:
        return "File too large. Maximum download size is 1GB."
    elif "network" in error_str or "timeout" in error_str or "connection" in error_str:
        return "Network error. Please check your connection and try again."
    else:
        logger.error(f"Download error ({context}): {error}")
        return "An error occurred while processing this URL. Please try again with a direct link to the content."


async def extract_video_info(url: str) -> VideoInfo:
    if not validate_url(url):
        raise HTTPException(status_code=400, detail="Invalid or restricted URL")

    ydl_opts = {
        'quiet': True,
        'no_warnings': True,
        'extract_flat': False,
        'format': 'best[ext=mp4]/bestvideo[vcodec^=avc][height<=1080]+bestaudio/best',
    }

    platform = detect_platform(url)
    if platform == 'instagram':
        ydl_opts['http_headers'] = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Referer': 'https://www.instagram.com/',
        }
    elif platform == 'facebook':
        ydl_opts['http_headers'] = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Referer': 'https://www.facebook.com/',
        }

    def _blocking():
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
            if not info:
                raise RuntimeError("Could not extract video information")
            return info

    try:
        info = await asyncio.to_thread(_blocking)
        return VideoInfo.from_info(info)
    except HTTPException:
        raise
    except Exception as e:
        msg = sanitize_error_message(e, "info extraction")
        raise HTTPException(status_code=400, detail=msg)


async def download_video(url: str, file_id: str, extra_hook=None) -> tuple[Path, VideoInfo]:
    if not validate_url(url):
        raise HTTPException(status_code=400, detail="Invalid or restricted URL")

    cache_subdir = CACHE_DIR / file_id
    cache_subdir.mkdir(exist_ok=True)

    ydl_opts = get_ydl_opts(cache_subdir, url)
    hooks = [ProgressHook(file_id)]
    if extra_hook is not None:
        hooks.append(extra_hook)
    ydl_opts['progress_hooks'] = hooks

    download_progress[file_id] = {'status': 'starting', 'percentage': 0}

    def _blocking():
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
            if not info:
                raise RuntimeError("Could not extract video information for download")

            filesize = info.get('filesize')
            if filesize and filesize > MAX_FILE_SIZE:
                raise RuntimeError("__413__File too large (max 1GB)")

            ydl.download([url])
            return info

    try:
        info = await asyncio.to_thread(_blocking)

        video_files = [f for f in cache_subdir.glob('*')
                       if f.suffix.lower() in ['.mp4', '.webm', '.mkv', '.avi', '.mov', '.m4v']]

        if not video_files:
            raise HTTPException(status_code=500, detail="Download completed but no video file found")

        video_file = video_files[0]

        video_info = VideoInfo.from_info({
            **info,
            'filesize': video_file.stat().st_size
        })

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

        download_progress[file_id] = {'status': 'completed', 'percentage': 100}
        return video_file, video_info

    except HTTPException:
        download_progress[file_id] = {'status': 'error', 'error': 'Request failed'}
        raise
    except Exception as e:
        error_msg = sanitize_error_message(e, "download")
        download_progress[file_id] = {'status': 'error', 'error': error_msg}
        if isinstance(e, HTTPException):
            raise
        raise HTTPException(status_code=400, detail=error_msg)


@app.on_event("startup")
async def startup_cleanup():
    cleanup_cache()


@app.get("/")
async def serve_frontend():
    if STATIC_DIR.exists():
        return FileResponse(STATIC_DIR / "index.html")
    return {"message": "Video Downloader API", "version": "3.2", "note": "Frontend not available"}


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
        msg = sanitize_error_message(e, "info")
        raise HTTPException(status_code=500, detail=msg)


@app.post("/api/download", response_model=DownloadResponse)
@limiter.limit(f"{DOWNLOADS_PER_MINUTE}/minute")
@limiter.limit(f"{DOWNLOADS_PER_HOUR}/hour")
async def download_video_endpoint(request: Request, download_req: DownloadRequest, background_tasks: BackgroundTasks):
    try:
        file_id = get_file_hash(str(download_req.url))
        cache_subdir = CACHE_DIR / file_id

        if cache_subdir.exists():
            metadata_file = cache_subdir / 'metadata.json'
            if metadata_file.exists():
                with open(metadata_file, 'r') as f:
                    metadata = json.load(f)

                video_files = [f for f in cache_subdir.glob('*')
                             if f.suffix.lower() in ['.mp4', '.webm', '.mkv', '.avi', '.mov', '.m4v']]

                if video_files:
                    info = VideoInfo.from_info(metadata)
                    return DownloadResponse(
                        status="success",
                        message="Video retrieved from cache",
                        file_id=file_id,
                        info=info
                    )

        download_progress[file_id] = {'status': 'starting', 'percentage': 0}
        background_tasks.add_task(download_video_task, str(download_req.url), file_id)

        return DownloadResponse(
            status="success",
            message="Download started",
            file_id=file_id,
            info=None
        )

    except HTTPException:
        raise
    except Exception as e:
        msg = sanitize_error_message(e, "download")
        raise HTTPException(status_code=500, detail=msg)


async def download_video_task(url: str, file_id: str):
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
        error_msg = sanitize_error_message(e, "background download")
        download_progress[file_id] = {
            'status': 'error',
            'percentage': 0,
            'error': error_msg
        }


@app.get("/api/progress/{file_id}")
async def get_download_progress(file_id: str):
    safe_id = validate_file_id(file_id)
    if safe_id not in download_progress:
        raise HTTPException(status_code=404, detail="Download not found")
    return download_progress[safe_id]


@app.get("/api/result/{file_id}")
async def get_download_result(file_id: str):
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
    safe_id = validate_file_id(file_id)
    cache_subdir = CACHE_DIR / safe_id

    if not cache_subdir.exists():
        raise HTTPException(status_code=404, detail="File not found")

    video_files = [f for f in cache_subdir.glob('*')
                   if f.suffix.lower() in ['.mp4', '.webm', '.mkv', '.avi', '.mov', '.m4v']]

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
    safe_id = validate_file_id(file_id)
    cache_subdir = CACHE_DIR / safe_id

    if not cache_subdir.exists():
        raise HTTPException(status_code=404, detail="File not found")

    for file_path in cache_subdir.iterdir():
        file_path.unlink()

    cache_subdir.rmdir()

    return {"message": "File deleted successfully"}


@app.post("/api/batch-download")
@limiter.limit("3/minute")
async def batch_download_endpoint(request: Request, batch_req: BatchDownloadRequest, background_tasks: BackgroundTasks):
    raw_urls = batch_req.urls
    if not raw_urls:
        raise HTTPException(status_code=400, detail="At least one URL is required")
    if len(raw_urls) > 20:
        raise HTTPException(status_code=400, detail="Maximum 20 URLs allowed at once")

    urls: list[str] = []
    for raw in raw_urls:
        url = str(raw).strip()
        if not url:
            continue
        if not validate_url(url):
            raise HTTPException(status_code=400, detail=f"Invalid or restricted URL provided")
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
    cache_batch_dir = CACHE_DIR / f"batch_{batch_id}"
    cache_batch_dir.mkdir(exist_ok=True)

    batch_progress[batch_id]['status'] = 'downloading'

    for i, url in enumerate(urls):
        file_id = get_file_hash(url)
        videos_list = batch_progress[batch_id]['videos']
        videos_list[i]['status'] = 'downloading'

        try:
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
            error_msg = sanitize_error_message(e, "batch item")
            videos_list[i].update({
                'status': 'error',
                'error': error_msg,
            })
            batch_progress[batch_id]['failed'] += 1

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
        batch_progress[batch_id]['error'] = "Failed to create zip file"


@app.get("/api/batch-progress/{batch_id}")
async def get_batch_progress(batch_id: str):
    safe_id = validate_batch_id(batch_id)
    if safe_id not in batch_progress:
        raise HTTPException(status_code=404, detail="Batch download not found")
    return batch_progress[safe_id]


@app.get("/api/batch-file/{batch_id}")
async def serve_batch_zip(batch_id: str):
    safe_id = validate_batch_id(batch_id)
    if safe_id not in batch_progress:
        raise HTTPException(status_code=404, detail="Batch download not found")
    if not batch_progress[safe_id].get('zip_ready'):
        raise HTTPException(status_code=202, detail="Zip file not ready yet")
    zip_path = CACHE_DIR / f"batch_{safe_id}" / 'videos.zip'
    if not zip_path.exists():
        raise HTTPException(status_code=404, detail="Zip file not found")
    return FileResponse(path=zip_path, filename='videos.zip', media_type='application/zip')


@app.get("/{full_path:path}")
async def serve_spa(full_path: str):
    skip_prefixes = ("api/", "docs", "openapi.json", "health", "static/", "js/", "css/", "favicon.ico")
    if any(full_path.startswith(p) for p in skip_prefixes):
        raise HTTPException(status_code=404, detail="Not found")

    if STATIC_DIR.exists():
        target = STATIC_DIR / full_path
        if target.exists() and target.is_file():
            return FileResponse(target)
        return FileResponse(STATIC_DIR / "index.html")
    raise HTTPException(status_code=404, detail="Frontend not available")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
