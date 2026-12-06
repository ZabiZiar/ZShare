package org.zshare.app

import android.Manifest
import android.app.Activity
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.RectF
import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.os.SystemClock
import android.util.Size
import android.view.Gravity
import android.view.View
import android.view.WindowInsets
import android.widget.Button
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.TextView
import androidx.activity.ComponentActivity
import androidx.activity.result.contract.ActivityResultContracts
import androidx.camera.core.Camera
import androidx.camera.core.CameraSelector
import androidx.camera.core.FocusMeteringAction
import androidx.camera.core.ImageAnalysis
import androidx.camera.core.ImageProxy
import androidx.camera.core.TorchState
import androidx.camera.core.Preview
import androidx.camera.core.resolutionselector.ResolutionSelector
import androidx.camera.core.resolutionselector.ResolutionStrategy
import androidx.camera.view.PreviewView
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.core.content.ContextCompat
import com.google.zxing.BinaryBitmap
import com.google.zxing.DecodeHintType
import com.google.zxing.PlanarYUVLuminanceSource
import com.google.zxing.ReaderException
import com.google.zxing.common.HybridBinarizer
import com.google.zxing.qrcode.QRCodeReader
import java.util.concurrent.Executors

class LiveQrActivity : ComponentActivity() {
    private val analyzer = Executors.newSingleThreadExecutor()
    private lateinit var preview: PreviewView
    private lateinit var status: TextView
    private lateinit var torch: Button
    private var camera: Camera? = null
    @Volatile private var delivered = false
    @Volatile private var readingGallery = false
    private var lastFrame = 0L
    private var lastInvalidCode: String? = null

    private val permission = registerForActivityResult(ActivityResultContracts.RequestPermission()) { allowed ->
        if (allowed) startCamera() else status.text = "Camera permission denied. Use Gallery to read a QR image."
    }

    private val gallery = registerForActivityResult(ActivityResultContracts.GetContent()) { uri ->
        if (uri == null) return@registerForActivityResult
        readingGallery = true
        status.text = "Reading QR image…"
        analyzer.execute {
            val result = runCatching { QrPhoto.read(contentResolver, uri) }
            runOnUiThread {
                if (isDestroyed || isFinishing) return@runOnUiThread
                readingGallery = false
                result.onSuccess(::acceptCode).onFailure { status.text = it.message ?: "Could not read QR image." }
            }
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.setDecorFitsSystemWindows(false)
        window.statusBarColor = Color.TRANSPARENT
        window.navigationBarColor = Color.TRANSPARENT
        val surface = FrameLayout(this).apply { setBackgroundColor(0xff0b0e18.toInt()) }
        preview = PreviewView(this).apply {
            implementationMode = PreviewView.ImplementationMode.COMPATIBLE
            scaleType = PreviewView.ScaleType.FILL_CENTER
            contentDescription = "Camera preview. Tap to focus."
            setOnClickListener { focusCamera() }
        }
        surface.addView(preview)
        surface.addView(ScanFrame())
        val panel = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setOnApplyWindowInsetsListener { view, insets ->
                val bars = insets.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.displayCutout())
                view.setPadding(bars.left + dp(16), bars.top + dp(12), bars.right + dp(16), bars.bottom + dp(16))
                insets
            }
        }
        val header = LinearLayout(this).apply {
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(8), dp(4), dp(8), dp(4))
            background = pill(0xff151a2c.toInt())
        }
        header.addView(control("Back") { finish() })
        header.addView(TextView(this).apply {
            text = "Scan PC QR"
            textSize = 19f
            gravity = Gravity.CENTER
            setTextColor(Color.WHITE)
        }, LinearLayout.LayoutParams(0, -2, 1f))
        header.addView(control("Gallery") { gallery.launch("image/*") })
        panel.addView(header)
        panel.addView(View(this), LinearLayout.LayoutParams(1, 0, 1f))
        val bottom = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER_HORIZONTAL
            setPadding(dp(12), dp(10), dp(12), dp(9))
            background = pill(0xff151a2c.toInt())
        }
        status = TextView(this).apply {
            text = "Point the camera at the QR shown in ZShare on your PC."
            gravity = Gravity.CENTER
            textSize = 14f
            setTextColor(Color.WHITE)
        }
        bottom.addView(status)
        torch = control("Flashlight off") {
            val active = camera ?: return@control
            val enabled = active.cameraInfo.torchState.value != TorchState.ON
            val pending = active.cameraControl.enableTorch(enabled)
            pending.addListener({
                runCatching { pending.get() }.onFailure { status.text = "Flashlight unavailable." }
            }, ContextCompat.getMainExecutor(this))
        }.apply { visibility = View.GONE }
        bottom.addView(torch)
        panel.addView(bottom)
        surface.addView(panel, FrameLayout.LayoutParams(-1, -1))
        setContentView(surface)

        if (checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) startCamera()
        else if (savedInstanceState == null) permission.launch(Manifest.permission.CAMERA)
        else status.text = "Use Gallery to read a QR image, or reopen the scanner for camera access."
    }

    private fun startCamera() {
        val future = ProcessCameraProvider.getInstance(this)
        future.addListener({
            if (isFinishing || isDestroyed) return@addListener
            runCatching {
                val provider = future.get()
                val viewfinder = Preview.Builder().build().apply { setSurfaceProvider(preview.surfaceProvider) }
                val resolution = ResolutionSelector.Builder().setResolutionStrategy(
                    ResolutionStrategy(Size(1280, 960), ResolutionStrategy.FALLBACK_RULE_CLOSEST_LOWER_THEN_HIGHER)
                ).build()
                val analysis = ImageAnalysis.Builder().setResolutionSelector(resolution)
                    .setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST).build()
                analysis.setAnalyzer(analyzer, ::scanFrame)
                val active = provider.bindToLifecycle(this, CameraSelector.DEFAULT_BACK_CAMERA, viewfinder, analysis)
                camera = active
                var initialFocus = false
                preview.previewStreamState.observe(this) { state ->
                    if (!initialFocus && state == PreviewView.StreamState.STREAMING) {
                        initialFocus = true
                        focusCamera()
                    }
                }
                torch.visibility = if (active.cameraInfo.hasFlashUnit()) View.VISIBLE else View.GONE
                active.cameraInfo.torchState.observe(this) { state ->
                    torch.text = if (state == TorchState.ON) "Flashlight on" else "Flashlight off"
                }
            }.onFailure { status.text = "Camera unavailable. Use Gallery to read a QR image." }
        }, ContextCompat.getMainExecutor(this))
    }

    private fun focusCamera() {
        val active = camera ?: return
        if (preview.width == 0 || preview.height == 0) return
        val point = preview.meteringPointFactory.createPoint(preview.width / 2f, preview.height / 2f)
        val focus = FocusMeteringAction.Builder(point).build()
        if (active.cameraInfo.isFocusMeteringSupported(focus)) {
            active.cameraControl.startFocusAndMetering(focus)
        }
    }

    private fun scanFrame(image: ImageProxy) {
        try {
            val tick = SystemClock.elapsedRealtime()
            if (delivered || readingGallery || tick - lastFrame < 100) return
            lastFrame = tick
            val plane = image.planes.first()
            val buffer = plane.buffer
            val bytes = ByteArray(image.width * image.height)
            for (row in 0 until image.height) {
                val offset = row * plane.rowStride
                if (plane.pixelStride == 1) {
                    buffer.position(offset)
                    buffer.get(bytes, row * image.width, image.width)
                } else {
                    for (col in 0 until image.width) {
                        bytes[row * image.width + col] = buffer.get(offset + col * plane.pixelStride)
                    }
                }
            }
            val source = PlanarYUVLuminanceSource(bytes, image.width, image.height,
                0, 0, image.width, image.height, false)
            val qr = QRCodeReader().decode(BinaryBitmap(HybridBinarizer(source)),
                mapOf(DecodeHintType.TRY_HARDER to true)).text
            runOnUiThread { if (!readingGallery) acceptCode(qr) }
        } catch (_: ReaderException) {
            // Keep scanning while a complete QR is not in view.
        } catch (_: RuntimeException) {
            // A transient frame layout must not close the scanner.
        } finally {
            image.close()
        }
    }

    private fun acceptCode(code: String) {
        if (delivered || isFinishing || isDestroyed) return
        val payload = code.trim()
        if (!PcPairing.isPcCode(payload)) {
            if (lastInvalidCode == payload) return
            lastInvalidCode = payload
            status.text = if (payload.startsWith("zshare:direct:")) {
                "Phone QR detected. On Windows, click Show connection QR."
            } else {
                "QR read, but it is not a ZShare PC code. On Windows, click Show connection QR."
            }
            return
        }
        status.text = "PC QR detected. Connecting…"
        delivered = true
        setResult(Activity.RESULT_OK, Intent().putExtra(EXTRA_QR, payload))
        finish()
    }

    private fun control(label: String, action: () -> Unit) = Button(this).apply {
        text = label
        isAllCaps = false
        setTextColor(0xffa9f5d6.toInt())
        background = pill(0xff222d49.toInt())
        minHeight = dp(44)
        setOnClickListener { action() }
    }

    private fun dp(value: Int) = (value * resources.displayMetrics.density).toInt()
    private fun pill(color: Int) = GradientDrawable().apply {
        setColor(color)
        cornerRadius = dp(16).toFloat()
    }

    private inner class ScanFrame : View(this) {
        private val border = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            color = 0xffa9f5d6.toInt()
            strokeWidth = dp(2).toFloat()
            style = Paint.Style.STROKE
        }
        private val shade = Paint().apply { color = 0x740b0e18 }
        override fun onDraw(canvas: Canvas) {
            val side = minOf(width * 0.74f, height * 0.57f, dp(340).toFloat())
            val frame = RectF((width - side) / 2, (height - side) / 2,
                (width + side) / 2, (height + side) / 2)
            canvas.save()
            canvas.clipOutRect(frame)
            canvas.drawColor(shade.color)
            canvas.restore()
            canvas.drawRoundRect(frame, dp(20).toFloat(), dp(20).toFloat(), border)
        }
    }

    override fun onDestroy() {
        super.onDestroy()
        analyzer.shutdown()
    }

    companion object {
        const val EXTRA_QR = "org.zshare.app.PC_QR"
    }
}
