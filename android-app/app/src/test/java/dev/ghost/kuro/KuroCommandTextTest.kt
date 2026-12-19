package dev.ghost.kuro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class KuroCommandTextTest {
    @Test
    fun extractsAppNamesRegardlessOfOpenCommandCapitalisation() {
        assertEquals("Amazon", KuroCommandText.openTarget("Open Amazon"))
        assertEquals("Amazon", KuroCommandText.openTarget("OPEN Amazon"))
        assertEquals("YouTube", KuroCommandText.openTarget("open YouTube"))
        assertNull(KuroCommandText.openTarget("Amazon"))
    }

    @Test
    fun extractsHttpsTargetWithoutChangingItsCaseOrQuery() {
        assertEquals(
            "https://www.amazon.in/s?k=gaming+keyboard",
            KuroCommandText.httpsTarget("OPEN https://www.amazon.in/s?k=gaming+keyboard"),
        )
        assertNull(KuroCommandText.httpsTarget("open YouTube"))
    }

    @Test
    fun resolvesAmazonAliasToShoppingAppButDoesNotChoosePrimeVideo() {
        val apps = listOf(
            LaunchableApp("in.amazon.mShop.android.shopping", "Amazon Shopping"),
            LaunchableApp("com.amazon.avod.thirdpartyclient", "Prime Video"),
            LaunchableApp("com.google.android.youtube", "YouTube"),
        )

        val result = LaunchableAppMatcher.findMatches("Amazon", apps)

        assertEquals(1, result.size)
        assertEquals("in.amazon.mShop.android.shopping", result.single().packageName)
    }

    @Test
    fun exactAppLabelAlwaysTakesPrecedenceOverAliases() {
        val exact = LaunchableApp("example.amazon", "Amazon")
        val shopping = LaunchableApp("in.amazon.mShop.android.shopping", "Amazon Shopping")

        val result = LaunchableAppMatcher.findMatches("Amazon", listOf(exact, shopping))

        assertEquals(listOf(exact), result)
        assertTrue(LaunchableAppMatcher.findMatches("Unknown app", listOf(exact)).isEmpty())
    }
}
