package com.hwanshen.phantomshade.ui.components

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Check
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.LocalTextStyle
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.LinkAnnotation
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.TextLinkStyles
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

/**
 * #73 Lightweight Compose Markdown renderer (ported from PhantomCheck PhantomMarkdownText)
 * for bilingual Release Notes and AI Chat responses.
 */
@Composable
fun PhantomMarkdownText(
    markdown: String,
    modifier: Modifier = Modifier,
    color: Color = MaterialTheme.colorScheme.onSurface,
    style: TextStyle = LocalTextStyle.current,
) {
    val blocks = remember(markdown) { parseMarkdownBlocks(markdown) }
    val codeBg = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.7f)
    val inlineCodeBg = MaterialTheme.colorScheme.surfaceVariant
    val linkColor = MaterialTheme.colorScheme.primary
    val quoteBarColor = MaterialTheme.colorScheme.primary.copy(alpha = 0.65f)
    val quoteBg = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.35f)
    val uriHandler = LocalUriHandler.current

    val openUrl: (String) -> Unit = remember(uriHandler) {
        { url ->
            runCatching { uriHandler.openUri(url) }
        }
    }

    Column(
        modifier = modifier,
        verticalArrangement = Arrangement.spacedBy(4.dp),
    ) {
        blocks.forEach { block ->
            when (block) {
                is MdBlock.Heading -> {
                    val headingStyle = when (block.level) {
                        1 -> MaterialTheme.typography.titleMedium
                        2 -> MaterialTheme.typography.titleSmall
                        else -> MaterialTheme.typography.bodyLarge
                    }.copy(fontWeight = FontWeight.Bold, color = color)
                    Text(
                        text = parseInlineMarkdown(block.text, inlineCodeBg, linkColor, openUrl),
                        style = headingStyle,
                    )
                }
                is MdBlock.Bullet -> {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(start = (block.indentLevel * 16).dp),
                    ) {
                        Text(
                            text = block.marker,
                            style = style.copy(color = color, fontWeight = FontWeight.Bold),
                        )
                        Spacer(Modifier.width(6.dp))
                        Text(
                            text = parseInlineMarkdown(block.text, inlineCodeBg, linkColor, openUrl),
                            style = style.copy(color = color),
                            modifier = Modifier.weight(1f),
                        )
                    }
                }
                is MdBlock.TaskItem -> {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(start = (block.indentLevel * 16).dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Box(
                            modifier = Modifier
                                .size(15.dp)
                                .clip(RoundedCornerShape(4.dp))
                                .background(
                                    if (block.checked) MaterialTheme.colorScheme.primary.copy(alpha = 0.2f)
                                    else Color.Transparent,
                                )
                                .border(
                                    width = 1.2.dp,
                                    color = if (block.checked) MaterialTheme.colorScheme.primary else color.copy(alpha = 0.6f),
                                    shape = RoundedCornerShape(4.dp),
                                ),
                            contentAlignment = Alignment.Center,
                        ) {
                            if (block.checked) {
                                Icon(
                                    imageVector = Icons.Rounded.Check,
                                    contentDescription = null,
                                    tint = MaterialTheme.colorScheme.primary,
                                    modifier = Modifier.size(11.dp),
                                )
                            }
                        }
                        Spacer(Modifier.width(6.dp))
                        Text(
                            text = parseInlineMarkdown(block.text, inlineCodeBg, linkColor, openUrl),
                            style = style.copy(
                                color = if (block.checked) color.copy(alpha = 0.7f) else color,
                                textDecoration = if (block.checked) TextDecoration.LineThrough else TextDecoration.None,
                            ),
                            modifier = Modifier.weight(1f),
                        )
                    }
                }
                is MdBlock.Blockquote -> {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .height(IntrinsicSize.Min)
                            .clip(RoundedCornerShape(topEnd = 10.dp, bottomEnd = 10.dp))
                            .background(quoteBg),
                    ) {
                        Box(
                            modifier = Modifier
                                .width(3.5.dp)
                                .fillMaxHeight()
                                .clip(RoundedCornerShape(2.dp))
                                .background(quoteBarColor),
                        )
                        Text(
                            text = parseInlineMarkdown(block.text, inlineCodeBg, linkColor, openUrl),
                            style = style.copy(color = color.copy(alpha = 0.90f)),
                            modifier = Modifier
                                .weight(1f)
                                .padding(horizontal = 12.dp, vertical = 8.dp),
                        )
                    }
                }
                is MdBlock.Divider -> {
                    HorizontalDivider(
                        modifier = Modifier.padding(vertical = 4.dp),
                        color = color.copy(alpha = 0.22f),
                    )
                }
                is MdBlock.CodeBlock -> {
                    Text(
                        text = block.code,
                        style = style.copy(
                            fontFamily = FontFamily.Monospace,
                            fontSize = 12.sp,
                            color = color,
                        ),
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(12.dp))
                            .background(codeBg)
                            .border(1.dp, color.copy(alpha = 0.12f), RoundedCornerShape(12.dp))
                            .padding(12.dp),
                    )
                }
                is MdBlock.Paragraph -> {
                    Text(
                        text = parseInlineMarkdown(block.text, inlineCodeBg, linkColor, openUrl),
                        style = style.copy(color = color),
                    )
                }
            }
        }
    }
}

private sealed interface MdBlock {
    data class Heading(val level: Int, val text: String) : MdBlock
    data class Bullet(val marker: String, val text: String, val indentLevel: Int = 0) : MdBlock
    data class TaskItem(val checked: Boolean, val text: String, val indentLevel: Int = 0) : MdBlock
    data class Blockquote(val text: String) : MdBlock
    data object Divider : MdBlock
    data class CodeBlock(val code: String) : MdBlock
    data class Paragraph(val text: String) : MdBlock
}

private val DIVIDER_LINE_REGEX = Regex("""^([-*_])(?:\s*\1){2,}\s*$""")
private val TASK_LINE_REGEX = Regex("""^(\s*)[-*+]\s+\[([ xX])]\s+(.*)$""")
private val ORDERED_LIST_REGEX = Regex("""^(\s*)(\d+\.)\s+(.*)$""")
private val UNORDERED_LIST_REGEX = Regex("""^(\s*)[-*+•]\s+(.*)$""")

private fun leadingIndentLevel(rawLine: String): Int {
    var spaces = 0
    for (ch in rawLine) {
        when (ch) {
            ' ' -> spaces++
            '\t' -> spaces += 2
            else -> break
        }
    }
    return if (spaces >= 2) 1 else 0
}

private fun parseMarkdownBlocks(raw: String): List<MdBlock> {
    val lines = raw.replace("\r\n", "\n").split("\n")
    val result = mutableListOf<MdBlock>()
    var inCode = false
    val codeBuf = StringBuilder()

    var i = 0
    while (i < lines.size) {
        val line = lines[i]
        val trimmed = line.trim()

        if (trimmed.startsWith("```")) {
            if (inCode) {
                result.add(MdBlock.CodeBlock(codeBuf.toString().trimEnd()))
                codeBuf.clear()
                inCode = false
            } else {
                inCode = true
            }
            i++
            continue
        }
        if (inCode) {
            codeBuf.appendLine(line)
            i++
            continue
        }
        if (trimmed.isEmpty()) {
            i++
            continue
        }
        if (trimmed.startsWith(">")) {
            val quoteLines = mutableListOf<String>()
            var j = i
            while (j < lines.size) {
                val qt = lines[j].trim()
                if (!qt.startsWith(">")) break
                quoteLines.add(qt.removePrefix(">").trimStart())
                j++
            }
            result.add(MdBlock.Blockquote(quoteLines.joinToString("\n")))
            i = j
            continue
        }
        if (DIVIDER_LINE_REGEX.matches(trimmed)) {
            result.add(MdBlock.Divider)
            i++
            continue
        }
        val taskMatch = TASK_LINE_REGEX.matchEntire(line)
        if (taskMatch != null) {
            val indent = leadingIndentLevel(line)
            val checked = taskMatch.groupValues[2].equals("x", ignoreCase = true)
            result.add(MdBlock.TaskItem(checked, taskMatch.groupValues[3].trim(), indent))
            i++
            continue
        }
        when {
            trimmed.startsWith("### ") -> {
                result.add(MdBlock.Heading(3, trimmed.removePrefix("### ").trim()))
                i++
                continue
            }
            trimmed.startsWith("## ") -> {
                result.add(MdBlock.Heading(2, trimmed.removePrefix("## ").trim()))
                i++
                continue
            }
            trimmed.startsWith("# ") -> {
                result.add(MdBlock.Heading(1, trimmed.removePrefix("# ").trim()))
                i++
                continue
            }
        }
        val ulMatch = UNORDERED_LIST_REGEX.matchEntire(line)
        if (ulMatch != null) {
            val indent = leadingIndentLevel(line)
            val marker = if (indent > 0) "◦" else "•"
            result.add(MdBlock.Bullet(marker, ulMatch.groupValues[2].trim(), indent))
            i++
            continue
        }
        val olMatch = ORDERED_LIST_REGEX.matchEntire(line)
        if (olMatch != null) {
            val indent = leadingIndentLevel(line)
            result.add(MdBlock.Bullet(olMatch.groupValues[2], olMatch.groupValues[3].trim(), indent))
            i++
            continue
        }
        result.add(MdBlock.Paragraph(trimmed))
        i++
    }
    if (inCode && codeBuf.isNotEmpty()) {
        result.add(MdBlock.CodeBlock(codeBuf.toString().trimEnd()))
    }
    return result
}

private fun parseInlineMarkdown(
    text: String,
    codeBg: Color,
    linkColor: Color,
    onOpenUrl: (String) -> Unit,
): AnnotatedString = buildAnnotatedString {
    var i = 0
    while (i < text.length) {
        if (i + 1 < text.length && text[i] == '*' && text[i + 1] == '*') {
            val end = text.indexOf("**", startIndex = i + 2)
            if (end > i + 2) {
                pushStyle(SpanStyle(fontWeight = FontWeight.Bold))
                append(text.substring(i + 2, end))
                pop()
                i = end + 2
                continue
            }
        }
        if (i + 1 < text.length && text[i] == '~' && text[i + 1] == '~') {
            val end = text.indexOf("~~", startIndex = i + 2)
            if (end > i + 2) {
                pushStyle(SpanStyle(textDecoration = TextDecoration.LineThrough))
                append(text.substring(i + 2, end))
                pop()
                i = end + 2
                continue
            }
        }
        if (text[i] == '`') {
            val end = text.indexOf('`', startIndex = i + 1)
            if (end > i + 1) {
                pushStyle(SpanStyle(fontFamily = FontFamily.Monospace, background = codeBg))
                append(text.substring(i + 1, end))
                pop()
                i = end + 1
                continue
            }
        }
        if (text[i] == '[') {
            val closeBracket = text.indexOf(']', startIndex = i + 1)
            if (closeBracket > i + 1 && closeBracket + 1 < text.length && text[closeBracket + 1] == '(') {
                val closeParen = text.indexOf(')', startIndex = closeBracket + 2)
                if (closeParen > closeBracket + 2) {
                    val label = text.substring(i + 1, closeBracket)
                    val url = text.substring(closeBracket + 2, closeParen).trim()
                    val isWebUrl = url.startsWith("http://", ignoreCase = true) ||
                        url.startsWith("https://", ignoreCase = true)
                    if (isWebUrl) {
                        pushLink(
                            LinkAnnotation.Url(
                                url = url,
                                styles = TextLinkStyles(
                                    style = SpanStyle(color = linkColor, textDecoration = TextDecoration.Underline),
                                ),
                                linkInteractionListener = { onOpenUrl(url) },
                            ),
                        )
                        append(label)
                        pop()
                    } else {
                        append(label)
                    }
                    i = closeParen + 1
                    continue
                }
            }
        }
        if (text[i] == '*' && (i + 1 >= text.length || text[i + 1] != '*')) {
            val end = findClosingDelimiter(text, '*', i + 1)
            if (end > i + 1 && text[i + 1] != ' ' && text[end - 1] != ' ') {
                pushStyle(SpanStyle(fontStyle = FontStyle.Italic))
                append(text.substring(i + 1, end))
                pop()
                i = end + 1
                continue
            }
        }
        append(text[i])
        i++
    }
}

private fun findClosingDelimiter(text: String, delimiter: Char, startIndex: Int): Int {
    var idx = startIndex
    while (idx < text.length) {
        if (text[idx] == delimiter) {
            if (idx + 1 < text.length && text[idx + 1] == delimiter) {
                idx += 2
                continue
            }
            return idx
        }
        idx++
    }
    return -1
}
