<template>
  <div class="min-h-screen bg-gradient-to-br from-blue-50 to-indigo-100">
    <div class="container mx-auto px-4 py-8">
      <!-- Header -->
      <header class="text-center mb-12">
        <h1 class="text-4xl font-bold text-gray-800 mb-4">
          <span class="text-blue-600">Video</span> Downloader
        </h1>
        <p class="text-gray-600 text-lg">
          Download videos in H.264 at 1080p for free without an account
        </p>
      </header>

      <!-- Main Content -->
      <div class="max-w-2xl mx-auto">
        <!-- URL Input Card -->
        <div class="card mb-8">
          <h2 class="text-2xl font-semibold text-gray-800 mb-6">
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
        <div v-if="videoInfo" class="card mb-8">
          <h3 class="text-xl font-semibold text-gray-800 mb-4">Video Information</h3>
          
          <div class="space-y-4">
            <div>
              <h4 class="font-medium text-gray-700 mb-2">Title</h4>
              <p class="text-gray-600">{{ videoInfo.title }}</p>
            </div>
            
            <div v-if="videoInfo.duration" class="grid grid-cols-2 gap-4">
              <div>
                <h4 class="font-medium text-gray-700 mb-2">Duration</h4>
                <p class="text-gray-600">{{ formatDuration(videoInfo.duration) }}</p>
              </div>
              
              <div v-if="videoInfo.file_size">
                <h4 class="font-medium text-gray-700 mb-2">File Size</h4>
                <p class="text-gray-600">{{ formatFileSize(videoInfo.file_size) }}</p>
              </div>
            </div>

            <div v-if="videoInfo.thumbnail" class="mt-4">
              <h4 class="font-medium text-gray-700 mb-2">Preview</h4>
              <img 
                :src="videoInfo.thumbnail" 
                :alt="videoInfo.title"
                class="max-w-xs rounded-lg shadow-md"
                @error="$event.target.style.display = 'none'"
              />
            </div>

            <!-- Download Button -->
            <div class="mt-6 pt-4 border-t border-gray-200">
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
        <div v-if="downloading && downloadProgress" class="card mb-8">
          <h3 class="text-xl font-semibold text-gray-800 mb-4">Download Progress</h3>
          
          <!-- Progress Bar -->
          <div class="mb-4">
            <div class="flex justify-between text-sm text-gray-600 mb-2">
              <span>{{ downloadProgress.status === 'downloading' ? 'Downloading...' : 'Processing...' }}</span>
              <span>{{ Math.round(downloadProgress.percentage || 0) }}%</span>
            </div>
            <div class="w-full bg-gray-200 rounded-full h-3">
              <div 
                class="bg-blue-600 h-3 rounded-full transition-all duration-300" 
                :style="{ width: (downloadProgress.percentage || 0) + '%' }"
              ></div>
            </div>
          </div>

          <!-- Progress Details -->
          <div v-if="downloadProgress.status === 'downloading'" class="grid grid-cols-2 gap-4 text-sm text-gray-600">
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
        <div v-if="downloadResult && downloadResult.status === 'success'" class="card mb-8 border-l-4 border-green-500">
          <div class="flex items-start gap-4">
            <CheckCircleIcon class="w-8 h-8 text-green-500 mt-1" />
            <div class="flex-1">
              <h3 class="text-xl font-semibold text-gray-800 mb-2">
                Download Complete!
              </h3>
              <p class="text-gray-600 mb-4">{{ downloadResult.message }}</p>
              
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

        <!-- Error Message -->
        <div v-if="error" class="card mb-8 border-l-4 border-red-500">
          <div class="flex items-start gap-4">
            <ExclamationTriangleIcon class="w-8 h-8 text-red-500 mt-1" />
            <div>
              <h3 class="text-xl font-semibold text-gray-800 mb-2">Error</h3>
              <p class="text-gray-600">{{ error }}</p>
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
  InformationCircleIcon
} from '@heroicons/vue/24/outline'

export default {
  name: 'Home',
  components: {
    ArrowDownTrayIcon,
    CheckCircleIcon,
    ExclamationTriangleIcon,
    InformationCircleIcon
  },
  data() {
    return {
      videoUrl: '',
      loading: false,
      downloading: false,
      videoInfo: null,
      downloadResult: null,
      downloadProgress: null,
      error: null,
      apiBaseUrl: process.env.VUE_APP_API_URL || '',
      progressInterval: null
    }
  },
  methods: {
    async getVideoInfo() {
      if (!this.videoUrl) return

      this.loading = true
      this.error = null
      this.videoInfo = null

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
            // Cached video - show result immediately
            this.downloadResult = response.data
            this.videoInfo = response.data.info
          } else {
            // New download - start progress monitoring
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
            // Get the final result with video info
            try {
              const resultResponse = await axios.get(`${this.apiBaseUrl}/api/result/${fileId}`)
              this.downloadResult = resultResponse.data
              this.videoInfo = resultResponse.data.info
            } catch (resultErr) {
              // Fallback if result endpoint fails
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
          // If progress endpoint fails, stop monitoring
          clearInterval(this.progressInterval)
          this.downloading = false
          this.error = 'Progress monitoring failed'
        }
      }, 1000) // Check every second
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
  }
}
</script>
