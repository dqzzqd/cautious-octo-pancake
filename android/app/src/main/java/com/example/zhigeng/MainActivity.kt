package com.example.zhigeng

import android.content.Intent
import android.os.Bundle
import android.speech.RecognizerIntent
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.History
import androidx.compose.material.icons.filled.Home
import androidx.compose.material.icons.filled.Mic
import androidx.compose.material.icons.filled.Person
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.AssistChip
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.health.connect.client.PermissionController
import androidx.lifecycle.viewmodel.compose.viewModel
import com.example.zhigeng.data.ActionOption
import com.example.zhigeng.data.HealthRepository
import com.example.zhigeng.data.HealthSummary
import com.example.zhigeng.data.SymptomItem
import com.example.zhigeng.ui.AppViewModel
import com.example.zhigeng.ui.UiState

private val Rose = Color(0xFFDD5D64)
private val RoseDark = Color(0xFFBE3F49)
private val RoseContainer = Color(0xFFFDE9E6)
private val Ink = Color(0xFF302524)
private val InkSoft = Color(0xFF6F5957)
private val Muted = Color(0xFF8F7774)
private val Bg = Color(0xFFFFF5F1)

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            ZhigengTheme {
                ZhigengApp()
            }
        }
    }
}

@Composable
private fun ZhigengTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = lightColorScheme(
            primary = Rose,
            onPrimary = Color.White,
            primaryContainer = RoseContainer,
            onPrimaryContainer = RoseDark,
            background = Bg,
            surface = Color(0xFFFFFDFC),
            onSurface = Ink,
            onSurfaceVariant = InkSoft,
        ),
        content = content,
    )
}

@Composable
private fun ZhigengApp(vm: AppViewModel = viewModel()) {
    val state by vm.state.collectAsState()
    var tab by rememberSaveable { mutableStateOf("home") }

    LaunchedEffect(tab) {
        if (tab == "history") vm.refresh()
    }

    if (!state.agreed && state.ready) {
        AlertDialog(
            onDismissRequest = {},
            title = { Text("知更智护") },
            text = {
                Text("陪你把更年期里说不清、记不住、难坚持的事，变成每天一件小事。\n\n记录只用于整理状态，不是医疗诊断；你可以随时删除数据。")
            },
            confirmButton = {
                Button(onClick = { vm.agree() }) { Text("同意并开始") }
            },
        )
    }

    Scaffold(
        containerColor = Bg,
        bottomBar = {
            NavigationBar(containerColor = Color(0xFFFFFDFC)) {
                NavigationBarItem(
                    selected = tab == "home",
                    onClick = { tab = "home" },
                    icon = { Icon(Icons.Default.Home, contentDescription = null) },
                    label = { Text("今天") },
                )
                NavigationBarItem(
                    selected = tab == "history",
                    onClick = { tab = "history" },
                    icon = { Icon(Icons.Default.History, contentDescription = null) },
                    label = { Text("历史") },
                )
                NavigationBarItem(
                    selected = tab == "me",
                    onClick = { tab = "me" },
                    icon = { Icon(Icons.Default.Person, contentDescription = null) },
                    label = { Text("我的") },
                )
            }
        },
    ) { padding ->
        Column(
            modifier = Modifier
                .padding(padding)
                .fillMaxSize()
                .verticalScroll(rememberScrollState())
                .padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            when (tab) {
                "home" -> HomeContent(state, vm)
                "history" -> HistoryContent(state, vm)
                "me" -> MeContent(state, vm)
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun HomeContent(state: UiState, vm: AppViewModel) {
    var input by rememberSaveable { mutableStateOf("") }

    val speechLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) { result ->
        val text = result.data?.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)?.firstOrNull()
        if (!text.isNullOrBlank()) {
            input = text
        } else {
            vm.setMessage("没有识别到语音内容")
        }
    }

    Text("知更智护 · 今日陪伴", color = RoseDark, fontSize = 12.sp, fontWeight = FontWeight.SemiBold)
    Text("今天", fontSize = 26.sp, fontWeight = FontWeight.Bold)

    SummaryGrid(state.summary)

    state.pendingActionTitle?.let { title ->
        Card(Modifier.fillMaxWidth(), shape = RoundedCornerShape(20.dp)) {
            Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("上次做的那件事，后来怎么样？", fontWeight = FontWeight.Bold, fontSize = 16.sp)
                Text(title, color = InkSoft, fontSize = 13.sp)
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    listOf("好一些了", "没变化", "更不舒服").forEach { feeling ->
                        OutlinedButton(onClick = { vm.submitPendingFeedback(feeling) }) {
                            Text(feeling, fontSize = 12.sp)
                        }
                    }
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedButton(onClick = { vm.dismissPromptToday() }) { Text("今天不再问", fontSize = 12.sp) }
                    OutlinedButton(onClick = { vm.setPromptEnabled(false) }) { Text("关闭这个提醒", fontSize = 12.sp) }
                }
            }
        }
    }

    Card(Modifier.fillMaxWidth(), shape = RoundedCornerShape(20.dp)) {
        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Text("今天感觉怎么样？", fontWeight = FontWeight.Bold, fontSize = 17.sp)
            Text("说一句就好，我帮你整理成记录。", color = InkSoft, fontSize = 13.sp)
            Row(verticalAlignment = Alignment.CenterVertically) {
                OutlinedTextField(
                    value = input,
                    onValueChange = { input = it },
                    modifier = Modifier.weight(1f),
                    placeholder = { Text("比如：昨晚热醒三次，今天很累") },
                    singleLine = true,
                )
                IconButton(onClick = {
                    val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
                        putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                        putExtra(RecognizerIntent.EXTRA_LANGUAGE, "zh-CN")
                    }
                    try {
                        speechLauncher.launch(intent)
                    } catch (e: Exception) {
                        vm.setMessage("当前设备不支持语音识别，请直接输入")
                    }
                }) {
                    Icon(Icons.Default.Mic, contentDescription = "语音输入", tint = Rose)
                }
            }
            Button(
                onClick = {
                    vm.sendText(input)
                    input = ""
                },
                modifier = Modifier.fillMaxWidth(),
            ) { Text("记录") }
            FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                AssistChip(onClick = { vm.sendText("昨晚热醒三次，今天很累，心情有点烦躁") }, label = { Text("热醒三次") })
                AssistChip(onClick = { vm.sendText("今天有点潮热，出汗") }, label = { Text("潮热") })
                AssistChip(onClick = { vm.sendText("最近睡不着，心情烦躁") }, label = { Text("睡不着") })
            }
        }
    }

    state.confirmFields?.let { fields ->
        ConfirmCard(
            fields = fields,
            onConfirm = { vm.confirmSymptoms(it) },
            onCancel = { vm.setMessage("请重新描述今天哪里不舒服") },
        )
    }

    state.safetyTitle?.let { title ->
        Card(
            Modifier.fillMaxWidth(),
            shape = RoundedCornerShape(20.dp),
            colors = CardDefaults.cardColors(containerColor = Color(0xFFFFF2F0)),
        ) {
            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                Text(title, color = Color(0xFFA62F39), fontWeight = FontWeight.Bold, fontSize = 17.sp)
                Text(state.safetyMessage ?: "", color = Color(0xFF7E3037), fontSize = 14.sp)
            }
        }
    }

    if (state.options.isNotEmpty()) {
        Card(Modifier.fillMaxWidth(), shape = RoundedCornerShape(20.dp)) {
            Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("今天可以先做一件小事", fontWeight = FontWeight.Bold, fontSize = 17.sp)
                state.message?.let { Text(it, color = InkSoft, fontSize = 13.sp) }
                state.observations.forEach { Text("• $it", color = InkSoft, fontSize = 13.sp) }
                state.options.forEach { option ->
                    OptionCard(option) { vm.selectOption(option) }
                }
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    listOf("太累了", "没时间", "不想出门", "换一个").forEach { reason ->
                        OutlinedButton(onClick = { vm.negotiate(reason) }) { Text(reason, fontSize = 12.sp) }
                    }
                }
            }
        }
    }

    state.selectedOption?.let { option ->
        Card(Modifier.fillMaxWidth(), shape = RoundedCornerShape(20.dp)) {
            Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(option.title, fontWeight = FontWeight.Bold, fontSize = 17.sp)
                option.instructions?.forEach { Text("• $it", fontSize = 13.sp, color = InkSoft) }
                if (!state.showFeedback) {
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Button(onClick = { vm.recordStatus("completed") }) { Text("已完成") }
                        OutlinedButton(onClick = { vm.recordStatus("partial") }) { Text("做了一部分") }
                        OutlinedButton(onClick = { vm.recordStatus("not_done") }) { Text("没做") }
                    }
                } else {
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        listOf("好一些了", "没变化", "更不舒服").forEach { feeling ->
                            OutlinedButton(onClick = { vm.sendFeedback(feeling) }) { Text(feeling, fontSize = 12.sp) }
                        }
                    }
                }
            }
        }
    }

    if (state.options.isEmpty()) {
        state.message?.let { message ->
            Card(Modifier.fillMaxWidth(), shape = RoundedCornerShape(20.dp)) {
                Text(message, Modifier.padding(14.dp), fontSize = 14.sp, color = Ink)
            }
        }
    }
}

@Composable
private fun SummaryGrid(summary: HealthSummary?) {
    val fields = summary?.fields ?: emptyMap()
    val sources = summary?.metricSource ?: emptyMap()
    val items = listOf(
        Triple("睡眠", "sleep_hours", "小时"),
        Triple("静息心率", "resting_hr", "次/分"),
        Triple("步数", "steps", "步"),
        Triple("潮热", "hot_flash_count", "次"),
    )
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        items.chunked(2).forEach { pair ->
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                pair.forEach { (label, key, unit) ->
                    val value = formatNumber(fields[key])
                    val source = sourceLabel(sources[key]?.sourceType)
                    Card(Modifier.weight(1f), shape = RoundedCornerShape(18.dp)) {
                        Column(Modifier.padding(12.dp)) {
                            Text(label, color = InkSoft, fontSize = 12.sp)
                            Text(
                                if (value == null) "–" else "$value $unit",
                                fontSize = 18.sp,
                                fontWeight = FontWeight.Bold,
                            )
                            Text(source, color = Muted, fontSize = 10.sp)
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun ConfirmCard(
    fields: Map<String, Any>,
    onConfirm: (Map<String, Any>) -> Unit,
    onCancel: () -> Unit,
) {
    var night by remember(fields) { mutableStateOf(numberText(fields["night_awakenings"])) }
    var hot by remember(fields) { mutableStateOf(numberText(fields["hot_flash_count"])) }
    Card(Modifier.fillMaxWidth(), shape = RoundedCornerShape(20.dp)) {
        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text("我理解的是这样，对吗？", fontWeight = FontWeight.Bold, fontSize = 17.sp)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedTextField(
                    value = night,
                    onValueChange = { night = it },
                    label = { Text("夜醒次数") },
                    modifier = Modifier.weight(1f),
                    singleLine = true,
                )
                OutlinedTextField(
                    value = hot,
                    onValueChange = { hot = it },
                    label = { Text("潮热次数") },
                    modifier = Modifier.weight(1f),
                    singleLine = true,
                )
            }
            Text(fieldSummary(fields), color = InkSoft, fontSize = 13.sp)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(onClick = {
                    val updated = fields.toMutableMap()
                    night.toIntOrNull()?.let { updated["night_awakenings"] = it }
                    hot.toIntOrNull()?.let {
                        updated["hot_flash_count"] = it
                        updated["hot_flash"] = true
                    }
                    onConfirm(updated)
                }) { Text("确认记录") }
                OutlinedButton(onClick = onCancel) { Text("重新说") }
            }
        }
    }
}

@Composable
private fun OptionCard(option: ActionOption, onSelect: () -> Unit) {
    Card(
        Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(16.dp),
        colors = CardDefaults.cardColors(containerColor = Color(0xFFFFFDFC)),
    ) {
        Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Text(option.title, fontWeight = FontWeight.SemiBold, fontSize = 15.sp)
            option.summary?.let { Text(it, color = InkSoft, fontSize = 13.sp) }
            option.why?.let { Text(it, color = RoseDark, fontSize = 12.sp) }
            Text(
                "${option.durationMin ?: 2} 分钟 · 依据：${option.evidenceTitle ?: "知识库"}",
                color = Muted,
                fontSize = 11.sp,
            )
            OutlinedButton(onClick = onSelect) { Text("选这个") }
        }
    }
}

@Composable
private fun HistoryContent(state: UiState, vm: AppViewModel) {
    Text("近 7 天", fontWeight = FontWeight.Bold, fontSize = 17.sp)
    val trend = state.timeline?.trend.orEmpty()
    if (trend.isEmpty()) {
        Text("还没有数据", color = InkSoft, fontSize = 13.sp)
    }
    trend.forEach { day ->
        Card(Modifier.fillMaxWidth(), shape = RoundedCornerShape(16.dp)) {
            Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Text(day.date, fontSize = 12.sp, color = InkSoft)
                LinearProgressIndicator(
                    progress = { ((day.sleepHours ?: 0.0) / 10.0).toFloat().coerceIn(0f, 1f) },
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(8.dp),
                    color = Rose,
                )
                Text(
                    "睡眠 ${day.sleepHours ?: "–"}h · 夜醒 ${day.nightAwakenings ?: "–"} 次 · 潮热 ${day.hotFlashCount ?: "–"} 次",
                    fontSize = 12.sp,
                    color = Ink,
                )
            }
        }
    }

    val symptoms = state.timeline?.symptoms.orEmpty()
    val actions = state.timeline?.actions.orEmpty()
    if (symptoms.isNotEmpty() || actions.isNotEmpty()) {
        Text("记录", fontWeight = FontWeight.Bold, fontSize = 17.sp)
        actions.take(15).forEach { action ->
            Card(Modifier.fillMaxWidth(), shape = RoundedCornerShape(14.dp)) {
                Text(
                    "行动：${action.title ?: ""}（${statusLabel(action.status)}）",
                    Modifier.padding(10.dp),
                    fontSize = 13.sp,
                )
            }
        }
        symptoms.take(15).forEach { symptom ->
            Card(Modifier.fillMaxWidth(), shape = RoundedCornerShape(14.dp)) {
                Text(symptomText(symptom), Modifier.padding(10.dp), fontSize = 13.sp)
            }
        }
    }

    Button(onClick = { vm.loadWeeklyReport() }, modifier = Modifier.fillMaxWidth()) {
        Text("生成本周报告")
    }
    state.weeklyReport?.let { text ->
        Card(Modifier.fillMaxWidth(), shape = RoundedCornerShape(16.dp)) {
            Text(text, Modifier.padding(12.dp), fontSize = 12.sp, color = Ink)
        }
    }
    Button(onClick = { vm.loadDoctorSummary() }, modifier = Modifier.fillMaxWidth()) {
        Text("生成就医摘要（近 14 天）")
    }
    state.doctorSummary?.let { text ->
        Card(Modifier.fillMaxWidth(), shape = RoundedCornerShape(16.dp)) {
            Text(text, Modifier.padding(12.dp), fontSize = 12.sp, color = Ink)
        }
    }
}

@Composable
private fun MeContent(state: UiState, vm: AppViewModel) {
    val context = LocalContext.current
    val healthRepo = remember { HealthRepository(context) }
    val permissionLauncher = rememberLauncherForActivityResult(
        PermissionController.createRequestPermissionResultContract()
    ) { granted ->
        if (granted.containsAll(healthRepo.permissions)) {
            vm.importHealth()
        } else {
            vm.setMessage("未授权健康数据，可继续手动记录")
        }
    }

    Card(Modifier.fillMaxWidth(), shape = RoundedCornerShape(20.dp)) {
        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text("数据与隐私", fontWeight = FontWeight.Bold, fontSize = 17.sp)
            Text("后端：${state.apiBase}", color = InkSoft, fontSize = 12.sp)
            var apiInput by remember(state.apiBase) { mutableStateOf(state.apiBase) }
            OutlinedTextField(
                value = apiInput,
                onValueChange = { apiInput = it },
                label = { Text("后端地址") },
                modifier = Modifier.fillMaxWidth(),
                singleLine = true,
            )
            OutlinedButton(onClick = { vm.setApiBase(apiInput) }, modifier = Modifier.fillMaxWidth()) {
                Text("保存后端地址")
            }
            OutlinedButton(
                onClick = { vm.setPromptEnabled(!state.promptEnabled) },
                modifier = Modifier.fillMaxWidth(),
            ) { Text(if (state.promptEnabled) "询问上次感受：开" else "询问上次感受：关") }
            OutlinedButton(onClick = { vm.exportData() }, modifier = Modifier.fillMaxWidth()) { Text("导出 JSON") }
            state.exportText?.let { text ->
                Button(
                    onClick = {
                        val intent = Intent(Intent.ACTION_SEND).apply {
                            type = "text/plain"
                            putExtra(Intent.EXTRA_TEXT, text)
                        }
                        context.startActivity(Intent.createChooser(intent, "分享导出内容"))
                    },
                    modifier = Modifier.fillMaxWidth(),
                ) { Text("分享 JSON") }
            }
            Button(onClick = { vm.seedDemo() }, modifier = Modifier.fillMaxWidth()) { Text("填充演示数据") }
            OutlinedButton(
                onClick = {
                    if (!healthRepo.isAvailable()) {
                        vm.setMessage("此设备不支持 Health Connect，可继续手动记录")
                    } else {
                        permissionLauncher.launch(healthRepo.permissions)
                    }
                },
                modifier = Modifier.fillMaxWidth(),
            ) { Text("读取健康数据（Health Connect）") }
            OutlinedButton(onClick = { vm.deleteAll() }, modifier = Modifier.fillMaxWidth()) { Text("删除全部数据") }
        }
    }

    Card(Modifier.fillMaxWidth(), shape = RoundedCornerShape(20.dp)) {
        Column(Modifier.padding(14.dp)) {
            Text("说明", fontWeight = FontWeight.Bold, fontSize = 17.sp)
            Spacer(Modifier.height(6.dp))
            Text(
                "设备测量、手机估计、用户自报和模拟数据会分别标注。本产品不提供诊断、处方或药物剂量建议；如有急症请及时就医。",
                color = InkSoft,
                fontSize = 13.sp,
            )
        }
    }
}

private fun numberText(value: Any?): String = when (value) {
    is Number -> {
        val d = value.toDouble()
        if (d % 1.0 == 0.0) d.toInt().toString() else d.toString()
    }
    null -> ""
    else -> value.toString()
}

private fun formatNumber(value: Any?): String? = when (value) {
    is Number -> {
        val d = value.toDouble()
        if (d % 1.0 == 0.0) d.toInt().toString() else d.toString()
    }
    null -> null
    else -> value.toString()
}

private fun sourceLabel(type: String?): String = when (type) {
    "device_measurement" -> "设备测量"
    "phone_estimate" -> "手机估计"
    "user_report" -> "用户自报"
    "simulated_demo" -> "模拟数据"
    "rule_engine" -> "规则引擎"
    "llm_generated" -> "模型生成"
    else -> "暂无数据"
}

private fun fieldSummary(fields: Map<String, Any>): String {
    val parts = mutableListOf<String>()
    (fields["night_awakenings"] as? Number)?.toInt()?.let { parts.add("夜醒 $it 次") }
    (fields["hot_flash_count"] as? Number)?.toInt()?.let { parts.add("潮热 $it 次") }
    if (fields["night_sweats"] == true) parts.add("盗汗")
    if (fields["insomnia"] == true) parts.add("睡不好")
    (fields["fatigue"] as? String)?.let {
        val map = mapOf("low" to "轻微", "moderate" to "中等", "high" to "明显")
        parts.add("疲劳：" + map.getOrDefault(it, it))
    }
    (fields["mood"] as? String)?.let { parts.add("心情：$it") }
    (fields["energy"] as? String)?.let { parts.add("精力：$it") }
    return parts.joinToString("、").ifEmpty { "未识别到具体症状" }
}

private fun statusLabel(status: String?): String = when (status) {
    "selected" -> "已选择"
    "completed" -> "已完成"
    "partial" -> "做了一部分"
    "not_done" -> "没做"
    else -> status ?: ""
}

private fun symptomText(item: SymptomItem): String {
    val p = item.payload ?: emptyMap()
    val parts = mutableListOf<String>()
    (p["night_awakenings"] as? Number)?.toInt()?.let { parts.add("夜醒 $it 次") }
    (p["hot_flash_count"] as? Number)?.toInt()?.let { parts.add("潮热 $it 次") }
    if (p["night_sweats"] == true) parts.add("盗汗")
    if (p["insomnia"] == true) parts.add("睡不好")
    (p["mood"] as? String)?.let { parts.add("心情：$it") }
    return parts.joinToString("、").ifEmpty { item.rawText ?: "症状记录" }
}
