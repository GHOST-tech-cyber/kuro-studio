package dev.ghost.kuro

import java.util.Locale

/**
 * Case-insensitive command extraction shared by the Android command handler.
 */
object KuroCommandText {
    private const val OPEN_PREFIX = "open "

    fun openTarget(rawCommand: String): String? {
        val command = rawCommand.trim()
        if (!command.startsWith(OPEN_PREFIX, ignoreCase = true)) return null
        return command.substring(OPEN_PREFIX.length)
            .trim()
            .trimEnd('.', '!', '?', ',')
            .trim()
            .ifBlank { null }
    }

    fun httpsTarget(rawCommand: String): String? {
        val target = openTarget(rawCommand) ?: return null
        return target.takeIf { it.startsWith("https://", ignoreCase = true) }
    }
}

/**
 * Resolves a small set of safe, explicit aliases after exact label matching.
 * It deliberately returns a list so the UI can ask the user when ambiguous.
 */
object LaunchableAppMatcher {
    private fun normalize(value: String): String =
        value.trim().lowercase(Locale.ROOT).replace(Regex("\\s+"), " ")

    fun findMatches(requestedName: String, apps: List<LaunchableApp>): List<LaunchableApp> {
        val requested = normalize(requestedName)
        if (requested.isBlank()) return emptyList()

        val exact = apps.filter { normalize(it.label) == requested }
        if (exact.isNotEmpty()) return exact

        return when (requested) {
            "amazon", "amazon.in", "amazon.com", "amazon shopping" -> {
                apps.filter { app ->
                    val label = normalize(app.label)
                    val packageName = app.packageName.lowercase(Locale.ROOT)
                    label == "amazon shopping" ||
                        (packageName.contains("amazon") &&
                            (label.contains("shopping") || packageName.contains("mshop")))
                }
            }
            else -> emptyList()
        }.distinctBy { it.packageName }
    }
}
