<template>
  <div class="min-h-screen bg-gradient-to-br from-blue-50 to-indigo-100 dark:from-gray-900 dark:to-gray-800 transition-colors duration-200">
    <div class="container mx-auto px-4 py-8">
      <!-- Header -->
      <header class="text-center mb-12 relative">
        <button
          @click="toggleDarkMode"
          class="absolute top-0 right-0 btn btn-secondary p-2"
          :title="isDark ? 'Switch to light mode' : 'Switch to dark mode'"
        >
          <SunIcon v-if="isDark" class="w-5 h-5" />
          <MoonIcon v-else class="w-5 h-5" />
        </button>
        <h1 class="text-4xl font-bold text-gray-800 dark:text-gray-100 mb-4">
          <span class="text-blue-600 dark:text-blue-400">Video</span> Downloader
        </h1>
        <p class="text-gray-600 dark:text-gray-400 text-lg">
          Download videos in H.264 at 1080p for free without an account
        </p>
      </header>

      <!-- Main Content -->
      <div class="max-w-2xl mx-auto">

        <!-- Mode Toggle -->
        <div class="card mb-8">
          <div class="flex gap-2">
            <button
              @click="setMode('single')"
              :class="mode === 'single' ? 'btn btn-primary' : 'btn btn-secondary'"
            >Single Video</button>
            <button
              @click="setMode('batch')"
              :class="mode === 'batch' ? 'btn btn-primary' : 'btn btn-secondary'"
            >Batch Download</button>
          </div>
        </div>

        <!-- ===== SINGLE MODE ===== -->
        <!-- URL Input Card -->
        <div v-if="mode === 'single'" class="card mb-8">
          <h2 class="text-2xl font-semibold text-gray-800 dark:text-gray-100 mb-6">
            Enter Video URL
          </h2>
          
          <div class="space-y-4">
            <div>
              <input
                v-model="videoUrl"
                type="url"
                placeholder="Paste your video URL here"
                class="input"
                :disabled="loading || downloading"
                required
              />
            </div>
            
            <div>
              <button
                type="button"
                @click="getVideoInfo"
                :disabled="!videoUrl || loading || downloading"
                class="btn btn-primary flex items-center gap-2"
              >
                <InformationCircleIcon class="w-5 h-5" v-if="!loading" />
                <div class="w-5 h-5 border-2 border-white border-t-transparent rounded-full animate-spin" v-else></div>
                {{ loading ? 'Loading...' : 'Get Video Info' }}
              </button>
            </div>
          </div>
        </div>

        <!-- Video Info Card -->
        <div v-if="mode === 'single' && videoInfo" class="card mb-8">
          <h3 class="text-xl font-semibold text-gray-800 dark:text-gray-100 mb-4">Video Information</h3>
          
          <div class="space-y-4">
            <div>
              <h4 class="font-medium text-gray-700 dark:text-gray-300 mb-2">Title</h4>
              <p class="text-gray-600 dark:text-gray-400">{{ videoInfo.title }}</p>
            </div>
            
            <div v-if="videoInfo.duration" class="grid grid-cols-2 gap-4">
              <div>
                <h4 class="font-medium text-gray-700 dark:text-gray-300 mb-2">Duration</h4>
                <p class="text-gray-600 dark:text-gray-400">{{ formatDuration(videoInfo.duration) }}</p>
              </div>
              
              <div v-if="videoInfo.file_size">
                <h4 class="font-medium text-gray-700 dark:text-gray-300 mb-2">File Size</h4>
                <p class="text-gray-600 dark:text-gray-400">{{ formatFileSize(videoInfo.file_size) }}</p>
              </div>
            </div>

            <div v-if="videoInfo.thumbnail" class="mt-4">
              <h4 class="font-medium text-gray-700 dark:text-gray-300 mb-2">Preview</h4>
              <img 
                :src="videoInfo.thumbnail" 
                :alt="videoInfo.title"
                class="max-w-xs rounded-lg shadow-md"
                @error="$event.target.style.display = 'none'"
              />
            </div>

            <!-- Download Button -->
            <div class="mt-6 pt-4 border-t border-gray-200 dark:border-gray-700">
              <button
                @click="handleSubmit"
                :disabled="downloading || loading"
                class="btn btn-primary flex items-center gap-2"
              >
                <ArrowDownTrayIcon class="w-5 h-5" v-if="!downloading && !loading" />
                <div class="w-5 h-5 border-2 border-white border-t-transparent rounded-full animate-spin" v-else></div>
                {{ getButtonText() }}
              </button>
            </div>
          </div>
        </div>

        <!-- Download Progress Card -->
        <div v-if="mode === 'single' && downloading && downloadProgress" class="card mb-8">
          <h3 class="text-xl font-semibold text-gray-800 dark:text-gray-100 mb-4">Download Progress</h3>
          
          <!-- Progress Bar -->
          <div class="mb-4">
            <div class="flex justify-between text-sm text-gray-600 dark:text-gray-400 mb-2">
              <span>{{ downloadProgress.status === 'downloading' ? 'Downloading...' : 'Processing...' }}</span>
              <span>{{ Math.round(downloadProgress.percentage || 0) }}%</span>
            </div>
            <div class="w-full bg-gray-200 dark:bg-gray-700 rounded-full h-3">
              <div 
                class="bg-blue-600 h-3 rounded-full transition-all duration-300" 
                :style="{ width: (downloadProgress.percentage || 0) + '%' }"
              ></div>
            </div>
          </div>

          <!-- Progress Details -->
          <div v-if="downloadProgress.status === 'downloading'" class="grid grid-cols-2 gap-4 text-sm text-gray-600 dark:text-gray-400">
            <div>
              <span class="font-medium">Speed:</span>
              {{ formatSpeed(downloadProgress.speed) }}
            </div>
            <div>
              <span class="font-medium">ETA:</span>
              {{ formatETA(downloadProgress.eta) }}
            </div>
          </div>
        </div>

        <!-- Download Success Card -->
        <div v-if="mode === 'single' && downloadResult && downloadResult.status === 'success'" class="card mb-8 border-l-4 border-green-500">
          <div class="flex items-start gap-4">
            <CheckCircleIcon class="w-8 h-8 text-green-500 mt-1" />
            <div class="flex-1">
              <h3 class="text-xl font-semibold text-gray-800 dark:text-gray-100 mb-2">
                Download Complete!
              </h3>
              <p class="text-gray-600 dark:text-gray-400 mb-4">{{ downloadResult.message }}</p>
              
              <div class="flex gap-4">
                <a
                  :href="`${apiBaseUrl}/api/file/${downloadResult.file_id}`"
                  download
                  class="btn btn-primary flex items-center gap-2"
                >
                  <ArrowDownTrayIcon class="w-5 h-5" />
                  Download File
                </a>
                
                <button
                  @click="downloadAnother"
                  class="btn btn-secondary"
                >
                  Download Another
                </button>
              </div>
            </div>
          </div>
        </div>

        <!-- ===== BATCH MODE ===== -->
        <!-- Batch URL Input Card -->
        <div v-if="mode === 'batch'" class="card mb-8">
          <div class="flex items-start justify-between mb-2">
            <h2 class="text-2xl font-semibold text-gray-800 dark:text-gray-100">Batch Download</h2>
            <button
              @click="toggleBatchEntryMode"
              :disabled="batchLoading"
              class="btn btn-secondary text-sm"
            >{{ batchEntryMode === 'fields' ? 'Switch to Text Mode' : 'Switch to Fields Mode' }}</button>
          </div>
          <p class="text-gray-500 dark:text-gray-400 text-sm mb-6">Enter up to 20 video URLs from any platform. They will be packed into a ZIP file.</p>

          <!-- Fields entry mode: one input per URL -->
          <div v-if="batchEntryMode === 'fields'" class="space-y-2">
            <div
              v-for="(url, idx) in batchUrls"
              :key="idx"
              class="flex gap-2"
            >
              <input
                v-model="batchUrls[idx]"
                type="url"
                :placeholder="`Video URL ${idx + 1}`"
                class="input flex-1"
                :disabled="batchLoading"
              />
              <button
                @click="removeBatchUrl(idx)"
                :disabled="batchLoading"
                class="btn btn-secondary px-3 flex-shrink-0"
                title="Remove"
              >&#10005;</button>
            </div>
            <div class="flex items-center gap-4 mt-4">
              <button
                @click="addBatchUrl"
                :disabled="batchLoading || batchUrls.length >= 20"
                class="btn btn-secondary text-sm"
              >+ Add URL</button>
              <span class="text-sm text-gray-500 dark:text-gray-400">{{ batchUrls.filter(u => u.trim()).length }} / 20 URLs</span>
            </div>
          </div>

          <!-- Text entry mode: textarea, one URL per line -->
          <div v-else>
            <textarea
              v-model="batchUrlsText"
              :disabled="batchLoading"
              placeholder="Paste one video URL per line (max 20)"
              class="input w-full font-mono text-sm"
              rows="8"
            ></textarea>
            <p class="text-sm mt-2" :class="batchTextUrlCount > 20 ? 'text-red-500' : 'text-gray-500 dark:text-gray-400'">
              {{ batchTextUrlCount }} / 20 URLs{{ batchTextUrlCount > 20 ? ' - exceeds limit, only first 20 will be used' : '' }}
            </p>
          </div>

          <div class="mt-6 pt-4 border-t border-gray-200 dark:border-gray-700">
            <button
              @click="startBatchDownload"
              :disabled="batchLoading || batchEffectiveUrlCount === 0"
              class="btn btn-primary flex items-center gap-2"
            >
              <ArrowDownTrayIcon class="w-5 h-5" v-if="!batchLoading" />
              <div class="w-5 h-5 border-2 border-white border-t-transparent rounded-full animate-spin" v-else></div>
              {{ batchLoading ? 'Starting download...' : 'Download All' }}
            </button>
          </div>
        </div>

        <!-- Batch Progress Card -->
        <div v-if="mode === 'batch' && batchData" class="card mb-8">
          <h3 class="text-xl font-semibold text-gray-800 dark:text-gray-100 mb-1">Batch Download Progress</h3>
          <p class="text-sm text-gray-500 dark:text-gray-400 mb-4">
            {{ batchData.completed }} completed
            <span v-if="batchData.failed > 0" class="text-red-500">, {{ batchData.failed }} failed</span>
            / {{ batchData.total }} total
          </p>

          <!-- Overall progress bar -->
          <div class="mb-6">
            <div class="flex justify-between text-sm text-gray-600 dark:text-gray-400 mb-1">
              <span>{{ batchData.status === 'completed' ? 'All done' : 'Downloading...' }}</span>
              <span>{{ batchOverallPercent }}%</span>
            </div>
            <div class="w-full bg-gray-200 dark:bg-gray-700 rounded-full h-3">
              <div
                class="bg-blue-600 h-3 rounded-full transition-all duration-300"
                :style="{ width: batchOverallPercent + '%' }"
              ></div>
            </div>
          </div>

          <!-- Per-video status list -->
          <div class="space-y-2">
            <div
              v-for="(video, idx) in batchData.videos"
              :key="idx"
              class="p-3 bg-gray-50 dark:bg-gray-700/50 rounded-lg flex items-start gap-3"
            >
              <!-- Status icon -->
              <CheckCircleIcon v-if="video.status === 'completed'" class="w-5 h-5 text-green-500 mt-0.5 flex-shrink-0" />
              <ExclamationTriangleIcon v-else-if="video.status === 'error'" class="w-5 h-5 text-red-500 mt-0.5 flex-shrink-0" />
              <div v-else-if="video.status === 'downloading'" class="w-5 h-5 border-2 border-blue-500 border-t-transparent rounded-full animate-spin mt-0.5 flex-shrink-0"></div>
              <div v-else class="w-5 h-5 rounded-full border-2 border-gray-300 dark:border-gray-500 mt-0.5 flex-shrink-0"></div>

              <div class="flex-1 min-w-0">
                <p class="text-sm font-medium text-gray-700 dark:text-gray-300 truncate">
                  {{ video.title || truncateUrl(video.url) }}
                </p>
                <!-- Error -->
                <p v-if="video.status === 'error'" class="text-xs text-red-500 mt-0.5">{{ video.error }}</p>
                <!-- Download progress bar -->
                <div v-else-if="video.status === 'downloading'" class="mt-1">
                  <div class="w-full bg-gray-200 dark:bg-gray-600 rounded-full h-1.5">
                    <div
                      class="bg-blue-500 h-1.5 rounded-full transition-all duration-300"
                      :style="{ width: (video.percentage || 0) + '%' }"
                    ></div>
                  </div>
                  <span class="text-xs text-gray-500 dark:text-gray-400">{{ Math.round(video.percentage || 0) }}%</span>
                </div>
                <p v-else-if="video.status === 'completed'" class="text-xs text-green-600 dark:text-green-400 mt-0.5">Complete</p>
                <p v-else class="text-xs text-gray-400 dark:text-gray-500 mt-0.5">Pending</p>
              </div>
            </div>
          </div>

          <!-- Download ZIP / Reset -->
          <div v-if="batchData.zip_ready" class="mt-6 pt-4 border-t border-gray-200 dark:border-gray-700">
            <div class="flex flex-wrap gap-3">
              <a
                :href="`${apiBaseUrl}/api/batch-file/${batchId}`"
                download
                class="btn btn-primary flex items-center gap-2"
              >
                <ArrowDownTrayIcon class="w-5 h-5" />
                Download ZIP
              </a>
              <button @click="resetBatch" class="btn btn-secondary">Reset Download List</button>
            </div>
            <p v-if="batchData.failed > 0" class="text-sm text-amber-600 dark:text-amber-400 mt-3">
              Note: {{ batchData.failed }} video(s) failed and were not included in the ZIP.
            </p>
          </div>
        </div>

        <!-- Error Message (both modes) -->
        <div v-if="error" class="card mb-8 border-l-4 border-red-500">
          <div class="flex items-start gap-4">
            <ExclamationTriangleIcon class="w-8 h-8 text-red-500 mt-1" />
            <div>
              <h3 class="text-xl font-semibold text-gray-800 dark:text-gray-100 mb-2">Error</h3>
              <p class="text-gray-600 dark:text-gray-400">{{ error }}</p>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script>
import axios from 'axios'
import {
  ArrowDownTrayIcon,
  CheckCircleIcon,
  ExclamationTriangleIcon,
  InformationCircleIcon,
  SunIcon,
  MoonIcon
} from '@heroicons/vue/24/outline'

function getCookie(name) {
  var match = document.cookie.match(new RegExp('(^| )' + name + '=([^;]+)'));
  return match ? match[2] : null;
}

function setCookie(name, value, days) {
  var expires = '';
  if (days) {
    var date = new Date();
    date.setTime(date.getTime() + days * 24 * 60 * 60 * 1000);
    expires = '; expires=' + date.toUTCString();
  }
  document.cookie = name + '=' + value + expires + '; path=/; SameSite=Lax';
}

export default {
  name: 'Home',
  components: {
    ArrowDownTrayIcon,
    CheckCircleIcon,
    ExclamationTriangleIcon,
    InformationCircleIcon,
    SunIcon,
    MoonIcon
  },
  data() {
    return {
      isDark: false,
      mode: 'single',
      videoUrl: '',
      loading: false,
      downloading: false,
      videoInfo: null,
      downloadResult: null,
      downloadProgress: null,
      error: null,
      apiBaseUrl: process.env.VUE_APP_API_URL || '',
      progressInterval: null,
      batchUrls: [''],
      batchUrlsText: '',
      batchEntryMode: 'fields',
      batchLoading: false,
      batchId: null,
      batchData: null,
      batchInterval: null,
    }
  },
  created() {
    var cookie = getCookie('theme');
    if (cookie) {
      this.isDark = cookie === 'dark';
    } else {
      this.isDark = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
    }
    document.documentElement.classList.toggle('dark', this.isDark);
  },
  computed: {
    batchOverallPercent() {
      if (!this.batchData) return 0
      const { total, completed, failed } = this.batchData
      if (!total) return 0
      return Math.min(100, Math.round(((completed + failed) / total) * 100))
    },
    batchTextUrlCount() {
      return this.batchUrlsText.split('\n').map(l => l.trim()).filter(l => l !== '').length
    },
    batchEffectiveUrlCount() {
      if (this.batchEntryMode === 'fields') {
        return this.batchUrls.filter(u => u.trim()).length
      }
      return Math.min(this.batchTextUrlCount, 20)
    }
  },
  methods: {
    toggleDarkMode() {
      this.isDark = !this.isDark;
      document.documentElement.classList.toggle('dark', this.isDark);
      setCookie('theme', this.isDark ? 'dark' : 'light', 365);
    },

    setMode(mode) {
      this.mode = mode
      this.error = null
    },

    async getVideoInfo() {
      if (!this.videoUrl) return

      this.loading = true
      this.error = null
      this.videoInfo = null
      this.downloadProgress = null
      this.downloadResult = null
      this.downloading = false
      if (this.progressInterval) {
        clearInterval(this.progressInterval)
        this.progressInterval = null
      }

      try {
        const response = await axios.post(`${this.apiBaseUrl}/api/info`, {
          url: this.videoUrl
        })

        if (response.data.status === 'success' && response.data.info) {
          this.videoInfo = response.data.info
        } else {
          this.error = response.data.message || 'Failed to get video information'
        }
      } catch (err) {
        this.error = this.getErrorMessage(err)
      } finally {
        this.loading = false
      }
    },

    async handleSubmit() {
      if (!this.videoUrl) return

      this.loading = true
      this.downloading = false
      this.error = null
      this.downloadResult = null
      this.downloadProgress = null

      try {
        const response = await axios.post(`${this.apiBaseUrl}/api/download`, {
          url: this.videoUrl
        })

        if (response.data.status === 'success') {
          if (response.data.message === 'Video retrieved from cache') {
            this.downloadResult = response.data
            this.videoInfo = response.data.info
          } else {
            this.downloading = true
            this.downloadProgress = { status: 'starting', percentage: 0 }
            this.startProgressMonitoring(response.data.file_id)
          }
        } else {
          this.error = response.data.message || 'Download failed'
        }
      } catch (err) {
        this.error = this.getErrorMessage(err)
      } finally {
        this.loading = false
      }
    },

    startProgressMonitoring(fileId) {
      this.progressInterval = setInterval(async () => {
        try {
          const response = await axios.get(`${this.apiBaseUrl}/api/progress/${fileId}`)
          this.downloadProgress = response.data

          if (response.data.status === 'completed' || response.data.status === 'finished') {
            try {
              const resultResponse = await axios.get(`${this.apiBaseUrl}/api/result/${fileId}`)
              this.downloadResult = resultResponse.data
              this.videoInfo = resultResponse.data.info
            } catch (resultErr) {
              this.downloadResult = { status: 'success', message: 'Download completed', file_id: fileId }
            }
            this.downloading = false
            clearInterval(this.progressInterval)
            this.downloadProgress = { status: 'completed', percentage: 100 }
          } else if (response.data.status === 'error') {
            this.downloading = false
            clearInterval(this.progressInterval)
            this.error = response.data.error || 'Download failed'
          }
        } catch (err) {
          clearInterval(this.progressInterval)
          this.downloading = false
          this.error = 'Progress monitoring failed'
        }
      }, 1000)
    },

    downloadAnother() {
      this.videoUrl = ''
      this.videoInfo = null
      this.downloadResult = null
      this.downloadProgress = null
      this.error = null
      this.downloading = false
      if (this.progressInterval) {
        clearInterval(this.progressInterval)
      }
    },

    getButtonText() {
      if (this.downloading) return 'Downloading...'
      if (this.loading) return 'Processing...'
      return 'Download'
    },

    toggleBatchEntryMode() {
      if (this.batchEntryMode === 'fields') {
        const existing = this.batchUrls.filter(u => u.trim()).join('\n')
        if (existing) this.batchUrlsText = existing
        this.batchEntryMode = 'text'
      } else {
        const lines = this.batchUrlsText.split('\n').map(l => l.trim()).filter(l => l !== '').slice(0, 20)
        this.batchUrls = lines.length ? lines : ['']
        this.batchEntryMode = 'fields'
      }
    },

    addBatchUrl() {
      if (this.batchUrls.length < 20) {
        this.batchUrls.push('')
      }
    },

    removeBatchUrl(idx) {
      if (this.batchUrls.length > 1) {
        this.batchUrls.splice(idx, 1)
      } else {
        this.batchUrls = ['']
      }
    },

    async startBatchDownload() {
      let validUrls
      if (this.batchEntryMode === 'fields') {
        validUrls = this.batchUrls.map(u => u.trim()).filter(u => u !== '')
      } else {
        validUrls = this.batchUrlsText.split('\n').map(l => l.trim()).filter(l => l !== '').slice(0, 20)
      }
      if (validUrls.length === 0) return

      this.batchLoading = true
      this.batchData = null
      this.batchId = null
      this.error = null

      try {
        const response = await axios.post(`${this.apiBaseUrl}/api/batch-download`, {
          urls: validUrls
        })
        if (response.data.status === 'success') {
          this.batchId = response.data.batch_id
          this.startBatchMonitoring(this.batchId)
        }
      } catch (err) {
        this.error = this.getErrorMessage(err)
      } finally {
        this.batchLoading = false
      }
    },

    startBatchMonitoring(batchId) {
      this.batchInterval = setInterval(async () => {
        if (this.batchId !== batchId) return
        try {
          const response = await axios.get(`${this.apiBaseUrl}/api/batch-progress/${batchId}`)
          if (this.batchId !== batchId) return
          this.batchData = response.data
          if (response.data.status === 'completed' || response.data.status === 'error') {
            clearInterval(this.batchInterval)
            this.batchInterval = null
          }
        } catch (err) {
          if (this.batchId !== batchId) return
          clearInterval(this.batchInterval)
          this.batchInterval = null
          this.error = 'Batch progress monitoring failed'
        }
      }, 1000)
    },

    resetBatch() {
      this.batchUrls = ['']
      this.batchUrlsText = ''
      this.batchId = null
      this.batchData = null
      this.batchLoading = false
      this.error = null
      if (this.batchInterval) {
        clearInterval(this.batchInterval)
        this.batchInterval = null
      }
    },

    truncateUrl(url) {
      if (!url) return 'Unknown URL'
      try {
        const u = new URL(url)
        const path = u.pathname.length > 20 ? u.pathname.substring(0, 20) + '...' : u.pathname
        return u.hostname + path
      } catch {
        return url.length > 50 ? url.substring(0, 47) + '...' : url
      }
    },

    getErrorMessage(err) {
      if (err.response?.data?.detail) {
        return err.response.data.detail
      }
      if (err.response?.status === 429) {
        return 'Rate limit exceeded. Please wait before trying again.'
      }
      return err.message || 'An unexpected error occurred'
    },

    formatDuration(seconds) {
      const hours = Math.floor(seconds / 3600)
      const minutes = Math.floor((seconds % 3600) / 60)
      const secs = seconds % 60

      if (hours > 0) {
        return `${hours}:${minutes.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`
      }
      return `${minutes}:${secs.toString().padStart(2, '0')}`
    },

    formatFileSize(bytes) {
      const units = ['B', 'KB', 'MB', 'GB']
      let size = bytes
      let unitIndex = 0

      while (size >= 1024 && unitIndex < units.length - 1) {
        size /= 1024
        unitIndex++
      }

      return `${size.toFixed(1)} ${units[unitIndex]}`
    },

    formatSpeed(bytesPerSecond) {
      if (!bytesPerSecond) return 'Unknown'
      
      const units = ['B/s', 'KB/s', 'MB/s', 'GB/s']
      let speed = bytesPerSecond
      let unitIndex = 0

      while (speed >= 1024 && unitIndex < units.length - 1) {
        speed /= 1024
        unitIndex++
      }

      return `${speed.toFixed(1)} ${units[unitIndex]}`
    },

    formatETA(seconds) {
      if (!seconds || seconds === 0) return 'Unknown'
      
      if (seconds < 60) {
        return `${Math.round(seconds)}s`
      } else if (seconds < 3600) {
        const minutes = Math.floor(seconds / 60)
        const secs = Math.round(seconds % 60)
        return `${minutes}m ${secs}s`
      } else {
        const hours = Math.floor(seconds / 3600)
        const minutes = Math.floor((seconds % 3600) / 60)
        return `${hours}h ${minutes}m`
      }
    }
  },

  beforeUnmount() {
    if (this.progressInterval) {
      clearInterval(this.progressInterval)
    }
    if (this.batchInterval) {
      clearInterval(this.batchInterval)
    }
  }
}
</script>
