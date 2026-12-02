package org.zshare.app

import android.content.ContentValues
import android.content.Context
import android.net.Uri
import android.provider.MediaStore
import java.io.File
import java.io.IOException

/** Export a completed private file, never an in-progress transfer. */
class DownloadPublisher(private val context: Context) {
    fun publish(file: File): Uri {
        val root = File(context.filesDir, "received").canonicalFile
        val source = file.canonicalFile
        require(source.parentFile == root && source.isFile && !source.name.startsWith(".zshare-"))
        val resolver = context.contentResolver
        val values = ContentValues().apply {
            put(MediaStore.Downloads.DISPLAY_NAME, source.name)
            put(MediaStore.Downloads.MIME_TYPE, "application/octet-stream")
            put(MediaStore.Downloads.RELATIVE_PATH, "Download/ZShare")
            put(MediaStore.Downloads.IS_PENDING, 1)
        }
        val uri = resolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values)
            ?: throw IOException("Cannot create download")
        try {
            val output = resolver.openOutputStream(uri) ?: throw IOException("Cannot open download")
            output.use { sink -> source.inputStream().use { it.copyTo(sink, 256 * 1024) } }
            val ready = ContentValues().apply { put(MediaStore.Downloads.IS_PENDING, 0) }
            check(resolver.update(uri, ready, null, null) == 1)
            return uri
        } catch (e: Exception) {
            resolver.delete(uri, null, null)
            throw e
        }
    }
}
