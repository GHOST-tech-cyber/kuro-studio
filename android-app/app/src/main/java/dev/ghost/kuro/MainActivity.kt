package dev.ghost.kuro

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import android.net.Uri
import android.provider.OpenableColumns
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import java.io.InputStreamReader
import java.util.Locale

enum class AssistantArea(val title: String, val description: String) {
    DISCOVER("Discover", "Research, compare and understand"),
    SHOPPING("Shopping", "Products, prices and specifications"),
    WEBSITES("Websites", "Memberships and guided web tasks"),
    FOOD("Food", "Recipes and meal ideas"),
    HEALTH("Health", "General health information"),
    FITNESS("Fitness", "Movement and workout guidance"),
    LEARNING("Learning", "Simple explanations and practice"),
    CODING("Coding", "Software projects, code and debugging"),
    MEDIA("Media", "Movies and legal availability"),
    TRAVEL("Travel", "Trips, routes and places"),
    PRODUCTIVITY("Productivity", "Plans, priorities and tasks"),
    DEVICE("Device", "Apps and phone help"),
    SCREEN("Screen help", "Explain something you are viewing"),
}

class MainActivity : ComponentActivity() {
    private val appCatalog by lazy { AndroidAppCatalog(this) }
    private val actionGateway by lazy { AndroidActionGateway(this) }
    private val localTasks = mutableStateListOf<String>()
    private val codeWorkspace by lazy { KuroCodeWorkspace() }
    private val kuroCore by lazy { KuroCoreFactory.create(codeWorkspace) }
    private var proposedProductSearch: ProductSearchHandoff? = null
    private var speechRecognizer: SpeechRecognizer? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            KuroTheme {
                KuroHomeScreen(
                    onCommand = ::handleCommand,
                    onPendingHandoff = { proposedProductSearch },
                    onHandoffApproved = ::openApprovedHandoff,
                    onImportCodeFiles = ::importCodeFiles,
                    onGetCodeFiles = { codeWorkspace.summaries() },
                    onClearCodeFiles = ::clearCodeWorkspace,
                    onVoiceRequested = ::startOnDeviceSpeech,
                )
            }
        }
    }

    private fun handleCommand(rawCommand: String, selectedArea: AssistantArea): String {
        val command = rawCommand.trim()
        if (command.isEmpty()) return "Enter a command first."
        if (command.length > 500) return "Please keep the command under 500 characters."
        val normalized = command.lowercase(Locale.ROOT)
        proposedProductSearch = null

        val routed = kuroCore.process(command, KuroArea.valueOf(selectedArea.name))
        when (routed.intent) {
            KuroCommandIntent.PRODUCT_SEARCH -> {
                proposedProductSearch = routed.productSearch
                return routed.message
            }
            KuroCommandIntent.SHOPPING_QUERY,
            KuroCommandIntent.CODING_HELP,
            KuroCommandIntent.RESEARCH,
            KuroCommandIntent.LEARNING,
            KuroCommandIntent.DOMAIN_GUIDANCE,
            KuroCommandIntent.UNKNOWN -> {
                return routed.engineName + "\n\n" + routed.message
            }
            else -> Unit
        }

        if (normalized == "show apps" || normalized == "list apps" || normalized == "show installed apps") {
            val labels = appCatalog.listLaunchableApps().take(25).map { it.label }
            return if (labels.isEmpty()) {
                "Android did not return any launchable apps that KURO can see."
            } else {
                "Apps available on this device (shown locally only):\n" + labels.joinToString("\n") { "• $it" }
            }
        }

        if (normalized.startsWith("open https://")) {
            val url = KuroCommandText.httpsTarget(command)
                ?: return "Please provide a valid HTTPS link after the word open."
            val uriHost = runCatching { android.net.Uri.parse(url).host.orEmpty() }.getOrDefault("")
            val preferredPackage = if (
                uriHost.equals("amazon.in", ignoreCase = true) ||
                uriHost.endsWith(".amazon.in", ignoreCase = true) ||
                uriHost.equals("amazon.com", ignoreCase = true) ||
                uriHost.endsWith(".amazon.com", ignoreCase = true)
            ) appCatalog.findAmazonShoppingApp()?.packageName else null
            return if (actionGateway.openHttpsUrl(url, preferredPackage)) {
                "Android accepted the HTTPS link. The selected browser or app is now opening."
            } else {
                "KURO could not open that link. Only valid HTTPS links without embedded credentials or unusual ports are accepted."
            }
        }

        if (normalized.startsWith("open ")) {
            val requestedName = KuroCommandText.openTarget(command)
                ?: return "Tell me which installed app to open."
            val matches = appCatalog.findExactLabel(requestedName)
            return when (matches.size) {
                0 -> "I could not find an installed launcher app with the exact name “" + requestedName + "”. Try “show apps” to see the available names. KURO will not guess or launch a different app."
                1 -> if (actionGateway.openApp(matches.first())) {
                    "Opened " + matches.first().label + "."
                } else {
                    "Android did not allow " + matches.first().label + " to launch."
                }
                else -> "I found more than one exact match: " + matches.joinToString { it.label } + ". Please choose the app name more precisely."
            }
        }

        if (normalized.startsWith("create task:") || normalized.startsWith("add task:")) {
            val title = command.substringAfter(':').trim()
            if (title.isEmpty() || title.length > 160) return "A task title must contain 1-160 characters."
            if (localTasks.size >= 100) return "The temporary task list is full. Clear it or restart KURO."
            localTasks.add(title)
            return "Task added to this temporary session: " + title + "\n\nPrivacy note: this Android preview keeps tasks in memory only. They are cleared when the app process ends."
        }

        if (normalized == "show my tasks" || normalized == "list tasks") {
            return if (localTasks.isEmpty()) {
                "There are no tasks in this temporary Android session."
            } else {
                "Your temporary tasks:\n" + localTasks.mapIndexed { index, item -> (index + 1).toString() + ". " + item }.joinToString("\n")
            }
        }

        if (normalized == "clear my tasks") {
            localTasks.clear()
            return "Temporary tasks cleared from this KURO session."
        }

        return "Request area: " + selectedArea.title + ".\n\nThe native Android shell is ready, but KURO's live research and guidance providers are not connected to this screen yet. I have not searched the internet or changed anything. The next integration will connect this universal request to the shared capability engine."
    }

    private fun openApprovedHandoff(url: String): Boolean {
        val host = runCatching { android.net.Uri.parse(url).host.orEmpty() }.getOrDefault("")
        val isAmazon = host.equals("amazon.in", ignoreCase = true) ||
            host.endsWith(".amazon.in", ignoreCase = true) ||
            host.equals("amazon.com", ignoreCase = true) ||
            host.endsWith(".amazon.com", ignoreCase = true)
        val preferredPackage = if (isAmazon) appCatalog.findAmazonShoppingApp()?.packageName else null
        return actionGateway.openHttpsUrl(url, preferredPackage)
    }

    private fun importCodeFiles(uris: List<Uri>): String {
        if (uris.isEmpty()) return "No files selected."
        var imported = 0
        val messages = mutableListOf<String>()

        for (uri in uris.take(KuroCodeWorkspace.MAX_FILES)) {
            val displayName = runCatching {
                contentResolver.query(
                    uri,
                    arrayOf(OpenableColumns.DISPLAY_NAME),
                    null,
                    null,
                    null,
                )?.use { cursor ->
                    if (cursor.moveToFirst()) cursor.getString(0) else null
                } ?: uri.lastPathSegment ?: "selected-source.txt"
            }.getOrDefault("selected-source.txt")

            val outcome = runCatching {
                val content = contentResolver.openInputStream(uri)
                    ?: throw IllegalArgumentException("Could not open the selected file.")
                val source = content.use { stream ->
                    InputStreamReader(stream, Charsets.UTF_8).use { reader ->
                        val text = StringBuilder()
                        val buffer = CharArray(8192)
                        while (true) {
                            val count = reader.read(buffer)
                            if (count < 0) break
                            if (text.length + count > KuroCodeWorkspace.MAX_FILE_CHARACTERS) {
                                throw IllegalArgumentException("File is larger than the 120,000-character limit.")
                            }
                            text.append(buffer, 0, count)
                        }
                        text.toString()
                    }
                }
                codeWorkspace.addFile(displayName, source)
            }.getOrElse { error ->
                KuroCodeImportOutcome(
                    accepted = false,
                    displayName = displayName,
                    message = error.message ?: "The selected file could not be read.",
                )
            }

            if (outcome.accepted) imported++
            else messages += outcome.displayName + ": " + outcome.message
        }

        val skippedBySelectionLimit = (uris.size - KuroCodeWorkspace.MAX_FILES).coerceAtLeast(0)
        return buildString {
            append("Imported ").append(imported).append(" of ").append(uris.size.coerceAtMost(KuroCodeWorkspace.MAX_FILES))
                .append(" selected file(s) into KURO's temporary Coding workspace.")
            if (skippedBySelectionLimit > 0) append("\nSkipped ").append(skippedBySelectionLimit).append(" file(s): workspace selection limit is 25.")
            if (messages.isNotEmpty()) {
                append("\n\nNot imported:")
                messages.take(8).forEach { append("\n• ").append(it) }
            }
            append("\n\nFiles remain on this device in app memory. They are not uploaded or saved by KURO.")
        }
    }

    private fun clearCodeWorkspace(): String {
        codeWorkspace.clear()
        return "Coding workspace cleared. Android controls when released memory is reclaimed; KURO did not save a project copy."
    }

    private fun startOnDeviceSpeech(onResult: (String) -> Unit, onFailure: (String) -> Unit) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.S ||
            !SpeechRecognizer.isOnDeviceRecognitionAvailable(this)
        ) {
            onFailure("On-device speech recognition is not available on this phone right now. You can still type your request.")
            return
        }

        runCatching {
            destroySpeechRecognizer()
            val recognizer = SpeechRecognizer.createOnDeviceSpeechRecognizer(this)
            speechRecognizer = recognizer
            recognizer.setRecognitionListener(object : RecognitionListener {
                override fun onReadyForSpeech(params: Bundle?) = Unit
                override fun onBeginningOfSpeech() = Unit
                override fun onRmsChanged(rmsdB: Float) = Unit
                override fun onBufferReceived(buffer: ByteArray?) = Unit
                override fun onEndOfSpeech() = Unit
                override fun onPartialResults(partialResults: Bundle?) = Unit
                override fun onEvent(eventType: Int, params: Bundle?) = Unit

                override fun onResults(results: Bundle?) {
                    val transcript = results
                        ?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)
                        ?.firstOrNull()
                        ?.trim()
                    destroySpeechRecognizer()
                    if (transcript.isNullOrBlank()) {
                        onFailure("I could not recognise that. Please try again or type your request.")
                    } else {
                        onResult(transcript)
                    }
                }

                override fun onError(error: Int) {
                    destroySpeechRecognizer()
                    onFailure("Voice recognition stopped (code " + error + "). You can type instead.")
                }
            })

            val request = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
                putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                putExtra(RecognizerIntent.EXTRA_LANGUAGE, Locale.getDefault().toLanguageTag())
                putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, false)
            }
            recognizer.startListening(request)
        }.onFailure {
            destroySpeechRecognizer()
            onFailure("On-device voice input could not start. Please type your request instead.")
        }
    }

    private fun destroySpeechRecognizer() {
        speechRecognizer?.destroy()
        speechRecognizer = null
    }

    override fun onDestroy() {
        destroySpeechRecognizer()
        super.onDestroy()
    }
}

@Composable
private fun KuroTheme(content: @Composable () -> Unit) {
    val colors = darkColorScheme(
        primary = Color(0xFF9CB8FF),
        onPrimary = Color(0xFF07152C),
        secondary = Color(0xFF8BD8D0),
        background = Color(0xFF080D18),
        surface = Color(0xFF111B2C),
        surfaceVariant = Color(0xFF1B2940),
        onSurface = Color(0xFFEAF0FF),
        onSurfaceVariant = Color(0xFFB6C2D8),
    )
    MaterialTheme(colorScheme = colors, content = content)
}

@Composable
private fun KuroHomeScreen(
    onCommand: (String, AssistantArea) -> String,
    onPendingHandoff: () -> ProductSearchHandoff?,
    onHandoffApproved: (String) -> Boolean,
    onImportCodeFiles: (List<Uri>) -> String,
    onGetCodeFiles: () -> List<KuroCodeFileSummary>,
    onClearCodeFiles: () -> String,
    onVoiceRequested: ((String) -> Unit, (String) -> Unit) -> Unit,
) {
    var command by remember { mutableStateOf("") }
    var response by remember { mutableStateOf("Your private-first assistant workspace is ready. Try “show apps”, “open Gallery”, or “create task: Study Python”.") }
    var selectedArea by remember { mutableStateOf(AssistantArea.DISCOVER) }
    var pendingHandoff by remember { mutableStateOf<ProductSearchHandoff?>(null) }
    var codeFiles by remember { mutableStateOf(onGetCodeFiles()) }
    var isListening by remember { mutableStateOf(false) }
    val context = LocalContext.current
    val codeFilePicker = rememberLauncherForActivityResult(
        ActivityResultContracts.OpenMultipleDocuments(),
    ) { selectedUris ->
        response = onImportCodeFiles(selectedUris)
        codeFiles = onGetCodeFiles()
    }
    val microphonePermission = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestPermission(),
    ) { granted ->
        if (granted) {
            isListening = true
            val activity = context as? MainActivity
            if (activity == null) {
                isListening = false
                response = "Voice input is unavailable in this context. You can type instead."
            } else {
                onVoiceRequested(
                    { transcript ->
                        command = transcript
                        pendingHandoff = null
                        isListening = false
                        response = "Voice transcript ready. Review it and tap Run when you want KURO to process it."
                    },
                    { message ->
                        isListening = false
                        response = message
                    },
                )
            }
        } else {
            isListening = false
            response = "Microphone permission was not granted. Text input remains available."
        }
    }

    Surface(modifier = Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) {
        Column(
            modifier = Modifier.fillMaxSize()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 18.dp, vertical = 18.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp),
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween,
            ) {
                Column {
                    Text("KURO", fontSize = 29.sp, fontWeight = FontWeight.Black, letterSpacing = 3.sp)
                    Text("PERSONAL INTELLIGENCE", fontSize = 10.sp, color = MaterialTheme.colorScheme.onSurfaceVariant, letterSpacing = 2.sp)
                }
                Surface(color = Color(0xFF153A35), shape = CircleShape) {
                    Text(
                        "LOCAL PREVIEW",
                        modifier = Modifier.padding(horizontal = 12.dp, vertical = 7.dp),
                        color = Color(0xFF9BF0D4),
                        fontSize = 10.sp,
                        fontWeight = FontWeight.Bold,
                    )
                }
            }

            Card(
                colors = CardDefaults.cardColors(containerColor = Color(0xFF14233A)),
                shape = RoundedCornerShape(24.dp),
                modifier = Modifier.fillMaxWidth(),
            ) {
                Column(modifier = Modifier.padding(20.dp), verticalArrangement = Arrangement.spacedBy(9.dp)) {
                    Text("One assistant. Many capabilities.", fontSize = 23.sp, fontWeight = FontWeight.Bold)
                    Text(
                        "Research, compare, understand, plan and prepare actions across everyday areas. You stay in control of important decisions.",
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        fontSize = 14.sp,
                        lineHeight = 20.sp,
                    )
                }
            }

            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("CHOOSE AN AREA", color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 11.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.5.sp)
                LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    items(AssistantArea.entries) { area ->
                        FilterChip(
                            selected = selectedArea == area,
                            onClick = { selectedArea = area },
                            label = { Text(area.title) },
                        )
                    }
                }
                Text(selectedArea.description, color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.sp)
            }

            if (selectedArea == AssistantArea.CODING) {
                Card(
                    colors = CardDefaults.cardColors(containerColor = Color(0xFF101827)),
                    shape = RoundedCornerShape(20.dp),
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Column(
                        modifier = Modifier.padding(16.dp),
                        verticalArrangement = Arrangement.spacedBy(10.dp),
                    ) {
                        Text(
                            "CODE WORKSPACE",
                            color = MaterialTheme.colorScheme.secondary,
                            fontSize = 11.sp,
                            fontWeight = FontWeight.Bold,
                            letterSpacing = 1.3.sp,
                        )
                        Text(
                            "Select source files from your phone or a connected document provider. KURO checks them locally and keeps them only in temporary memory.",
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                            fontSize = 12.sp,
                            lineHeight = 17.sp,
                        )
                        Button(
                            onClick = { codeFilePicker.launch(arrayOf("*/*")) },
                            modifier = Modifier.fillMaxWidth(),
                            shape = RoundedCornerShape(12.dp),
                        ) { Text("Import project files") }
                        if (codeFiles.isNotEmpty()) {
                            Button(
                                onClick = {
                                    response = onCommand("Review this project", AssistantArea.CODING)
                                    pendingHandoff = null
                                },
                                modifier = Modifier.fillMaxWidth(),
                                shape = RoundedCornerShape(12.dp),
                                colors = ButtonDefaults.buttonColors(containerColor = Color(0xFF1B3447)),
                            ) { Text("Review imported project") }
                        }
                        Text(
                            codeFiles.size.toString() + " / " + KuroCodeWorkspace.MAX_FILES +
                                " files • " + codeFiles.sumOf { it.characterCount } + " characters",
                            fontWeight = FontWeight.SemiBold,
                            fontSize = 12.sp,
                        )
                        codeFiles.take(8).forEach { file ->
                            Text(
                                file.name + " • " + file.language.label + " • " + file.lineCount + " lines",
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                                fontSize = 11.sp,
                            )
                        }
                        if (codeFiles.isEmpty()) {
                            Text("No project files imported yet.", color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 11.sp)
                        } else {
                            Button(
                                onClick = {
                                    response = onClearCodeFiles()
                                    codeFiles = onGetCodeFiles()
                                },
                                modifier = Modifier.fillMaxWidth(),
                                shape = RoundedCornerShape(12.dp),
                                colors = ButtonDefaults.buttonColors(containerColor = Color(0xFF263247)),
                            ) { Text("Clear workspace") }
                        }
                        Text(
                            "Limits: 25 files, 120,000 characters per file, 1,000,000 characters total. Unsupported file types are skipped.",
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                            fontSize = 10.sp,
                            lineHeight = 15.sp,
                        )
                    }
                }
            }

            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Text("TALK TO KURO", color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 11.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.5.sp)
                OutlinedTextField(
                    value = command,
                    onValueChange = {
                        command = it.take(500)
                        pendingHandoff = null
                    },
                    modifier = Modifier.fillMaxWidth(),
                    minLines = 2,
                    maxLines = 4,
                    placeholder = { Text("Tell KURO what you want to do…") },
                    shape = RoundedCornerShape(18.dp),
                    colors = OutlinedTextFieldDefaults.colors(
                        focusedBorderColor = MaterialTheme.colorScheme.primary,
                        unfocusedBorderColor = Color(0xFF34445D),
                        focusedContainerColor = Color(0xFF0E1726),
                        unfocusedContainerColor = Color(0xFF0E1726),
                    ),
                )
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(10.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Button(
                        onClick = {
                            response = onCommand(command, selectedArea)
                            pendingHandoff = onPendingHandoff()
                            command = ""
                        },
                        enabled = command.isNotBlank() && !isListening,
                        modifier = Modifier.weight(1f).height(50.dp),
                        shape = RoundedCornerShape(16.dp),
                    ) { Text("Run command") }

                    Button(
                        onClick = {
                            if (context.checkSelfPermission(Manifest.permission.RECORD_AUDIO) ==
                                PackageManager.PERMISSION_GRANTED
                            ) {
                                isListening = true
                                onVoiceRequested(
                                    { transcript ->
                                        command = transcript
                                        pendingHandoff = null
                                        isListening = false
                                        response = "Voice transcript ready. Review it and tap Run when you want KURO to process it."
                                    },
                                    { message ->
                                        isListening = false
                                        response = message
                                    },
                                )
                            } else {
                                microphonePermission.launch(Manifest.permission.RECORD_AUDIO)
                            }
                        },
                        enabled = !isListening,
                        modifier = Modifier.height(50.dp),
                        shape = RoundedCornerShape(16.dp),
                        colors = ButtonDefaults.buttonColors(containerColor = Color(0xFF1B3447)),
                    ) { Text(if (isListening) "Listening…" else "Voice") }
                }
                Text(
                    "Voice is requested only after you tap Voice. On-device recognition is used when supported; the transcript is never run automatically.",
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    fontSize = 11.sp,
                    lineHeight = 16.sp,
                )
            }

            Card(
                colors = CardDefaults.cardColors(containerColor = Color(0xFF111B2C)),
                shape = RoundedCornerShape(20.dp),
                modifier = Modifier.fillMaxWidth(),
            ) {
                Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("KURO RESPONSE", color = MaterialTheme.colorScheme.secondary, fontSize = 10.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.5.sp)
                    Text(response, fontSize = 14.sp, lineHeight = 21.sp)
                    pendingHandoff?.let { proposal ->
                        HorizontalDivider(color = Color(0xFF2A3A51))
                        Text(
                            "REVIEW SEARCH BEFORE OPENING",
                            color = MaterialTheme.colorScheme.secondary,
                            fontSize = 10.sp,
                            fontWeight = FontWeight.Bold,
                            letterSpacing = 1.2.sp,
                        )
                        Text(
                            proposal.marketplaceName + " • " + proposal.host,
                            fontWeight = FontWeight.SemiBold,
                            fontSize = 13.sp,
                        )
                        Text("Search: " + proposal.query, fontSize = 13.sp)
                        Text(
                            "KURO will hand this search to the selected browser or app only after you tap Open search. The results will not be read by this preview.",
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                            fontSize = 11.sp,
                            lineHeight = 16.sp,
                        )
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            Button(
                                onClick = {
                                    val opened = onHandoffApproved(proposal.url)
                                    response = if (opened) {
                                        "Android accepted your approved Amazon search link. Review the listings in the opened app or browser. KURO has not verified or compared them."
                                    } else {
                                        "Android could not open the approved search link. No product listing was opened by KURO."
                                    }
                                    pendingHandoff = null
                                },
                                modifier = Modifier.weight(1f),
                                shape = RoundedCornerShape(12.dp),
                            ) { Text("Open search") }
                            Button(
                                onClick = {
                                    pendingHandoff = null
                                    response = "Search hand-off cancelled. Nothing was opened."
                                },
                                modifier = Modifier.weight(1f),
                                shape = RoundedCornerShape(12.dp),
                                colors = ButtonDefaults.buttonColors(containerColor = Color(0xFF263247)),
                            ) { Text("Cancel") }
                        }
                    }
                }
            }

            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(
                    onClick = {
                        response = onCommand("show apps", AssistantArea.DEVICE)
                        pendingHandoff = onPendingHandoff()
                    },
                    modifier = Modifier.weight(1f),
                    shape = RoundedCornerShape(14.dp),
                ) { Text("Installed apps") }
                Button(
                    onClick = {
                        response = onCommand("show my tasks", AssistantArea.PRODUCTIVITY)
                        pendingHandoff = onPendingHandoff()
                    },
                    modifier = Modifier.weight(1f),
                    shape = RoundedCornerShape(14.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = Color(0xFF1B3447)),
                ) { Text("My tasks") }
            }

            Card(
                colors = CardDefaults.cardColors(containerColor = Color(0xFF101827)),
                shape = RoundedCornerShape(20.dp),
                modifier = Modifier.fillMaxWidth(),
            ) {
                Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Text("PRIVACY & PERMISSIONS", fontSize = 11.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.2.sp)
                    PermissionLine("Microphone", "Ask only when you tap Voice")
                    PermissionLine("Installed apps", "Launcher apps only; read on-device")
                    PermissionLine("Internet", "Not requested in this preview")
                    PermissionLine("Screen sharing", "Not enabled; future session-based consent")
                    PermissionLine("Health data", "No Health Connect access requested")
                    HorizontalDivider(color = Color(0xFF2A3A51))
                    Text(
                        "This preview does not upload commands, app lists or voice recordings on its own. If you approve a search hand-off, the search phrase is sent to the selected browser or marketplace. Tasks and messages remain in temporary app memory.",
                        fontSize = 11.sp,
                        lineHeight = 16.sp,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }

            Spacer(Modifier.height(8.dp))
            Text(
                "KURO • Free-first • Privacy-first • Human-controlled",
                modifier = Modifier.fillMaxWidth(),
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                fontSize = 10.sp,
                textAlign = TextAlign.Center,
            )
        }
    }
}

@Composable
private fun PermissionLine(title: String, detail: String) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.Top,
    ) {
        Text(title, fontWeight = FontWeight.Medium, fontSize = 13.sp)
        Spacer(Modifier.width(12.dp))
        Text(
            detail,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            fontSize = 11.sp,
            maxLines = 2,
            overflow = TextOverflow.Ellipsis,
            modifier = Modifier.weight(1f),
            textAlign = TextAlign.End,
        )
    }
}
