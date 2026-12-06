<script setup lang="ts">
import QRCode from 'qrcode'
import { onMounted, ref } from 'vue'
import { androidApkPath } from '../features/mobile/android'

const downloadUrl = window.location.origin + androidApkPath
const image = ref('')
const failed = ref(false)

onMounted(async () => {
  try {
    image.value = await QRCode.toDataURL(downloadUrl, { width: 192 })
  } catch {
    failed.value = true
  }
})
</script>

<template>
  <div class="android-download">
    <template v-if="image">
      <p>用 Android 手机扫码下载安装包</p>
      <img :src="image" alt="Android 安装包下载二维码" width="192" height="192" />
    </template>
    <p v-else-if="failed" role="status">二维码生成失败，请使用下方链接。</p>
    <a :href="downloadUrl" download>直接下载 APK</a>
  </div>
</template>

<style scoped>
.android-download { display: grid; justify-items: center; gap: 10px; padding: 12px 0; text-align: center; }
.android-download p { margin: 0; color: var(--pam-muted); }
.android-download img { display: block; max-width: 100%; height: auto; }
.android-download a { color: var(--pam-link); }
</style>
