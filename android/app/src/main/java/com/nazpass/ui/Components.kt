@file:Suppress("DEPRECATION")

package com.nazpass.ui

import androidx.compose.foundation.ScrollState
import androidx.compose.material.icons.outlined.Visibility
import androidx.compose.material.icons.outlined.VisibilityOff
import androidx.compose.foundation.BorderStroke
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.ArrowDropDown
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.text.TextLayoutResult
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.LocalSaveableStateRegistry
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.pointer.PointerEventPass
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.*
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import androidx.compose.ui.window.SecureFlagPolicy
import com.nazpass.engine.nameHasText

private const val PRIMARY_CLIP_ITEM_INDEX = 0
private const val MULTILINE_ROWS = 4
private const val SINGLE_LINE_ROWS = 1

private fun ClipEntry?.primaryText(): String? {
    val clipData = this?.clipData ?: return null
    return if (clipData.itemCount > PRIMARY_CLIP_ITEM_INDEX) {
        clipData.getItemAt(PRIMARY_CLIP_ITEM_INDEX).text?.toString()
    } else null
}

@Composable
internal fun PrivateContent(session: VaultSession, content: @Composable () -> Unit) {
    val old = LocalClipboardManager.current
    val modern = LocalClipboard.current
    val secure = session.clipboard
    val epoch = session.generation
    val active = remember(session, epoch) { { session.generation == epoch && session.touch() } }
    val clipboard = remember(modern, active) {
        object : Clipboard by modern {
            override suspend fun setClipEntry(clipEntry: ClipEntry?) {
                if (active()) clipEntry.primaryText()?.let(secure::copy)
            }
        }
    }
    val legacy = remember(old, active) {
        object : androidx.compose.ui.platform.ClipboardManager by old {
            override fun setText(annotatedString: AnnotatedString) {
                if (active()) secure.copy(annotatedString.text)
            }
            override fun setClip(clipEntry: ClipEntry?) {
                if (active()) clipEntry.primaryText()?.let(secure::copy)
            }
        }
    }
    CompositionLocalProvider(LocalSaveableStateRegistry provides null, LocalClipboard provides clipboard,
        LocalClipboardManager provides legacy, LocalTouch provides active, content = content)
}

internal val LocalTouch = staticCompositionLocalOf<() -> Boolean> { { true } }

internal fun Modifier.trackTouch(touch: () -> Boolean) = pointerInput(touch) {
    awaitPointerEventScope {
        while (true) {
            awaitPointerEvent(PointerEventPass.Initial)
            touch()
        }
    }
}

@Composable
internal fun Field(
    label: String,
    value: String,
    change: (String) -> Unit,
    secret: Boolean = false,
    multiline: Boolean = false,
    number: Boolean = false,
    readOnly: Boolean = false,
    revealOnOpen: Boolean = false,
    enabled: Boolean = true,
    fieldModifier: Modifier = Modifier,
) {
    val touch = LocalTouch.current
    val colors = MaterialTheme.colorScheme
    val fieldColors = OutlinedTextFieldDefaults.colors(
        focusedContainerColor = colors.surfaceContainerLowest,
        unfocusedContainerColor = colors.surfaceContainerLowest,
    )
    val options = KeyboardOptions(autoCorrectEnabled = false, keyboardType = when {
        secret -> KeyboardType.Password
        number -> KeyboardType.Number
        else -> KeyboardType.Text
    })
    val modifier = fieldModifier.fillMaxWidth().semantics { contentDescription = label }
    val minLines = if (multiline) MULTILINE_ROWS else SINGLE_LINE_ROWS
    if (!secret && !revealOnOpen) {
        OutlinedTextField(value, { if (touch()) change(it) }, modifier, label = { Text(label) },
            shape = MaterialTheme.shapes.small, colors = fieldColors,
            enabled = enabled, readOnly = readOnly, singleLine = !multiline, minLines = minLines, keyboardOptions = options)
        return
    }

    var visible by remember { mutableStateOf(false) }
    var interrupted by remember { mutableStateOf(false) }
    var layout by remember { mutableStateOf<TextLayoutResult?>(null) }
    val interaction = remember { MutableInteractionSource() }
    val transformation = if (secret && !visible) PasswordVisualTransformation() else VisualTransformation.None
    val style = MaterialTheme.typography.bodyLarge.copy(color = colors.onSurface)
    val showReveal = if (secret) visible else revealOnOpen
    val elapsed = rememberRevealElapsed(showReveal && !interrupted, value.isNotEmpty())
    BasicTextField(value, {
        if (touch()) {
            interrupted = true
            change(it)
        }
    }, modifier.defaultMinSize(minWidth = OutlinedTextFieldDefaults.MinWidth, minHeight = OutlinedTextFieldDefaults.MinHeight)
        .onFocusChanged { if (it.isFocused && !readOnly) interrupted = true },
        enabled = enabled, readOnly = readOnly, singleLine = !multiline, minLines = minLines, visualTransformation = transformation,
        textStyle = style, keyboardOptions = options, interactionSource = interaction,
        onTextLayout = { layout = it }, cursorBrush = SolidColor(colors.primary),
        decorationBox = { inner ->
            OutlinedTextFieldDefaults.DecorationBox(
                value, { Box(Modifier.revealText(value, style, elapsed, { layout }, showReveal && !interrupted)) { inner() } },
                enabled = enabled, singleLine = !multiline, visualTransformation = transformation,
                interactionSource = interaction, label = { Text(label) }, colors = fieldColors,
                trailingIcon = if (secret) ({
                    IconButton({
                        if (touch()) {
                            interrupted = false
                            visible = !visible
                        }
                    }, Modifier.padding(end = tight), enabled = enabled) {
                        Icon(if (visible) Icons.Outlined.VisibilityOff else Icons.Outlined.Visibility,
                            if (visible) Ui.hide else Ui.show)
                    }
                }) else null,
                container = {
                    OutlinedTextFieldDefaults.Container(
                        enabled = enabled, isError = false, interactionSource = interaction,
                        colors = fieldColors, shape = MaterialTheme.shapes.small,
                    )
                },
            )
        })
}

@Composable
internal fun Action(label: String, enabled: Boolean = true, act: () -> Unit) {
    val touch = LocalTouch.current
    OutlinedButton({ if (touch()) act() }, enabled = enabled, shape = MaterialTheme.shapes.small,
        colors = ButtonDefaults.outlinedButtonColors(containerColor = MaterialTheme.colorScheme.surfaceContainerHigh),
        border = panelBorder(), contentPadding = PaddingValues(horizontal = inset, vertical = gap)) { Text(label) }
}

@Composable
internal fun Primary(label: String, enabled: Boolean = true, act: () -> Unit) {
    val touch = LocalTouch.current
    val gradient = LocalPrimaryGradient.current
    val shape = MaterialTheme.shapes.small
    val modifier = Modifier.fillMaxWidth().then(if (enabled) Modifier.background(gradient, shape) else Modifier)
    Button({ if (touch()) act() }, modifier, enabled, shape = shape, colors = ButtonDefaults.buttonColors(
        containerColor = Color.Transparent, contentColor = Color.White)) { Text(label) }
}

@Composable
internal fun Toggle(label: String, value: Boolean, change: (Boolean) -> Unit) {
    val touch = LocalTouch.current
    Row(Modifier.fillMaxWidth().heightIn(min = touchTarget).clip(MaterialTheme.shapes.small)
        .background(MaterialTheme.colorScheme.surfaceContainer).toggleable(value, role = Role.Checkbox) { if (touch()) change(it) }.padding(horizontal = inset),
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(gap)) {
        Checkbox(value, null)
        Text(label, modifier = Modifier.padding(vertical = gap))
    }
}

@Composable
internal fun panelBorder() = BorderStroke(edgeWidth, MaterialTheme.colorScheme.outlineVariant)

@Composable
internal fun Pill(label: String, accent: Boolean = true) {
    val colors = MaterialTheme.colorScheme
    Surface(shape = MaterialTheme.shapes.extraSmall,
        color = if (accent) colors.tertiaryContainer else colors.surfaceContainerHigh,
        contentColor = if (accent) colors.onTertiaryContainer else colors.onSurfaceVariant,
        border = if (accent) BorderStroke(edgeWidth, colors.tertiary) else panelBorder()) {
        Text(label, Modifier.padding(horizontal = gap, vertical = tight), style = MaterialTheme.typography.labelMedium)
    }
}

@Composable
internal fun Pane(modifier: Modifier = Modifier, scroll: ScrollState = rememberScrollState(), content: @Composable ColumnScope.() -> Unit) {
    Surface(modifier, shape = MaterialTheme.shapes.medium, border = panelBorder(), shadowElevation = paneElevation) {
        Column(Modifier.verticalScroll(scroll).padding(gutter),
            verticalArrangement = Arrangement.spacedBy(inset), content = content)
    }
}

@Composable
internal fun Heading(title: String) = Text(title, style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.SemiBold)

@Composable
internal fun SectionTab(label: String, selected: Boolean, modifier: Modifier, select: () -> Unit) {
    val touch = LocalTouch.current
    val colors = MaterialTheme.colorScheme
    Surface(modifier, shape = MaterialTheme.shapes.small, border = panelBorder(),
        color = if (selected) colors.primaryContainer else colors.surfaceContainer) {
        Tab(selected, { if (touch()) select() }, text = { Text(label) },
            selectedContentColor = colors.onPrimaryContainer, unselectedContentColor = colors.onSurfaceVariant)
    }
}

@Composable
internal fun Choice(label: String, value: String, options: List<String>, revealOptions: Boolean = false, choose: (Int) -> Unit) {
    var expanded by remember { mutableStateOf(false) }
    val touch = LocalTouch.current
    Column(verticalArrangement = Arrangement.spacedBy(tight)) {
        Text(label, style = MaterialTheme.typography.labelMedium)
        Box {
            OutlinedButton({ if (touch()) expanded = true }, enabled = options.isNotEmpty(),
                shape = MaterialTheme.shapes.small, border = panelBorder(),
                colors = ButtonDefaults.outlinedButtonColors(containerColor = MaterialTheme.colorScheme.surfaceContainerHigh)) {
                Text(value, Modifier.weight(1f, fill = false))
                Icon(Icons.Outlined.ArrowDropDown, null)
            }
            DropdownMenu(expanded, { if (touch()) expanded = false }, Modifier.trackTouch(touch)) {
                options.forEachIndexed { index, item ->
                    DropdownMenuItem({
                        if (revealOptions) RevealText(item, MaterialTheme.typography.labelLarge) else Text(item)
                    }, {
                        if (touch()) {
                            expanded = false
                            choose(index)
                        }
                    })
                }
            }
        }
    }
}

@Composable
internal fun Sheet(title: String, cancel: () -> Unit, revealTitle: Boolean = false, content: @Composable ColumnScope.() -> Unit) {
    val touch = LocalTouch.current
    val dismiss = { if (touch()) cancel() }
    Dialog(dismiss, properties = DialogProperties(usePlatformDefaultWidth = false, securePolicy = SecureFlagPolicy.SecureOn)) {
        CompositionLocalProvider(LocalSaveableStateRegistry provides null) {
            Box(Modifier.fillMaxSize().trackTouch(touch).safeDrawingPadding().imePadding().padding(gutter),
                contentAlignment = Alignment.Center) {
                Spacer(Modifier.matchParentSize().clickable(remember { MutableInteractionSource() }, indication = null, onClick = dismiss))
                Pane(Modifier.widthIn(max = formWidth).fillMaxWidth()) {
                    if (revealTitle) RevealText(title, MaterialTheme.typography.titleLarge.copy(fontWeight = FontWeight.SemiBold))
                    else Heading(title)
                    HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
                    content()
                    Action(Ui.cancel, act = cancel)
                }
            }
        }
    }
}

@Composable
internal fun NameSheet(title: String, initial: String = "", valid: (String) -> Boolean = { true },
                       cancel: () -> Unit, accept: (String) -> Unit) {
    var value by remember { mutableStateOf(initial) }
    val name = value.trim()
    Sheet(title, cancel) {
        Field(Ui.name, value, { value = it }, revealOnOpen = initial.isNotEmpty())
        Primary(title, nameHasText(name) && valid(name)) { accept(name) }
    }
}
