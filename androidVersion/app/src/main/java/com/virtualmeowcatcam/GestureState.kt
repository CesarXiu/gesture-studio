package com.virtualmeowcatcam

import kotlin.math.acos
import kotlin.math.sqrt

private const val SIDE_EYE_YAW_DEG = 30f
private const val FINGERS_TOGETHER_MAX_GAP = 1.4f
private const val THUMB_STRAIGHT_MAX_ANGLE_DEG = 45f
private const val THUMB_UP_MIN_RISE = 0.30f
private const val TWO_HANDS_NEAR_FACE_DIST = 2.2f
private const val HEAD_TOP_ABOVE_MOUTH = 1.1f
private const val FACE_STALE_MS = 1200L

 data class Point3(val x: Float, val y: Float, val z: Float) {
    operator fun minus(other: Point3) = Point3(x - other.x, y - other.y, z - other.z)
}

data class HandFeatures(
    val indexUp: Boolean,
    val middleUp: Boolean,
    val ringUp: Boolean,
    val pinkyUp: Boolean,
    val thumbOut: Boolean,
    val thumbUp: Boolean,
    val thumbRise: Float,
    val curledCount: Int,
    val handScale: Float,
    val indexTip: Point3,
    val thumbTip: Point3,
    val palmCenter: Point3
)

data class FaceState(
    val mouthCenter: Point3,
    val faceWidth: Float,
    val yawDeg: Float,
    val timestampMs: Long
)

class GestureState {
    var lastFace: FaceState? = null
    var faceSeenThisFrame: Boolean = false
    var lastYawDebug: Float = 0f

    fun updateFace(face: FaceState?, nowMs: Long) {
        faceSeenThisFrame = face != null
        if (face != null) {
            lastFace = face.copy(timestampMs = nowMs)
            lastYawDebug = face.yawDeg
        }
    }

    fun decide(hands: List<HandFeatures>, nowMs: Long): String {
        val face = lastFace
        val faceFresh = face != null && nowMs - face.timestampMs < FACE_STALE_MS
        if (hands.isEmpty()) {
            if (faceFresh && face!!.yawDeg > SIDE_EYE_YAW_DEG) return "sideEyeCat"
            if (faceFresh && face!!.yawDeg < -SIDE_EYE_YAW_DEG) return "sideEyeCatFlip"
            return "default"
        }

        if (hands.size == 2 && isPointing(hands[0]) && isPointing(hands[1])) {
            val scale = (hands[0].handScale + hands[1].handScale) / 2f
            val gap = distance(hands[0].indexTip, hands[1].indexTip) / scale
            if (gap < FINGERS_TOGETHER_MAX_GAP) {
                return if (hands[0].thumbUp && hands[1].thumbUp) "uwuCat" else "muehehe"
            }
        }

        if (hands.size == 2 && faceFresh) {
            val f = face!!
            val nearFace = hands.all { distance(it.palmCenter, f.mouthCenter) / f.faceWidth < TWO_HANDS_NEAR_FACE_DIST }
            val headTopY = f.mouthCenter.y - f.faceWidth * HEAD_TOP_ABOVE_MOUTH
            if (nearFace && hands.all { it.palmCenter.y < headTopY }) return "twoHandsOnHead"
        }

        val hand = hands.first()
        if (hand.curledCount == 4) return "fist"
        if (hand.thumbOut && hand.pinkyUp && !hand.indexUp && !hand.middleUp && !hand.ringUp) return "rockstar"
        if (isPointing(hand)) {
            if (faceFresh) {
                val f = face!!
                if (distance(hand.indexTip, f.mouthCenter) / f.faceWidth < 0.55f) return "shhh"
            }
            return "oneFingerUp"
        }
        if (faceFresh) {
            val f = face!!
            if (distance(hand.palmCenter, f.mouthCenter) / f.faceWidth < 0.7f) return "handCoverFace"
        }
        if (hand.curledCount == 0) return "handStretchedOut"
        if (faceFresh && face!!.yawDeg > SIDE_EYE_YAW_DEG) return "sideEyeCat"
        if (faceFresh && face!!.yawDeg < -SIDE_EYE_YAW_DEG) return "sideEyeCatFlip"
        return "default"
    }

    companion object {
        fun distance(a: Point3, b: Point3): Float = sqrt((a.x - b.x) * (a.x - b.x) + (a.y - b.y) * (a.y - b.y) + (a.z - b.z) * (a.z - b.z))
        fun angleDegrees(a: Point3, b: Point3): Float {
            val am = sqrt(a.x * a.x + a.y * a.y + a.z * a.z)
            val bm = sqrt(b.x * b.x + b.y * b.y + b.z * b.z)
            if (am < 1e-6f || bm < 1e-6f) return 180f
            val cosine = ((a.x * b.x + a.y * b.y + a.z * b.z) / (am * bm)).coerceIn(-1f, 1f)
            return Math.toDegrees(acos(cosine.toDouble())).toFloat()
        }
        fun isPointing(hand: HandFeatures) = hand.indexUp && !hand.middleUp && !hand.ringUp && !hand.pinkyUp
    }
}
