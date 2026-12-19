package dev.ghost.kuro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class ProductSearchIntentParserTest {
    @Test
    fun recognisesTheReportedAmazonKeyboardRequest() {
        val proposal = ProductSearchIntentParser.parse(
            "Open Amazon and find the wireless Hall Effect keyboard under 8K",
        )

        assertNotNull(proposal)
        assertEquals("Amazon India", proposal!!.marketplaceName)
        assertEquals("www.amazon.in", proposal.host)
        assertTrue(proposal.query.contains("wireless Hall Effect keyboard"))
        assertTrue(proposal.query.contains("under 8,000"))
        assertTrue(proposal.url.startsWith("https://www.amazon.in/s?k="))
    }

    @Test
    fun parsesGamingKeyboardSearchWithPollingRateAndTrailingShowMeRequest() {
        val proposal = ProductSearchIntentParser.parse(
            "Open Amazon, find best 8K polling rate gaming keyboard under 8K. Show me that",
        )

        assertNotNull(proposal)
        assertTrue(proposal!!.query.contains("8K polling rate"))
        assertTrue(proposal.query.contains("gaming keyboard"))
        assertTrue(proposal.query.contains("under 8,000"))
        assertFalse(proposal.query.contains("show me that", ignoreCase = true))
        assertTrue(proposal.url.startsWith("https://www.amazon.in/s?k="))
    }

    @Test
    fun plainAppLaunchIsNotTreatedAsProductResearch() {
        assertNull(ProductSearchIntentParser.parse("open Amazon"))
        assertNull(ProductSearchIntentParser.parse("open YouTube"))
    }

    @Test
    fun onlyRecognisedShoppingRequestsCreateSearchProposals() {
        assertNull(ProductSearchIntentParser.parse("Explain what a Hall Effect keyboard is"))
        assertNull(ProductSearchIntentParser.parse("Find a Hall Effect keyboard"))
        assertNotNull(ProductSearchIntentParser.parse("Search for a keyboard on Amazon.com"))
    }

    @Test
    fun unrelatedAmazonCommandsDoNotCreateSearchProposals() {
        assertFalse(
            ProductSearchIntentParser.parse("Open Amazon account settings") != null,
        )
    }
}
