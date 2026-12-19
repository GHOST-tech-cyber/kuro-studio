package dev.ghost.kuro

enum class KuroArea {
    DISCOVER, SHOPPING, WEBSITES, FOOD, HEALTH, FITNESS, LEARNING, CODING,
    MEDIA, TRAVEL, PRODUCTIVITY, DEVICE, SCREEN,
}

enum class KuroCommandIntent {
    LIST_APPS,
    OPEN_URL,
    LAUNCH_APP,
    PRODUCT_SEARCH,
    SHOPPING_QUERY,
    CREATE_TASK,
    LIST_TASKS,
    CLEAR_TASKS,
    CODING_HELP,
    RESEARCH,
    LEARNING,
    DOMAIN_GUIDANCE,
    UNKNOWN,
}

enum class KuroEngineStatus {
    DELEGATED_TO_DEVICE,
    NEEDS_APPROVAL,
    PROVIDER_UNAVAILABLE,
    NEEDS_CLARIFICATION,
    LOCAL_ANALYSIS_READY,
    BLOCKED,
}

enum class KuroActionRisk {
    READ_ONLY,
    LOCAL_REVERSIBLE,
    EXTERNAL_VISIBLE,
    FINANCIAL,
    DESTRUCTIVE,
    SENSITIVE,
}

data class KuroCommandRequest(
    val text: String,
    val area: KuroArea,
)

data class KuroRoute(
    val intent: KuroCommandIntent,
    val reason: String,
    val confidence: Double,
    val productSearch: ProductSearchHandoff? = null,
)

data class KuroEngineResult(
    val intent: KuroCommandIntent,
    val engineId: String,
    val engineName: String,
    val status: KuroEngineStatus,
    val risk: KuroActionRisk,
    val message: String,
    val productSearch: ProductSearchHandoff? = null,
)

data class KuroSafetyDecision(
    val allowed: Boolean,
    val risk: KuroActionRisk,
    val reason: String,
)

interface KuroSpecialistEngine {
    val id: String
    val name: String
    val supportedIntents: Set<KuroCommandIntent>
    fun handle(request: KuroCommandRequest, route: KuroRoute): KuroEngineResult
}

class KuroEngineRegistry(engines: List<KuroSpecialistEngine>) {
    private val byIntent: Map<KuroCommandIntent, KuroSpecialistEngine>

    init {
        require(engines.map { it.id }.distinct().size == engines.size) {
            "Engine IDs must be unique"
        }
        val pairs = engines.flatMap { engine -> engine.supportedIntents.map { it to engine } }
        require(pairs.map { it.first }.distinct().size == pairs.size) {
            "Each intent must have exactly one specialist engine"
        }
        byIntent = pairs.toMap()
    }

    fun engineFor(intent: KuroCommandIntent): KuroSpecialistEngine? = byIntent[intent]

    fun engineNames(): List<String> = byIntent.values.distinctBy { it.id }.map { it.name }
}

class KuroIntentRouter {
    private val productTopic = Regex(
        "\\b(keyboard|mouse|monitor|headphones?|headsets?|laptop|phone|smartphone|tablet|gpu|graphics card|camera|smartwatch|controller|speaker|router|ssd|hard drive|ram|printer|chair|desk|bag|shoes)\\b",
        RegexOption.IGNORE_CASE,
    )
    private val shoppingAction = Regex(
        "\\b(find|search|compare|best|recommend|under|below|budget|price|specifications|specs)\\b",
        RegexOption.IGNORE_CASE,
    )
    private val codingSignals = Regex(
        "\\b(debug|debugging|fix this code|review this code|write code|generate code|build an app|create an app|build a website|create a website|python script|kotlin code|javascript code|stack trace|compiler error|runtime error|syntax error|codebase|refactor|unit test|test this code|programming problem|help me code|coding help|programming help|my code is not working)\\b|\\b(?:build|create|make|develop|write|generate)\\s+(?:me\\s+)?(?:a\\s+)?(?:(?:mobile|android|web)\\s+)?(?:app|application|website|web app|program|script|tool)\\b",
        RegexOption.IGNORE_CASE,
    )
    private val researchSignals = Regex(
        "\\b(research|investigate|compare|look up|find current|latest information|sources for|analyse|analyze)\\b",
        RegexOption.IGNORE_CASE,
    )
    private val learningSignals = Regex(
        "\\b(teach me|quiz me|practice questions|explain|what is|what are|meaning of|how does|how do i learn|lesson|learn about)\\b",
        RegexOption.IGNORE_CASE,
    )

    fun route(request: KuroCommandRequest): KuroRoute {
        val text = request.text.trim()
        val normalized = text.lowercase()

        if (normalized == "show apps" || normalized == "list apps" ||
            normalized == "show installed apps"
        ) return KuroRoute(KuroCommandIntent.LIST_APPS, "explicit_app_list", 1.0)

        if (normalized.startsWith("open https://")) {
            return KuroRoute(KuroCommandIntent.OPEN_URL, "explicit_https_open", 1.0)
        }

        val productSearch = ProductSearchIntentParser.parse(text)
        if (productSearch != null) {
            return KuroRoute(KuroCommandIntent.PRODUCT_SEARCH, "marketplace_product_search", 0.99, productSearch)
        }

        if (normalized.startsWith("open ")) {
            return KuroRoute(KuroCommandIntent.LAUNCH_APP, "explicit_app_launch", 0.98)
        }

        if (normalized.startsWith("create task:") || normalized.startsWith("add task:")) {
            return KuroRoute(KuroCommandIntent.CREATE_TASK, "explicit_task_create", 1.0)
        }
        if (normalized == "show my tasks" || normalized == "list tasks") {
            return KuroRoute(KuroCommandIntent.LIST_TASKS, "explicit_task_list", 1.0)
        }
        if (normalized == "clear my tasks") {
            return KuroRoute(KuroCommandIntent.CLEAR_TASKS, "explicit_task_clear", 1.0)
        }

        if (codingSignals.containsMatchIn(text) || request.area == KuroArea.CODING) {
            return KuroRoute(KuroCommandIntent.CODING_HELP, "coding_language_or_debug_signal", 0.95)
        }

        if (request.area == KuroArea.SHOPPING &&
            productTopic.containsMatchIn(text) &&
            (shoppingAction.containsMatchIn(text) || text.split(Regex("\\s+")).size >= 2)
        ) {
            return KuroRoute(KuroCommandIntent.SHOPPING_QUERY, "selected_shopping_area", 0.85)
        }

        if (request.area == KuroArea.DISCOVER && researchSignals.containsMatchIn(text)) {
            return KuroRoute(KuroCommandIntent.RESEARCH, "explicit_research_signal", 0.85)
        }

        if (learningSignals.containsMatchIn(text) || request.area == KuroArea.LEARNING) {
            return KuroRoute(KuroCommandIntent.LEARNING, "learning_or_explanation_signal", 0.85)
        }

        if (request.area !in setOf(KuroArea.DISCOVER, KuroArea.DEVICE, KuroArea.PRODUCTIVITY)) {
            return KuroRoute(KuroCommandIntent.DOMAIN_GUIDANCE, "user_selected_domain", 0.75)
        }

        return KuroRoute(KuroCommandIntent.UNKNOWN, "no_confident_intent_match", 0.0)
    }
}

class KuroSafetyGate {
    private val prohibitedAction = Regex(
        "(?:^|\\band\\s+|[,;]\\s*)(?:please\\s+)?(?:add\\s+.+?\\s+to\\s+cart|buy(?:\\s+.+)?|purchase(?:\\s+.+)?|pay(?:\\s+now|\\s+the\\s+.+)?|submit\\s+order|place\\s+order|accept\\s+terms|delete\\s+all\\s+files|format\\s+(?:my\\s+)?phone|transfer\\s+money|send\\s+payment)\\b",
        RegexOption.IGNORE_CASE,
    )

    fun evaluate(text: String): KuroSafetyDecision {
        val blocked = prohibitedAction.find(text.trim())
        if (blocked != null) {
            val destructive = Regex(
                "\\b(delete\\s+all\\s+files|format\\s+(?:my\\s+)?phone)\\b",
                RegexOption.IGNORE_CASE,
            ).containsMatchIn(blocked.value)
            return KuroSafetyDecision(
                allowed = false,
                risk = if (destructive) KuroActionRisk.DESTRUCTIVE else KuroActionRisk.FINANCIAL,
                reason = "consequential_action_not_supported",
            )
        }
        val risk = when {
            text.trim().startsWith("open https://", ignoreCase = true) -> KuroActionRisk.EXTERNAL_VISIBLE
            text.trim().startsWith("open ", ignoreCase = true) -> KuroActionRisk.LOCAL_REVERSIBLE
            else -> KuroActionRisk.READ_ONLY
        }
        return KuroSafetyDecision(true, risk, "allowed_for_routing")
    }
}

class KuroOrchestrator(
    private val router: KuroIntentRouter,
    private val registry: KuroEngineRegistry,
    private val safetyGate: KuroSafetyGate,
) {
    fun process(command: String, area: KuroArea): KuroEngineResult {
        val text = command.trim()
        if (text.isEmpty()) {
            return resultForInvalid("Enter a command first.")
        }
        if (text.length > 500) {
            return resultForInvalid("Please keep the command under 500 characters.")
        }

        val safety = safetyGate.evaluate(text)
        if (!safety.allowed) {
            return KuroEngineResult(
                intent = KuroCommandIntent.UNKNOWN,
                engineId = "safety",
                engineName = "KURO Safety Gate",
                status = KuroEngineStatus.BLOCKED,
                risk = safety.risk,
                message = "This preview will not automate adding items to a cart, purchases, payments, accepting terms, destructive phone actions or money transfers. KURO can help research and prepare a page for you to review instead.",
            )
        }

        val request = KuroCommandRequest(text, area)
        val route = router.route(request)
        val engine = registry.engineFor(route.intent)
            ?: return KuroEngineResult(
                intent = route.intent,
                engineId = "general",
                engineName = "KURO Core",
                status = KuroEngineStatus.NEEDS_CLARIFICATION,
                risk = KuroActionRisk.READ_ONLY,
                message = "I could not confidently identify the task. Try describing the outcome you want, or choose the closest area.",
            )
        return engine.handle(request, route)
    }

    private fun resultForInvalid(message: String) = KuroEngineResult(
        intent = KuroCommandIntent.UNKNOWN,
        engineId = "general",
        engineName = "KURO Core",
        status = KuroEngineStatus.NEEDS_CLARIFICATION,
        risk = KuroActionRisk.READ_ONLY,
        message = message,
    )
}
