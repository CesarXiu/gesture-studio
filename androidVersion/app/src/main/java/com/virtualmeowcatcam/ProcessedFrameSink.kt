package com.virtualmeowcatcam

import android.graphics.Bitmap

/** Output boundary for the processed stream. The preview is the first sink. */
interface ProcessedFrameSink {
    fun submit(frame: Bitmap)
}
