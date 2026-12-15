package de.balumail.app

import android.content.Context

/** Hintergrundprüfung starten: Play-Version per WorkManager, APK-Version per Dauerdienst. */
object BgCheck {
    val isPlay get() = BuildConfig.FLAVOR == "play"

    fun start(c: Context) {
        if (isPlay) MailCheck.schedule(c) else MailService.start(c)
    }
}
