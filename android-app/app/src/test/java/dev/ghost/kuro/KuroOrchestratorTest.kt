package dev.ghost.kuro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test

class KuroOrchestratorTest {
    private val core = KuroCoreFactory.create()

    @Test
    fun complexAmazonRequestRoutesToShoppingEngineAndNeedsApproval() {
        val result = core.process(
            "Open Amazon and find the wireless Hall Effect keyboard under 8K",
            KuroArea.DISCOVER,
        )

        assertEquals(KuroCommandIntent.PRODUCT_SEARCH, result.intent)
        assertEquals("shopping", result.engineId)
        assertEquals(KuroEngineStatus.NEEDS_APPROVAL, result.status)
        assertNotNull(result.productSearch)
        assertTrue(result.productSearch!!.query.contains("under 8,000"))
    }

    @Test
    fun plainAppLaunchStaysInDeviceEngine() {
        val result = core.process("open YouTube", KuroArea.DISCOVER)

        assertEquals(KuroCommandIntent.LAUNCH_APP, result.intent)
        assertEquals("device", result.engineId)
        assertEquals(KuroEngineStatus.DELEGATED_TO_DEVICE, result.status)
    }

    @Test
    fun capitalisedAmazonLaunchCommandStillRoutesToDeviceEngine() {
        val result = core.process("Open Amazon", KuroArea.DISCOVER)

        assertEquals(KuroCommandIntent.LAUNCH_APP, result.intent)
        assertEquals("device", result.engineId)
    }

    @Test
    fun appListAndTaskCommandsUseTheirSpecialistEngines() {
        assertEquals("device", core.process("show apps", KuroArea.DEVICE).engineId)
        assertEquals("productivity", core.process("create task: Study Python", KuroArea.PRODUCTIVITY).engineId)
        assertEquals("productivity", core.process("show my tasks", KuroArea.PRODUCTIVITY).engineId)
    }

    @Test
    fun codingRequestRoutesToCodingEngineWithoutPretendingToExecute() {
        val result = core.process("Debug this Kotlin code and explain the compiler error", KuroArea.DISCOVER)

        assertEquals(KuroCommandIntent.CODING_HELP, result.intent)
        assertEquals("coding", result.engineId)
        assertEquals(KuroEngineStatus.PROVIDER_UNAVAILABLE, result.status)
        assertTrue(result.message.contains("not connected"))
    }

    @Test
    fun dedicatedCodingAreaRoutesOpenEndedDevelopmentRequests() {
        val result = core.process("I want to build a mobile app", KuroArea.CODING)

        assertEquals(KuroCommandIntent.CODING_HELP, result.intent)
        assertEquals("coding", result.engineId)
    }

    @Test
    fun codingEngineBuildsLocalProjectInventoryFromImportedFiles() {
        val workspace = KuroCodeWorkspace()
        workspace.addFile("app.py", "def main():\n    # TODO: finish this\n    print('hello')\n")
        workspace.addFile("helpers.py", "def add(a, b):\n    return a + b\n")
        val projectCore = KuroCoreFactory.create(workspace)

        val result = projectCore.process("Review this project", KuroArea.CODING)

        assertEquals(KuroEngineStatus.LOCAL_ANALYSIS_READY, result.status)
        assertTrue(result.message.contains("Files: 2"))
        assertTrue(result.message.contains("Likely entry files: app.py"))
        assertTrue(result.message.contains("TODO 1"))
        assertTrue(result.message.contains("not an AI code review"))
    }

    @Test
    fun researchAndLearningUseDifferentEngines() {
        assertEquals("research", core.process("Research current Android privacy options", KuroArea.DISCOVER).engineId)
        assertEquals("learning", core.process("Explain Python variables", KuroArea.DISCOVER).engineId)
    }

    @Test
    fun selectedShoppingAreaCanRecogniseAProductRequestWithoutAmazon() {
        val result = core.process("Find a wireless Hall Effect keyboard under 8K", KuroArea.SHOPPING)

        assertEquals(KuroCommandIntent.SHOPPING_QUERY, result.intent)
        assertEquals("shopping", result.engineId)
        assertEquals(KuroEngineStatus.PROVIDER_UNAVAILABLE, result.status)
    }

    @Test
    fun dangerousExternalActionsAreBlockedBeforeEngineDispatch() {
        val result = core.process("Open Amazon and add this keyboard to cart", KuroArea.SHOPPING)

        assertEquals("safety", result.engineId)
        assertEquals(KuroEngineStatus.BLOCKED, result.status)
        assertEquals(KuroActionRisk.FINANCIAL, result.risk)
    }

    @Test
    fun purchaseAndPaymentCommandsAreBlockedBeforeDispatch() {
        val buy = core.process("Open Amazon and buy the selected keyboard", KuroArea.SHOPPING)
        val pay = core.process("Open the merchant page and pay the annual fee", KuroArea.WEBSITES)

        assertEquals(KuroEngineStatus.BLOCKED, buy.status)
        assertEquals(KuroEngineStatus.BLOCKED, pay.status)
        assertEquals(KuroActionRisk.FINANCIAL, buy.risk)
    }

    @Test
    fun instructionalQuestionAboutCartIsNotMistakenForAnAction() {
        val result = core.process("How do I add a keyboard to my cart?", KuroArea.DISCOVER)

        assertTrue(result.status != KuroEngineStatus.BLOCKED)
    }

    @Test
    fun appAndShoppingCommandsDoNotCollide() {
        assertEquals(KuroCommandIntent.LAUNCH_APP, core.process("open Amazon", KuroArea.DEVICE).intent)
        assertEquals(KuroCommandIntent.PRODUCT_SEARCH, core.process("open Amazon and find a keyboard under 8K", KuroArea.DISCOVER).intent)
    }

    @Test
    fun unknownRequestsAskForClarification() {
        val result = core.process("do the thing", KuroArea.DISCOVER)

        assertEquals(KuroEngineStatus.NEEDS_CLARIFICATION, result.status)
        assertEquals("general", result.engineId)
    }

    @Test
    fun engineRegistryContainsDistinctSpecialists() {
        val names = KuroEngineRegistry(
            listOf(
                DeviceEngine(), ShoppingEngine(), CodingEngine(), ResearchEngine(),
                LearningEngine(), ProductivityEngine(), EverydayEngine(), GeneralEngine(),
            ),
        ).engineNames()

        assertTrue(names.contains("Coding Engine"))
        assertTrue(names.contains("Shopping Engine"))
        assertEquals(8, names.size)
    }
}
