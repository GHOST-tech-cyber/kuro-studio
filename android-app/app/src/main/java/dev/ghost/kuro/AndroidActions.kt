package dev.ghost.kuro

import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.content.pm.ResolveInfo
import android.net.Uri

data class LaunchableApp(
    val packageName: String,
    val label: String,
)

class AndroidAppCatalog(private val context: Context) {
    @Suppress("DEPRECATION")
    fun listLaunchableApps(): List<LaunchableApp> {
        val launcherIntent = Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER)
        return context.packageManager
            .queryIntentActivities(launcherIntent, 0)
            .mapNotNull { info: ResolveInfo ->
                val packageName = info.activityInfo?.packageName ?: return@mapNotNull null
                if (packageName == context.packageName) return@mapNotNull null
                val label = info.loadLabel(context.packageManager)?.toString()?.trim()
                    ?.takeIf { it.isNotEmpty() } ?: return@mapNotNull null
                LaunchableApp(packageName, label)
            }
            .distinctBy { it.packageName }
            .sortedBy { it.label.lowercase() }
    }

    fun findExactLabel(requestedName: String): List<LaunchableApp> =
        LaunchableAppMatcher.findMatches(requestedName, listLaunchableApps())

    fun findAmazonShoppingApp(): LaunchableApp? =
        LaunchableAppMatcher.findMatches("Amazon", listLaunchableApps()).singleOrNull()
}

class AndroidActionGateway(private val context: Context) {
    fun openApp(app: LaunchableApp): Boolean {
        val launchIntent = context.packageManager.getLaunchIntentForPackage(app.packageName)
            ?: return false
        launchIntent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        return runCatching {
            context.startActivity(launchIntent)
            true
        }.getOrDefault(false)
    }

    fun openHttpsUrl(rawUrl: String, preferredPackageName: String? = null): Boolean {
        if (rawUrl.length !in 9..2048 || rawUrl.any { it.code < 32 } || '\\' in rawUrl) {
            return false
        }
        val uri = runCatching { Uri.parse(rawUrl) }.getOrNull() ?: return false
        val host = uri.host ?: return false
        if (!uri.scheme.equals("https", ignoreCase = true)) return false
        if (uri.encodedUserInfo != null || (uri.port != -1 && uri.port != 443)) return false
        if (host.isBlank()) return false

        if (!preferredPackageName.isNullOrBlank()) {
            val preferredIntent = Intent(Intent.ACTION_VIEW, uri)
                .setPackage(preferredPackageName)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            val openedInPreferredApp = runCatching {
                context.startActivity(preferredIntent)
                true
            }.getOrDefault(false)
            if (openedInPreferredApp) return true
        }

        val fallbackIntent = Intent(Intent.ACTION_VIEW, uri)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        return runCatching {
            context.startActivity(fallbackIntent)
            true
        }.getOrDefault(false)
    }
}
