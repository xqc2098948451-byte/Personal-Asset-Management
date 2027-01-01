<script setup lang="ts">
import QRCode from 'qrcode'
import { onMounted, onUnmounted, ref } from 'vue'
import { androidApkPath } from '../features/mobile/android'
import {
  androidReleaseMetadataPath, androidReleaseVersion, parseAndroidReleaseMetadata, type AndroidReleaseMetadata,
} from '../features/mobile/update'

const downloadUrl = window.location.origin + androidApkPath
const image = ref('')
const failed = ref(false)
const metadata = ref<AndroidReleaseMetadata | null>(null)
const metadataRequest = new AbortController()

async function generateQr() {
  try {
    image.value = await QRCode.toDataURL(downloadUrl, { width: 192 })
  } catch {
    failed.value = true
  }
}

async function loadMetadata() {
  try {
    const response = await fetch(androidReleaseMetadataPath, {
      cache: 'no-cache', redirect: 'error', signal: metadataRequest.signal,
    })
    if (response.ok) metadata.value = parseAndroidReleaseMetadata(await response.json())
  } catch {
    // The QR code and direct link remain available without release metadata.
  }
}

onMounted(() => {
  void generateQr()
  void loadMetadata()
})
onUnmounted(() => metadataRequest.abort())
</script>

<template>
  <div class="android-download">
    <template v-if="image">
      <p>用 Android 手机扫码下载安装包</p>
      <img :src="image" alt="Android 安装包下载二维码" width="192" height="192" />
    </template>
    <p v-else-if="failed" role="status">二维码生成失败，请使用下方链接。</p>
    <p v-if="metadata">版本 {{ androidReleaseVersion(metadata) }}<br v-if="metadata.sha256" />
      <span v-if="metadata.sha256">SHA-256 <code>{{ metadata.sha256.slice(0, 12) }}…</code></span>
    </p>
    <a :href="downloadUrl" download>直接下载 APK</a>
  </div>
</template>

<style scoped>
.android-download { display: grid; justify-items: center; gap: 10px; padding: 12px 0; text-align: center; }
.android-download p { margin: 0; color: var(--pam-muted); }
.android-download img { display: block; box-sizing: content-box; max-width: calc(100% - 48px); height: auto; background: #FFFFFF; padding: 24px; border-radius: 6px; }
.android-download a { color: var(--pam-link); }
</style>
