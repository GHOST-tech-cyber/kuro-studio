package dev.ghost.kuro

private fun engineResult(
    intent: KuroCommandIntent,
    id: String,
    name: String,
    status: KuroEngineStatus,
    risk: KuroActionRisk,
    message: String,
    productSearch: ProductSearchHandoff? = null,
) = KuroEngineResult(intent, id, name, status, risk, message, productSearch)

class DeviceEngine : KuroSpecialistEngine {
    override val id = "device"
    override val name = "Device Engine"
    override val supportedIntents = setOf(
        KuroCommandIntent.LIST_APPS,
        KuroCommandIntent.OPEN_URL,
        KuroCommandIntent.LAUNCH_APP,
    )

    override fun handle(request: KuroCommandRequest, route: KuroRoute) = engineResult(
        route.intent, id, name, KuroEngineStatus.DELEGATED_TO_DEVICE,
        if (route.intent == KuroCommandIntent.OPEN_URL) KuroActionRisk.EXTERNAL_VISIBLE
        else KuroActionRisk.LOCAL_REVERSIBLE,
        "The request passed intent checks and is being handed to KURO's native Android action handler.",
    )
}

class ShoppingEngine : KuroSpecialistEngine {
    override val id = "shopping"
    override val name = "Shopping Engine"
    override val supportedIntents = setOf(
        KuroCommandIntent.PRODUCT_SEARCH,
        KuroCommandIntent.SHOPPING_QUERY,
    )

    override fun handle(request: KuroCommandRequest, route: KuroRoute): KuroEngineResult {
        val proposal = route.productSearch
        if (route.intent == KuroCommandIntent.PRODUCT_SEARCH && proposal != null) {
            return engineResult(
                route.intent, id, name, KuroEngineStatus.NEEDS_APPROVAL,
                KuroActionRisk.EXTERNAL_VISIBLE,
                "I recognised this as a product-search request.\n\n" +
                    "Marketplace: " + proposal.marketplaceName + "\n" +
                    "Search phrase: " + proposal.query + "\n" +
                    "Destination: https://" + proposal.host + "\n\n" +
                    "This preview prepares a search link only. It cannot read listings, verify live prices or specifications, or compare products yet. Review the destination before opening it. No cart or payment action will be performed.",
                proposal,
            )
        }
        return engineResult(
            route.intent, id, name, KuroEngineStatus.PROVIDER_UNAVAILABLE,
            KuroActionRisk.READ_ONLY,
            "I understand this is a shopping request, but a live product-search provider is not connected yet. The request has not been searched. Phase 7 will add source-backed research before KURO recommends products.",
        )
    }
}

class CodingEngine(
    private val workspace: KuroCodeWorkspace = KuroCodeWorkspace(),
) : KuroSpecialistEngine {
    override val id = "coding"
    override val name = "Coding Engine"
    override val supportedIntents = setOf(KuroCommandIntent.CODING_HELP)

    override fun handle(request: KuroCommandRequest, route: KuroRoute): KuroEngineResult {
        if (workspace.isEmpty) {
            return engineResult(
                route.intent, id, name, KuroEngineStatus.PROVIDER_UNAVAILABLE,
                KuroActionRisk.READ_ONLY,
                "Coding request recognised. To give KURO project context, select Coding and tap Import project files. Files will be inspected on this device and kept in temporary memory. The AI reasoning provider and isolated code runner are not connected yet.",
            )
        }

        val report = workspace.inspect()
        val context = workspace.contextBundle()
        val contextNote = if (context.omittedFileCount > 0) {
            "\\n\\nThe bounded reasoning bundle currently fits " + context.files.size +
                " complete files; " + context.omittedFileCount + " file(s) are not included in that bundle."
        } else {
            "\\n\\nAll imported files fit the bounded reasoning context."
        }
        return engineResult(
            route.intent, id, name, KuroEngineStatus.LOCAL_ANALYSIS_READY,
            KuroActionRisk.READ_ONLY,
            report.toDisplayText() + contextNote +
                "\\n\\nThis is a local structural scan only. Full code reasoning, syntax diagnostics, patch generation and test execution require the next provider and sandbox milestones.",
        )
    }
}

class ResearchEngine : KuroSpecialistEngine {
    override val id = "research"
    override val name = "Research Engine"
    override val supportedIntents = setOf(KuroCommandIntent.RESEARCH)

    override fun handle(request: KuroCommandRequest, route: KuroRoute) = engineResult(
        route.intent, id, name, KuroEngineStatus.PROVIDER_UNAVAILABLE,
        KuroActionRisk.READ_ONLY,
        "Research request recognised and routed. No live research provider is connected to this Android preview yet, so no sources have been searched or verified.",
    )
}

class LearningEngine : KuroSpecialistEngine {
    override val id = "learning"
    override val name = "Learning Engine"
    override val supportedIntents = setOf(KuroCommandIntent.LEARNING)

    override fun handle(request: KuroCommandRequest, route: KuroRoute) = engineResult(
        route.intent, id, name, KuroEngineStatus.PROVIDER_UNAVAILABLE,
        KuroActionRisk.READ_ONLY,
        "Learning request recognised and routed. A teaching and reasoning provider is not connected to this independent preview yet; no lesson or explanation has been generated.",
    )
}

class ProductivityEngine : KuroSpecialistEngine {
    override val id = "productivity"
    override val name = "Productivity Engine"
    override val supportedIntents = setOf(
        KuroCommandIntent.CREATE_TASK,
        KuroCommandIntent.LIST_TASKS,
        KuroCommandIntent.CLEAR_TASKS,
    )

    override fun handle(request: KuroCommandRequest, route: KuroRoute) = engineResult(
        route.intent, id, name, KuroEngineStatus.DELEGATED_TO_DEVICE,
        KuroActionRisk.LOCAL_REVERSIBLE,
        "The task request passed routing checks and is being handed to KURO's temporary on-device task list.",
    )
}

class EverydayEngine : KuroSpecialistEngine {
    override val id = "everyday"
    override val name = "Everyday Guidance Engine"
    override val supportedIntents = setOf(KuroCommandIntent.DOMAIN_GUIDANCE)

    override fun handle(request: KuroCommandRequest, route: KuroRoute) = engineResult(
        route.intent, id, name, KuroEngineStatus.PROVIDER_UNAVAILABLE,
        if (request.area == KuroArea.HEALTH) KuroActionRisk.SENSITIVE else KuroActionRisk.READ_ONLY,
        "Request routed to the " + request.area.name.lowercase().replace('_', ' ') +
            " capability. Its dedicated guidance provider is not connected to this Android preview yet, so no external research or device action has occurred.",
    )
}

class GeneralEngine : KuroSpecialistEngine {
    override val id = "general"
    override val name = "KURO Core"
    override val supportedIntents = setOf(KuroCommandIntent.UNKNOWN)

    override fun handle(request: KuroCommandRequest, route: KuroRoute) = engineResult(
        route.intent, id, name, KuroEngineStatus.NEEDS_CLARIFICATION,
        KuroActionRisk.READ_ONLY,
        "I am not yet confident what action you want. Tell me the outcome you want, or select an area so I can route it more accurately.",
    )
}

object KuroCoreFactory {
    fun create(codeWorkspace: KuroCodeWorkspace = KuroCodeWorkspace()): KuroOrchestrator {
        val engines = listOf(
            DeviceEngine(),
            ShoppingEngine(),
            CodingEngine(codeWorkspace),
            ResearchEngine(),
            LearningEngine(),
            ProductivityEngine(),
            EverydayEngine(),
            GeneralEngine(),
        )
        return KuroOrchestrator(
            router = KuroIntentRouter(),
            registry = KuroEngineRegistry(engines),
            safetyGate = KuroSafetyGate(),
        )
    }
}
