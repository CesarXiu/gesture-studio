package com.virtualmeowcatcam

import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.Rect
import kotlin.math.min

class MemeRenderer {
    private val paint = Paint(Paint.ANTI_ALIAS_FLAG or Paint.FILTER_BITMAP_FLAG)

    fun render(camera: Bitmap, meme: Bitmap?, alignRight: Boolean): Bitmap {
        val output = camera.copy(Bitmap.Config.ARGB_8888, true)
        if (meme == null) return output

        val padding = 20
        val border = 5
        val availableHeight = (output.height * 0.75f).toInt() - padding * 2
        val aspect = meme.width.toFloat() / meme.height.toFloat()
        var targetHeight = availableHeight.coerceAtLeast(10)
        var targetWidth = (targetHeight * aspect).toInt()
        val maxWidth = (output.width * 0.30f).toInt() - padding * 2
        if (targetWidth > maxWidth) {
            targetWidth = maxWidth.coerceAtLeast(10)
            targetHeight = (targetWidth / aspect).toInt()
        }

        val x = if (alignRight) output.width - padding - targetWidth else padding
        val y = padding
        val canvas = Canvas(output)
        val destination = Rect(x, y, x + targetWidth, y + targetHeight)
        canvas.drawBitmap(meme, null, destination, paint)
        paint.style = Paint.Style.STROKE
        paint.strokeWidth = border.toFloat()
        paint.color = android.graphics.Color.RED
        canvas.drawRect(
            (x - border).toFloat(),
            (y - border).toFloat(),
            (x + targetWidth + border).toFloat(),
            (y + targetHeight + border).toFloat(),
            paint
        )
        paint.style = Paint.Style.FILL
        return output
    }
}
