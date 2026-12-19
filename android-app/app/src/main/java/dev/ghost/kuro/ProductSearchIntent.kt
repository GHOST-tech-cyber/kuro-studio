package dev.ghost.kuro

import java.net.URLEncoder
import java.nio.charset.StandardCharsets
import java.util.Locale

data class ProductSearchHandoff(
    val marketplaceName: String,
    val host: String,
    val query: String,
    val url: String,
    val budgetNote: String?,
)

/**
 * Recognises a narrow first shopping workflow and prepares a search URL.
 * It never opens the URL itself; the UI must obtain a separate user tap.
 */
object ProductSearchIntentParser {
    private val marketplacePattern = Regex("\\bamazon(?:\\.in|\\.com)?\\b", RegexOption.IGNORE_CASE)
    private val actionPattern = Regex(
        "\\b(?:find|search(?:\\s+for)?|look\\s+for|compare|show\\s+me)\\b",
        RegexOption.IGNORE_CASE,
    )
    private val productPattern = Regex(
        "\\b(?:keyboard|mouse|monitor|headphones?|headsets?|laptops?|phones?|smartphones?|tablets?|gpu|graphics card|camera|smartwatch|watch|controller|speaker|router|ssd|hard drive|ram|printer|chair|desk|book|bag|shoes|dress|shirt|product)\\b",
        RegexOption.IGNORE_CASE,
    )
    private val budgetPattern = Regex(
        "\\b(?:under|below|less than|up to|within)\\s*(?:₹|rs\\.?\\s*)?([0-9][0-9,]*)\\s*(k|thousand)?\\b",
        RegexOption.IGNORE_CASE,
    )

    fun parse(rawCommand: String): ProductSearchHandoff? {
        if (rawCommand.isBlank() || rawCommand.length > 500) return null
        if (!marketplacePattern.containsMatchIn(rawCommand)) return null

        val action = actionPattern.find(rawCommand) ?: return null
        if (!productPattern.containsMatchIn(rawCommand)) return null

        val isUsMarketplace = Regex("\\bamazon\\.com\\b", RegexOption.IGNORE_CASE)
            .containsMatchIn(rawCommand)
        val host = if (isUsMarketplace) "www.amazon.com" else "www.amazon.in"
        val marketplaceName = if (isUsMarketplace) "Amazon US" else "Amazon India"

        val budgetMatch = budgetPattern.find(rawCommand)
        var searchTerms = rawCommand.substring(action.range.last + 1)
        searchTerms = searchTerms
            .replace(
                Regex("\\b(?:show|give|display)\\s+me\\s+(?:that|those|the results?|options?)\\b.*$", RegexOption.IGNORE_CASE),
                " ",
            )
            .replace(
                Regex("^\\s*(?:the\\s+)?(?:best|top)\\s+", RegexOption.IGNORE_CASE),
                " ",
            )
            .replace(
                Regex("\\b(?:on|in)\\s+amazon(?:\\.in|\\.com)?\\b.*$", RegexOption.IGNORE_CASE),
                " ",
            )
            .replace(budgetPattern, " ")
            .replace(Regex("\\b(?:please|me|the|a|an)\\b", RegexOption.IGNORE_CASE), " ")
            .replace(Regex("[^\\p{L}\\p{N}\\s-]"), " ")
            .replace(Regex("\\s+"), " ")
            .trim()

        if (searchTerms.length < 2 || !productPattern.containsMatchIn(searchTerms)) return null

        val budgetNote = budgetMatch?.let { match ->
            val amount = match.groupValues[1].replace(",", "").toLongOrNull() ?: return@let null
            val multiplier = if (match.groupValues[2].equals("k", true) ||
                match.groupValues[2].equals("thousand", true)
            ) 1000L else 1L
            val total = amount * multiplier
            "under " + String.format(Locale.ROOT, "%,d", total)
        }
        val searchQuery = if (budgetNote != null) {
            searchTerms + " " + budgetNote
        } else {
            searchTerms
        }
        val encodedQuery = URLEncoder.encode(searchQuery, StandardCharsets.UTF_8.name())
        val url = "https://" + host + "/s?k=" + encodedQuery

        return ProductSearchHandoff(
            marketplaceName = marketplaceName,
            host = host,
            query = searchQuery,
            url = url,
            budgetNote = budgetNote,
        )
    }
}
