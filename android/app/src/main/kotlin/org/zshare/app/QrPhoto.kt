package org.zshare.app

import android.content.ContentResolver
import android.graphics.BitmapFactory
import android.net.Uri
import com.google.zxing.BinaryBitmap
import com.google.zxing.DecodeHintType
import com.google.zxing.RGBLuminanceSource
import com.google.zxing.ReaderException
import com.google.zxing.common.HybridBinarizer
import com.google.zxing.qrcode.QRCodeReader
import java.io.IOException

object QrPhoto {
    fun read(resolver: ContentResolver, uri: Uri): String {
        val options = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        resolver.openInputStream(uri)?.use { BitmapFactory.decodeStream(it, null, options) }
        val width = options.outWidth
        val height = options.outHeight
        if (width <= 0 || height <= 0) throw IOException("Could not read the image.")
        var sample = 1
        while (maxOf(width, height) / sample > 2400 ||
            (width.toLong() / sample) * (height.toLong() / sample) > 3_200_000
        ) sample *= 2

        options.inJustDecodeBounds = false
        options.inSampleSize = sample
        options.inPreferredConfig = android.graphics.Bitmap.Config.ARGB_8888
        val bitmap = resolver.openInputStream(uri)?.use { BitmapFactory.decodeStream(it, null, options) }
            ?: throw IOException("Could not open the image.")
        try {
            val pixels = IntArray(bitmap.width * bitmap.height)
            bitmap.getPixels(pixels, 0, bitmap.width, 0, 0, bitmap.width, bitmap.height)
            val source = RGBLuminanceSource(bitmap.width, bitmap.height, pixels)
            return try {
                QRCodeReader().decode(BinaryBitmap(HybridBinarizer(source)),
                    mapOf(DecodeHintType.TRY_HARDER to true)).text
            } catch (_: ReaderException) {
                throw IOException("QR not found. Take a clear, close photo of the entire PC code.")
            }
        } finally {
            bitmap.recycle()
        }
    }
}
