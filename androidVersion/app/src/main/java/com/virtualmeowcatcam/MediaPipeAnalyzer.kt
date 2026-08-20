package com.virtualmeowcatcam

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.ImageFormat
import android.graphics.Rect
import android.graphics.YuvImage
import android.media.MediaMetadataRetriever
import androidx.camera.core.ImageAnalysis
import androidx.camera.core.ImageProxy
import com.google.mediapipe.framework.image.MediaImageBuilder
import com.google.mediapipe.tasks.core.BaseOptions
import com.google.mediapipe.tasks.vision.core.RunningMode
import com.google.mediapipe.tasks.vision.facelandmarker.FaceLandmarker
import com.google.mediapipe.tasks.vision.handlandmarker.HandLandmarker
import java.io.ByteArrayOutputStream
import java.util.concurrent.atomic.AtomicLong
import kotlin.math.max

class MediaPipeAnalyzer(
    private val context: Context,
    private val sink: ProcessedFrameSink
) : ImageAnalysis.Analyzer {
    private val handLandmarker: HandLandmarker
    private val faceLandmarker: FaceLandmarker
    private val state = GestureState()
    private val renderer = MemeRenderer()
    private val timestamp = AtomicLong(0)
    private val memes = mutableMapOf<String, Bitmap>()
    private val animatedFrames = mutableMapOf<String, List<Bitmap>>()
    private val animatedFrameIndex = mutableMapOf<String, Int>()
    private var currentGesture = "default"
    private var candidateGesture = "default"
    private var candidateFrames = 0

    init {
        val options = HandLandmarker.HandLandmarkerOptions.builder()
            .setBaseOptions(BaseOptions.builder().setModelAssetPath("hand_landmarker.task").build())
            .setRunningMode(RunningMode.VIDEO)
            .setNumHands(2)
            .build()
        handLandmarker = HandLandmarker.createFromOptions(context, options)
        val faceOptions = FaceLandmarker.FaceLandmarkerOptions.builder()
            .setBaseOptions(BaseOptions.builder().setModelAssetPath("face_landmarker.task").build())
            .setRunningMode(RunningMode.VIDEO)
            .setNumFaces(1)
            .build()
        faceLandmarker = FaceLandmarker.createFromOptions(context, faceOptions)
        loadMemes()
    }

    private fun loadMemes() {
        val assetNames = context.assets.list("memes") ?: return
        for (name in assetNames) {
            val assetPath = "memes/$name"
            when {
                name.endsWith(".jpg", true) || name.endsWith(".png", true) -> {
                    context.assets.open(assetPath).use { stream ->
                        BitmapFactory.decodeStream(stream)?.let { memes[name] = it }
                    }
                }
                name.endsWith(".mov", true) || name.endsWith(".mp4", true) -> {
                    val frames = loadVideoFrames(assetPath)
                    if (frames.isNotEmpty()) {
                        animatedFrames[name] = frames
                        animatedFrameIndex[name] = 0
                    }
                }
            }
        }
    }

    private fun loadVideoFrames(assetPath: String): List<Bitmap> {
        val retriever = MediaMetadataRetriever()
        val fd = context.assets.openFd(assetPath)
        return try {
            retriever.setDataSource(fd.fileDescriptor, fd.startOffset, fd.length)
            val durationMs = retriever.extractMetadata(MediaMetadataRetriever.METADATA_KEY_DURATION)?.toLong() ?: 0L
            val frameRate = 12f
            val totalFrames = max(1, ((durationMs / 1000f) * frameRate).toInt())
            val frames = mutableListOf<Bitmap>()
            for (i in 0 until totalFrames) {
                val timeUs = ((i.toFloat() / totalFrames.toFloat()) * durationMs * 1000f).toLong()
                val frame = retriever.getFrameAtTime(timeUs, MediaMetadataRetriever.OPTION_CLOSEST_SYNC)
                if (frame != null) frames.add(frame)
            }
            frames
        } catch (_: Exception) {
            emptyList()
        } finally {
            try { retriever.release() } catch (_: Exception) {}
            try { fd.close() } catch (_: Exception) {}
        }
    }

    private fun resolveMemeBitmap(fileName: String?): Bitmap? {
        if (fileName == null) return null
        val animated = animatedFrames[fileName]
        if (animated != null) {
            val index = animatedFrameIndex[fileName] ?: 0
            val frame = animated[index % animated.size]
            animatedFrameIndex[fileName] = (index + 1) % animated.size
            return frame
        }
        return memes[fileName]
    }

    override fun analyze(image: ImageProxy) {
        try {
            val mpImage = MediaImageBuilder(image.image!!).build()
            val result = handLandmarker.detectForVideo(mpImage, timestamp.incrementAndGet())
            val faceResult = faceLandmarker.detectForVideo(mpImage, timestamp.incrementAndGet())
            val hands = result.landmarks().map { landmarks -> handFeatures(landmarks) }
            state.updateFace(faceResult.faceLandmarks().firstOrNull()?.let { face ->
                val upperLip = point(face, 13); val lowerLip = point(face, 14)
                FaceState(
                    Point3((upperLip.x + lowerLip.x) / 2f, (upperLip.y + lowerLip.y) / 2f, (upperLip.z + lowerLip.z) / 2f),
                    GestureState.distance(point(face, 234), point(face, 454)),
                    0f,
                    System.currentTimeMillis()
                )
            }, System.currentTimeMillis())
            val gesture = state.decide(hands, System.currentTimeMillis())
            if (gesture == candidateGesture) candidateFrames++ else { candidateGesture = gesture; candidateFrames = 1 }
            if (candidateFrames >= 5) currentGesture = gesture
            val file = MemeCatalog.files[currentGesture]?.firstOrNull()
            val meme = resolveMemeBitmap(file)
            val preview = image.toPreviewBitmap()
            sink.submit(renderer.render(preview, meme, alignRight = true))
            (sink as? MainActivity)?.updateStatus("gesture: $currentGesture | hands: ${hands.size}")
        } finally {
            image.close()
        }
    }

    private fun handFeatures(lm: List<com.google.mediapipe.tasks.components.containers.NormalizedLandmark>): HandFeatures {
        fun p(index: Int) = Point3(lm[index].x(), lm[index].y(), lm[index].z())
        val points = (0..20).map(::p)
        val scale = GestureState.distance(points[0], points[9]).coerceAtLeast(0.0001f)
        fun extended(mcp: Int, pip: Int, tip: Int) = GestureState.angleDegrees(points[pip] - points[mcp], points[tip] - points[pip]) < 45f
        val index = extended(5, 6, 8); val middle = extended(9, 10, 12); val ring = extended(13, 14, 16); val pinky = extended(17, 18, 20)
        val thumbOut = GestureState.distance(points[4], points[17]) / scale > 1.05f
        val thumbStraight = GestureState.angleDegrees(points[3] - points[2], points[4] - points[3]) < 45f
        val thumbRise = (points[2].y - points[4].y) / scale
        return HandFeatures(index, middle, ring, pinky, thumbOut, thumbStraight && thumbRise > 0.30f, thumbRise, listOf(index, middle, ring, pinky).count { !it }, scale, points[8], points[4], points[9])
    }

    private fun point(landmarks: List<com.google.mediapipe.tasks.components.containers.NormalizedLandmark>, index: Int) =
        Point3(landmarks[index].x(), landmarks[index].y(), landmarks[index].z())

    fun close() {
        handLandmarker.close()
        faceLandmarker.close()
    }
}

private fun ImageProxy.toPreviewBitmap(): android.graphics.Bitmap {
    val y = planes[0].buffer
    val u = planes[1].buffer
    val v = planes[2].buffer
    val ySize = y.remaining()
    val nv21 = ByteArray(ySize + u.remaining() + v.remaining())
    y.get(nv21, 0, ySize)
    val chromaStart = ySize
    val vBytes = ByteArray(v.remaining()).also { v.get(it) }
    val uBytes = ByteArray(u.remaining()).also { u.get(it) }
    var index = chromaStart
    var i = 0
    while (i < vBytes.size && index + 1 < nv21.size) {
        nv21[index++] = vBytes[i]
        if (i < uBytes.size) nv21[index++] = uBytes[i]
        i++
    }
    val jpeg = ByteArrayOutputStream()
    YuvImage(nv21, ImageFormat.NV21, width, height, null).compressToJpeg(Rect(0, 0, width, height), 85, jpeg)
    return BitmapFactory.decodeByteArray(jpeg.toByteArray(), 0, jpeg.size())
        ?: throw IllegalStateException("Unable to decode camera frame")
}
