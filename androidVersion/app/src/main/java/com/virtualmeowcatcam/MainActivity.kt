package com.virtualmeowcatcam

import android.Manifest
import android.content.pm.PackageManager
import android.graphics.BitmapFactory
import android.os.Bundle
import android.widget.ImageView
import android.widget.TextView
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.result.contract.ActivityResultContracts
import androidx.camera.core.CameraSelector
import androidx.camera.core.ImageAnalysis
import androidx.camera.core.Preview
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.view.PreviewView
import androidx.core.content.ContextCompat
import java.util.concurrent.Executors

class MainActivity : ComponentActivity(), ProcessedFrameSink {
    private lateinit var memeView: ImageView
    private lateinit var statusView: TextView
    private val cameraExecutor = Executors.newSingleThreadExecutor()
    private val detector by lazy { MediaPipeAnalyzer(this, this) }

    private val permissionLauncher = registerForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        if (granted) startCamera() else Toast.makeText(this, R.string.camera_permission_required, Toast.LENGTH_LONG).show()
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val root = android.widget.FrameLayout(this)
        val preview = PreviewView(this).apply { scaleType = PreviewView.ScaleType.FILL_CENTER }
        memeView = ImageView(this).apply { scaleType = ImageView.ScaleType.FIT_CENTER }
        statusView = TextView(this).apply {
            setTextColor(android.graphics.Color.WHITE)
            setBackgroundColor(0x99000000.toInt())
            text = "Starting camera..."
            setPadding(20, 12, 20, 12)
        }
        root.addView(preview, android.widget.FrameLayout.LayoutParams(-1, -1))
        root.addView(memeView, android.widget.FrameLayout.LayoutParams(-1, -1))
        root.addView(statusView, android.widget.FrameLayout.LayoutParams(-1, -2).apply { topMargin = 36 })
        setContentView(root)
        preview.tag = "preview"
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) startCamera()
        else permissionLauncher.launch(Manifest.permission.CAMERA)
    }

    private fun startCamera() {
        val providerFuture = ProcessCameraProvider.getInstance(this)
        providerFuture.addListener({
            val provider = providerFuture.get()
            val preview = (findViewById<android.view.ViewGroup>(android.R.id.content).getChildAt(0) as android.view.ViewGroup).getChildAt(0) as PreviewView
            val cameraPreview = Preview.Builder().build().also { it.setSurfaceProvider(preview.surfaceProvider) }
            val analysis = ImageAnalysis.Builder()
                .setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST)
                .build()
                .also { it.setAnalyzer(cameraExecutor, detector) }
            provider.unbindAll()
            provider.bindToLifecycle(this, CameraSelector.DEFAULT_FRONT_CAMERA, cameraPreview, analysis)
        }, ContextCompat.getMainExecutor(this))
    }

    override fun submit(frame: android.graphics.Bitmap) {
        runOnUiThread { memeView.setImageBitmap(frame) }
    }

    fun updateStatus(text: String) = runOnUiThread { statusView.text = text }

    override fun onDestroy() {
        detector.close()
        cameraExecutor.shutdown()
        super.onDestroy()
    }
}
