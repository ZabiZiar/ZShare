package org.zshare.app

import android.content.Context
import android.os.Environment
import android.os.StatFs
import android.os.storage.StorageManager
import android.provider.MediaStore
import org.json.JSONArray
import org.json.JSONObject

object DeviceStorage {
    fun snapshot(context: Context): JSONArray {
        val manager = context.getSystemService(StorageManager::class.java)
        val rows = JSONArray()
        for (volume in manager.storageVolumes) {
            val path = volume.directory
            val row = JSONObject().put("name", volume.getDescription(context))
                .put("removable", volume.isRemovable)
            val stats = if (path != null && volume.state in setOf(Environment.MEDIA_MOUNTED,
                    Environment.MEDIA_MOUNTED_READ_ONLY)) runCatching { StatFs(path.path) }.getOrNull() else null
            if (stats != null && stats.totalBytes > 0) {
                val total = stats.totalBytes
                val free = stats.availableBytes.coerceIn(0, total)
                val used = total - free
                val categories = JSONObject()
                var remaining = used
                volume.mediaStoreVolumeName?.let { name ->
                    val types = listOf("Photos" to MediaStore.Images.Media.getContentUri(name),
                        "Videos" to MediaStore.Video.Media.getContentUri(name),
                        "Audio" to MediaStore.Audio.Media.getContentUri(name))
                    for ((label, uri) in types) {
                        val bytes = runCatching {
                            context.contentResolver.query(uri, arrayOf(MediaStore.MediaColumns.SIZE),
                                null, null, null)?.use { cursor ->
                                var sum = 0L
                                while (cursor.moveToNext() && !Thread.currentThread().isInterrupted) {
                                    sum += cursor.getLong(0).coerceIn(0, remaining - sum)
                                }
                                sum
                            } ?: 0L
                        }.getOrDefault(0L)
                        categories.put(label, bytes)
                        remaining -= bytes
                    }
                }
                categories.put("Other / unavailable", remaining)
                row.put("total", total).put("free", free).put("used", used).put("categories", categories)
            }
            rows.put(row)
        }
        return rows
    }
}
