package com.nazpass.autofill

import android.text.InputType

internal enum class Credential { Identifier, Password }

private val exclude = Regex(
    "search|query|filter|creditcard|card(number|holder|expiry|security|name)|payment|cvc|cvv|cc(num|exp|csc|name)|" +
        "onetime|otp|verificationcode|newpassword|confirmpassword|repeatpassword|postalcode",
)
private val identifier = Regex("username|userid|email|identifier|login|accountname|signin")
private val explicitIdentifier = Regex(
    "\\b((student|school|member|employee)\\s?(id|number|num|no|code)|account\\s?id|user\\s?(id|code|number|num|no)|id\\s?(number|num|no))\\b",
)
private val password = Regex("password|passwd|passcode|pwd")
private val separators = Regex("[^a-z0-9]")
private val camelBoundary = Regex("([a-z])([A-Z])")
private val wordSeparators = Regex("[^a-z0-9]+")
private val textInputs = setOf(null, "", "text", "email", "password", "tel")
private val passwordTypes = setOf(
    InputType.TYPE_TEXT_VARIATION_PASSWORD,
    InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD,
    InputType.TYPE_TEXT_VARIATION_WEB_PASSWORD,
)
private val emailTypes = setOf(InputType.TYPE_TEXT_VARIATION_EMAIL_ADDRESS, InputType.TYPE_TEXT_VARIATION_WEB_EMAIL_ADDRESS)

internal fun credential(
    hints: List<String>,
    html: Map<String, String>,
    inputType: Int,
    id: String?,
    hint: String?,
): Credential? {
    val type = html["type"]?.lowercase()
    val isNumericHtml = type == "number"
    if ((type !in textInputs && !isNumericHtml) || "disabled" in html || "readonly" in html) return null
    val autocomplete = html["autocomplete"].orEmpty().lowercase().split(' ')
    if (autocomplete.any { it.startsWith("cc-") }) return null
    val rawLabels = hints + autocomplete + listOfNotNull(html["name"], html["id"], html["placeholder"], id, hint)
    val labels = rawLabels.map { it.lowercase().replace(separators, "") }
    if (labels.any(exclude::containsMatchIn)) return null
    val words = rawLabels.map { it.replace(camelBoundary, "$1 $2").lowercase().replace(wordSeparators, " ").trim() }
    val explicitId = words.any(explicitIdentifier::containsMatchIn)
    val category = inputType and InputType.TYPE_MASK_CLASS
    val variation = inputType and InputType.TYPE_MASK_VARIATION
    val numericPassword = category == InputType.TYPE_CLASS_NUMBER && variation == InputType.TYPE_NUMBER_VARIATION_PASSWORD
    val numericPlain = isNumericHtml || (category == InputType.TYPE_CLASS_NUMBER && !numericPassword)
    if (numericPlain) return if (explicitId) Credential.Identifier else null
    return when {
        type == "password" || "current-password" in autocomplete || hints.any { it.equals("password", true) } ||
            category == InputType.TYPE_CLASS_TEXT && variation in passwordTypes ||
            numericPassword ->
            Credential.Password
        type == "email" || "username" in autocomplete || "email" in autocomplete || hints.any { identifier.containsMatchIn(it.lowercase()) } ||
            category == InputType.TYPE_CLASS_TEXT && variation in emailTypes || explicitId ->
            Credential.Identifier
        labels.any(password::containsMatchIn) -> Credential.Password
        labels.any { it == "user" || identifier.containsMatchIn(it) } -> Credential.Identifier
        else -> null
    }
}
