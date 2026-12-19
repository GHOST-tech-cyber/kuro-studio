package dev.ghost.kuro

enum class KuroSourceLanguage(val label: String) {
    PYTHON("Python"),
    KOTLIN("Kotlin"),
    JAVA("Java"),
    JAVASCRIPT("JavaScript"),
    TYPESCRIPT("TypeScript"),
    HTML("HTML"),
    CSS("CSS"),
    JSON("JSON"),
    XML("XML"),
    MARKDOWN("Markdown"),
    YAML("YAML"),
    TOML("TOML"),
    SQL("SQL"),
    SHELL("Shell"),
    TEXT("Text"),
    UNKNOWN("Unknown");

    companion object {
        fun fromFileName(name: String): KuroSourceLanguage {
            val extension = name.substringAfterLast('.', "").lowercase()
            return when (extension) {
                "py", "pyw" -> PYTHON
                "kt", "kts" -> KOTLIN
                "java" -> JAVA
                "js", "mjs", "cjs" -> JAVASCRIPT
                "ts", "tsx" -> TYPESCRIPT
                "jsx" -> JAVASCRIPT
                "html", "htm" -> HTML
                "css", "scss", "sass" -> CSS
                "json" -> JSON
                "xml" -> XML
                "md", "markdown" -> MARKDOWN
                "yml", "yaml" -> YAML
                "toml" -> TOML
                "sql" -> SQL
                "sh", "bash" -> SHELL
                "txt", "ini", "properties", "gradle" -> TEXT
                else -> UNKNOWN
            }
        }
    }
}

data class KuroCodeFileSummary(
    val name: String,
    val language: KuroSourceLanguage,
    val lineCount: Int,
    val characterCount: Int,
)

data class KuroCodeFileContext(
    val name: String,
    val language: KuroSourceLanguage,
    val source: String,
)

data class KuroCodeContextBundle(
    val files: List<KuroCodeFileContext>,
    val omittedFileCount: Int,
    val totalCharacters: Int,
)

data class KuroCodeImportOutcome(
    val accepted: Boolean,
    val displayName: String,
    val message: String,
)

data class KuroCodeWorkspaceReport(
    val fileCount: Int,
    val totalLines: Int,
    val totalCharacters: Int,
    val languageCounts: Map<KuroSourceLanguage, Int>,
    val files: List<KuroCodeFileSummary>,
    val likelyEntryPoints: List<String>,
    val todoCount: Int,
    val fixmeCount: Int,
    val debugMarkerCount: Int,
    val possibleSecretCount: Int,
) {
    fun toDisplayText(): String = buildString {
        append("Local project snapshot\n")
        append("Files: ").append(fileCount)
        append(" • Lines: ").append(totalLines)
        append(" • Characters: ").append(totalCharacters).append("\n")

        if (languageCounts.isNotEmpty()) {
            append("Languages: ")
            append(languageCounts.entries.joinToString { (language, count) ->
                language.label + " (" + count + ")"
            })
            append("\n")
        }

        if (likelyEntryPoints.isNotEmpty()) {
            append("Likely entry files: ").append(likelyEntryPoints.joinToString()).append("\n")
        }

        append("Basic markers: TODO ").append(todoCount)
        append(" • FIXME ").append(fixmeCount)
        append(" • debug statements ").append(debugMarkerCount).append("\n")

        if (possibleSecretCount > 0) {
            append("Warning: ").append(possibleSecretCount)
                .append(" possible hard-coded secret assignment(s) detected. Values are hidden. Review these before sharing code.\n")
        }

        append("\nImported files are available to the Coding Engine in temporary app memory only. ")
        append("This report is a structural inventory, not an AI code review or a syntax check.")
    }
}

class KuroCodeWorkspace {
    companion object {
        const val MAX_FILES = 25
        const val MAX_FILE_CHARACTERS = 120_000
        const val MAX_TOTAL_CHARACTERS = 1_000_000
        const val MAX_REASONING_CONTEXT_CHARACTERS = 80_000

        private val supportedExtensions = setOf(
            "py", "pyw", "kt", "kts", "java", "js", "mjs", "cjs", "ts", "tsx",
            "jsx", "html", "htm", "css", "scss", "sass", "json", "xml", "md",
            "markdown", "yml", "yaml", "toml", "sql", "sh", "bash", "txt",
            "ini", "properties", "gradle",
        )

        private val entryPointNames = setOf(
            "main.py", "app.py", "main.kt", "mainactivity.kt", "main.java",
            "index.js", "index.ts", "index.html", "app.tsx", "app.jsx",
            "package.json", "build.gradle", "build.gradle.kts", "settings.gradle.kts",
            "program.cs",
        )

        private val todoPattern = Regex("\\bTODO\\b", RegexOption.IGNORE_CASE)
        private val fixmePattern = Regex("\\bFIXME\\b", RegexOption.IGNORE_CASE)
        private val debugPattern = Regex(
            "(?m)\\b(?:console\\.log|debugger|println\\s*\\(|print\\s*\\(|Log\\.[dvi]\\s*\\()",
        )
        private val possibleSecretPattern = Regex(
            """(?i)\\b(?:api[_-]?key|access[_-]?token|client[_-]?secret|password)\\b\\s*[:=]\\s*["'][^"']{8,}["']"""
        )
    }

    private data class StoredFile(
        val summary: KuroCodeFileSummary,
        val source: String,
    )

    private val files = LinkedHashMap<String, StoredFile>()
    private var totalCharacters = 0

    val isEmpty: Boolean
        get() = files.isEmpty()

    fun summaries(): List<KuroCodeFileSummary> = files.values.map { it.summary }

    fun addFile(rawName: String, source: String): KuroCodeImportOutcome {
        val cleanName = rawName
            .substringAfterLast('/')
            .substringAfterLast('\\')
            .trim()
            .take(120)
            .ifBlank { "selected-source.txt" }

        val extension = cleanName.substringAfterLast('.', "").lowercase()
        if (extension !in supportedExtensions) {
            return KuroCodeImportOutcome(false, cleanName, "Unsupported file type. Choose a source or text file.")
        }
        if (source.length > MAX_FILE_CHARACTERS) {
            return KuroCodeImportOutcome(false, cleanName, "File is larger than the 120,000-character limit.")
        }
        if ('\\u0000' in source) {
            return KuroCodeImportOutcome(false, cleanName, "The selected file appears to be binary, not text.")
        }
        if (files.size >= MAX_FILES) {
            return KuroCodeImportOutcome(false, cleanName, "Workspace limit reached: at most 25 files.")
        }
        if (totalCharacters + source.length > MAX_TOTAL_CHARACTERS) {
            return KuroCodeImportOutcome(false, cleanName, "Workspace memory limit reached: at most 1,000,000 characters.")
        }

        val uniqueName = uniqueName(cleanName)
        val lines = if (source.isEmpty()) 0 else {
            source.count { it == '\\n' } + if (source.endsWith("\\n")) 0 else 1
        }
        val summary = KuroCodeFileSummary(
            name = uniqueName,
            language = KuroSourceLanguage.fromFileName(cleanName),
            lineCount = lines,
            characterCount = source.length,
        )
        files[uniqueName] = StoredFile(summary, source)
        totalCharacters += source.length
        return KuroCodeImportOutcome(true, uniqueName, "Imported into the temporary Coding workspace.")
    }

    fun clear() {
        files.clear()
        totalCharacters = 0
    }

    fun inspect(): KuroCodeWorkspaceReport {
        val summaries = summaries()
        val sourceValues = files.values.map { it.source }
        val languageCounts = summaries.groupingBy { it.language }.eachCount()
        val loweredNames = summaries.map { it.name.lowercase() }
        val entryPoints = summaries
            .filter { it.name.substringAfterLast('/').lowercase() in entryPointNames }
            .map { it.name }

        return KuroCodeWorkspaceReport(
            fileCount = summaries.size,
            totalLines = summaries.sumOf { it.lineCount },
            totalCharacters = totalCharacters,
            languageCounts = languageCounts,
            files = summaries,
            likelyEntryPoints = entryPoints,
            todoCount = sourceValues.sumOf { todoPattern.findAll(it).count() },
            fixmeCount = sourceValues.sumOf { fixmePattern.findAll(it).count() },
            debugMarkerCount = sourceValues.sumOf { debugPattern.findAll(it).count() },
            possibleSecretCount = sourceValues.sumOf { possibleSecretPattern.findAll(it).count() },
        )
    }

    /**
     * Builds a bounded in-memory context for a future reasoning provider.
     * Complete files are included only; files that do not fit are omitted.
     */
    fun contextBundle(
        maxCharacters: Int = MAX_REASONING_CONTEXT_CHARACTERS,
    ): KuroCodeContextBundle {
        require(maxCharacters in 1..MAX_REASONING_CONTEXT_CHARACTERS)
        val included = mutableListOf<KuroCodeFileContext>()
        var usedCharacters = 0
        var omitted = 0

        for ((name, stored) in files) {
            val required = name.length + stored.source.length + 32
            if (usedCharacters + required > maxCharacters) {
                omitted++
                continue
            }
            included += KuroCodeFileContext(name, stored.summary.language, stored.source)
            usedCharacters += required
        }

        return KuroCodeContextBundle(included, omitted, usedCharacters)
    }

    private fun uniqueName(name: String): String {
        if (name !in files) return name
        val dot = name.lastIndexOf('.')
        val base = if (dot > 0) name.substring(0, dot) else name
        val extension = if (dot > 0) name.substring(dot) else ""
        var index = 2
        while (true) {
            val candidate = "$base ($index)$extension"
            if (candidate !in files) return candidate
            index++
        }
    }
}
