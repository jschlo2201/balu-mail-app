package de.balumail.app

import android.content.Context
import androidx.work.Constraints
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.Worker
import androidx.work.WorkerParameters
import java.util.concurrent.TimeUnit

/**
 * Play-Store-Version: Hintergrundprüfung ohne Dauerdienst.
 * Startet etwa alle 5 Minuten (im Ruhezustand so oft, wie Android es erlaubt) den
 * eingebauten Server kurz; dessen notify_loop sieht dabei nach neuen E-Mails.
 */
class MailCheck(ctx: Context, params: WorkerParameters) : Worker(ctx, params) {
    companion object {
        private const val CHAIN = "balu_mailcheck"
        private const val SAFETY = "balu_mailcheck_15min"
        private const val TAG_CHAIN = "balu_kette"
        private const val DELAY_MIN = 5L

        private fun net() = Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build()

        private fun next(policy: ExistingWorkPolicy, c: Context) {
            WorkManager.getInstance(c.applicationContext).enqueueUniqueWork(CHAIN, policy,
                OneTimeWorkRequestBuilder<MailCheck>()
                    .setInitialDelay(DELAY_MIN, TimeUnit.MINUTES)
                    .setConstraints(net())
                    .addTag(TAG_CHAIN)
                    .build())
        }

        /** Kette (alle 5 Min.) und Sicherheitsnetz (alle 15 Min.) einplanen, falls noch nicht vorhanden. */
        fun schedule(c: Context) {
            try {
                next(ExistingWorkPolicy.KEEP, c)
                WorkManager.getInstance(c.applicationContext).enqueueUniquePeriodicWork(SAFETY,
                    ExistingPeriodicWorkPolicy.KEEP,
                    PeriodicWorkRequestBuilder<MailCheck>(15, TimeUnit.MINUTES).setConstraints(net()).build())
            } catch (_: Exception) {}
        }
    }

    override fun doWork(): Result {
        try {
            Balu.ensureServer(applicationContext)
            // notify_loop prüft alle 15 s, welche Postfächer fällig sind – kurz Zeit dafür lassen
            Thread.sleep(45_000)
        } catch (_: InterruptedException) {
        } catch (_: Exception) {}
        try {
            // Glied der Kette: nächstes Glied anhängen; Sicherheitsnetz: Kette nur neu starten, wenn sie fehlt
            if (TAG_CHAIN in tags) next(ExistingWorkPolicy.APPEND_OR_REPLACE, applicationContext)
            else next(ExistingWorkPolicy.KEEP, applicationContext)
        } catch (_: Exception) {}
        return Result.success()
    }
}
