package com.nazpass.autofill

import android.app.assist.AssistStructure.ViewNode
import android.os.Build.VERSION_CODES.O
import android.text.InputType
import android.view.View
import com.nazpass.engine.uriMatches
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.util.ReflectionHelpers.setField

private const val LOGIN_HOST = "example.org"
private const val ASSIST_BLOCKED_FLAG = 0x00000080

@RunWith(RobolectricTestRunner::class)
class FillFormTest {
    @Test fun hintsAndPackageCase() {
        val login = node("emailAddress")
        val password = node(PASSWORD)
        val form = structure(NATIVE, login, password).fillForm(OWN)!!
        assertEquals(mapOf(login.autofillId to Credential.Identifier, password.autofillId to Credential.Password), form.fields)
        assertTrue(uriMatches("androidapp://$NATIVE", form.target!!))
        assertFalse(uriMatches("androidapp://test.example", form.target))
        assertNull(structure(OWN, login, password).fillForm(OWN))
    }

    @Test fun htmlInputs() {
        for ((attribute, value) in listOf("autocomplete" to LOGIN, "type" to "email", "name" to "identifier", "id" to "user_id")) {
            val login = node { setHtmlInfo(newHtmlInfoBuilder("input")!!.addAttribute(attribute, value).build()) }
            val password = node { setHtmlInfo(newHtmlInfoBuilder("input")!!.addAttribute("type", PASSWORD).build()) }
            val form = structure(NATIVE, login, password).fillForm(OWN)!!
            assertEquals(Credential.Identifier, form.fields[login.autofillId])
            assertEquals(Credential.Password, form.fields[password.autofillId])
        }
    }

    @Test fun nativeInputTypesAndHeuristics() {
        val email = node { setInputType(InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_WEB_EMAIL_ADDRESS) }
        val pass = node { setInputType(InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD) }
        val text = node { setHint("Email or username") }
        val id = node { setId(View.NO_ID, NATIVE, "id", "login_password") }
        for ((user, secret) in listOf(email to pass, text to id)) {
            val form = structure(NATIVE, user, secret).fillForm(OWN)!!
            assertEquals(Credential.Identifier, form.fields[user.autofillId])
            assertEquals(Credential.Password, form.fields[secret.autofillId])
        }
    }

    @Test fun excludesSearchPaymentInvisibleAndNonFillableFields() {
        val invalid = listOf(
            node(LOGIN) { setHint("Search users") }, node("creditCardNumber"), node("newPassword"),
            node(PASSWORD) { setHtmlInfo(newHtmlInfoBuilder("input")!!.addAttribute("autocomplete", "cc-csc").build()) },
            node(LOGIN) { setHtmlInfo(newHtmlInfoBuilder("input")!!.addAttribute("type", "search").build()) },
            node(PASSWORD) { setVisibility(View.GONE) }, node(LOGIN) { setAlpha(0f) },
            node(PASSWORD) { setEnabled(false) }, node(LOGIN) { setAutofillType(View.AUTOFILL_TYPE_NONE) },
            node("oneTimeCode"), node { setHint("Full name") },
        )
        invalid.forEach { assertNull(structure(NATIVE, it).fillForm(OWN)) }
        assertNull(structure(NATIVE, node(PASSWORD), root = node { setVisibility(View.INVISIBLE) }).fillForm(OWN))
        assertNull(structure(NATIVE, node(PASSWORD), node("search") { setFocused(true) }).fillForm(OWN))
    }

    @Test fun onlyListedPackagesCanSupplySites() {
        val site = node(PASSWORD, DOMAIN)
        for (browser in listOf(
            CHROME, "com.chrome.beta", "com.chrome.dev", "com.chrome.canary", "com.sec.android.app.sbrowser",
            "com.sec.android.app.sbrowser.beta", "org.mozilla.firefox", "org.mozilla.firefox_beta", "org.mozilla.fenix",
            "org.mozilla.focus", "com.microsoft.emmx", "com.brave.browser", "com.opera.browser", "com.opera.mini.native",
            "com.vivaldi.browser", "com.duckduckgo.mobile.android",
        )) assertEquals(ORIGIN, structure(browser, site).fillForm(OWN)!!.target)
        for (app in listOf(NATIVE, "$CHROME.fake", "com.android.Chrome")) {
            assertEquals("androidapp://$app", structure(app, site).fillForm(OWN)!!.target)
        }
    }

    @Test fun excludedSubtreeOrConflictingFocusCannotReceiveCredentials() {
        val root = node(LOGIN)
        setField(root, "mImportantForAutofill", View.IMPORTANT_FOR_AUTOFILL_NO_EXCLUDE_DESCENDANTS)
        assertNull(structure(NATIVE, node(PASSWORD), root = root).fillForm(OWN))
        val login = node(LOGIN) { setFocused(true) }
        val password = node(PASSWORD) { setFocused(true) }
        assertNull(structure(NATIVE, login, password).fillForm(OWN))
        assertNull(structure(CHROME, node(LOGIN, DOMAIN), node(PASSWORD, "other.example")).fillForm(OWN))
    }

    private fun assertBrowserLoginWith(extra: ViewNode) {
        val login = node(LOGIN, LOGIN_HOST) { setFocused(true) }
        val password = node(PASSWORD, LOGIN_HOST)
        val form = structure(CHROME, extra, login, password).fillForm(OWN)!!
        assertEquals("https://$LOGIN_HOST", form.target)
        assertEquals(mapOf(login.autofillId to Credential.Identifier, password.autofillId to Credential.Password), form.fields)
    }

    @Test fun nativeAddressBarWithoutDomainPreservesWebLogin() {
        assertBrowserLoginWith(node {
            setClassName("android.widget.EditText")
            setId(View.NO_ID, CHROME, "id", "url_bar")
            setHint("Search or type web address")
        })
    }

    @Test fun togglesAndThirdPartySearchInputsPreserveWebLogin() {
        assertBrowserLoginWith(node { setAutofillType(View.AUTOFILL_TYPE_TOGGLE) })
        assertBrowserLoginWith(node(domain = "other.org") { setAutofillType(View.AUTOFILL_TYPE_TOGGLE) })
        assertBrowserLoginWith(node("search", "other.org"))
        assertBrowserLoginWith(node(domain = "other.org") {
            setHtmlInfo(newHtmlInfoBuilder("input")!!.addAttribute("type", "search").build())
        })
    }

    @Test fun focusedNonCredentialAbortsBrowserLogin() {
        val login = node(LOGIN, LOGIN_HOST)
        val password = node(PASSWORD, LOGIN_HOST)
        val search = node("search", "other.org") { setFocused(true) }
        val toggle = node {
            setAutofillType(View.AUTOFILL_TYPE_TOGGLE)
            setFocused(true)
        }
        assertNull(structure(CHROME, login, password, search).fillForm(OWN))
        assertNull(structure(CHROME, login, password, toggle).fillForm(OWN))
    }

    @Test fun mixedOriginsCannotPairFieldsOrSuggestAccounts() {
        val login = node(LOGIN, DOMAIN) { setFocused(true) }
        for (other in listOf(node(PASSWORD, "other.org"), node(PASSWORD, DOMAIN, "http"), node(PASSWORD),
            node(PASSWORD, DOMAIN, null), node(PASSWORD, "bad.host/path"))) {
            val form = structure(CHROME, login, other).fillForm(OWN)!!
            assertNull(form.target)
            assertEquals(setOf(login.autofillId), form.fields.keys)
        }
        assertNull(structure(CHROME, node(PASSWORD, DOMAIN), root = node(domain = "other.org") {
            setAutofillType(View.AUTOFILL_TYPE_NONE)
        }).fillForm(OWN)!!.target)
        assertNull(structure(CHROME, node(PASSWORD)).fillForm(OWN)!!.target)
    }

    @Test fun normalizedInheritedOriginAndCleartextRules() {
        val root = node(domain = DOMAIN.uppercase() + ".") { setAutofillType(View.AUTOFILL_TYPE_NONE) }
        val inherited = structure(CHROME, node(LOGIN), node(PASSWORD, DOMAIN), root = root).fillForm(OWN)!!
        assertEquals(ORIGIN, inherited.target)
        val http = structure(CHROME, node(PASSWORD, DOMAIN, "http")).fillForm(OWN)!!.target!!
        assertFalse(uriMatches(DOMAIN, http))
        assertFalse(uriMatches(ORIGIN, http))
        assertTrue(uriMatches("http://$DOMAIN", http))
    }

    @Config(sdk = [O])
    @Test fun legacyDomainUsesHttps() {
        assertEquals(ORIGIN, structure(CHROME, node(PASSWORD, DOMAIN)).fillForm(OWN)!!.target)
    }

    @Test fun multiFocusContainerAndChildResolvesToDeepestChild() {
        val container = node(domain = LOGIN_HOST) {
            setClassName("android.webkit.WebView")
            setFocused(true)
        }
        val login = node(LOGIN, LOGIN_HOST) { setFocused(true) }
        val password = node(PASSWORD, LOGIN_HOST)
        setField(container, "mChildren", arrayOf(login, password))
        val form = structure(CHROME, container).fillForm(OWN)!!
        assertEquals("https://$LOGIN_HOST", form.target)
        assertEquals(mapOf(login.autofillId to Credential.Identifier, password.autofillId to Credential.Password), form.fields)
        assertFalse(form.manual)
    }

    @Test fun multiFocusSiblingStillAbortsEvenWithFocusedContainer() {
        val container = node {
            setClassName("android.widget.LinearLayout")
            setFocused(true)
        }
        val login = node(LOGIN) { setFocused(true) }
        val password = node(PASSWORD) { setFocused(true) }
        setField(container, "mChildren", arrayOf(login, password))
        assertNull(structure(NATIVE, container).fillForm(OWN))
    }

    @Test fun manualRequestBypassesImportanceAndFallsBackToFocusedTextNode() {
        val root = node { setAutofillType(View.AUTOFILL_TYPE_NONE) }
        setField(root, "mImportantForAutofill", View.IMPORTANT_FOR_AUTOFILL_NO_EXCLUDE_DESCENDANTS)
        val field = node {
            setHint("Custom portal code")
            setFocused(true)
        }
        setField(field, "mImportantForAutofill", View.IMPORTANT_FOR_AUTOFILL_NO)
        assertNull(structure(NATIVE, field, root = root).fillForm(OWN, manual = false))
        val manualForm = structure(NATIVE, field, root = root).fillForm(OWN, manual = true)!!
        assertTrue(manualForm.manual)
        assertFalse(manualForm.saveAllowed)
        assertEquals("androidapp://$NATIVE", manualForm.target)
        assertEquals(mapOf(field.autofillId to Credential.Identifier), manualForm.fields)
        assertEquals(listOf(FillMode.Identifier, FillMode.Password), manualForm.availableModes())
        assertEquals(FillMode.Identifier, manualForm.defaultMode())

        val password = node(PASSWORD)
        setField(password, "mImportantForAutofill", View.IMPORTANT_FOR_AUTOFILL_NO)
        val classified = structure(NATIVE, password, root = root).fillForm(OWN, manual = true)!!
        assertFalse(classified.manual)
        assertTrue(classified.saveAllowed)
        assertEquals(mapOf(password.autofillId to Credential.Password), classified.fields)
    }

    @Test fun manualRequestKeepsSecurityBoundaries() {
        val hidden = node { setVisibility(View.INVISIBLE); setFocused(true) }
        val disabled = node { setEnabled(false); setFocused(true) }
        val blocked = node { setFocused(true) }.also { setField(it, "mFlags", ASSIST_BLOCKED_FLAG) }
        val toggle = node { setAutofillType(View.AUTOFILL_TYPE_TOGGLE); setFocused(true) }
        for (node in listOf(hidden, disabled, blocked, toggle)) {
            assertNull(structure(NATIVE, node).fillForm(OWN, manual = true))
        }
        assertNull(structure(OWN, node { setFocused(true) }).fillForm(OWN, manual = true))
        val noOrigin = structure(CHROME, node { setFocused(true) }).fillForm(OWN, manual = true)!!
        assertTrue(noOrigin.manual)
        assertNull(noOrigin.target)
        assertFalse(noOrigin.saveAllowed)
        val conflicting = node(domain = DOMAIN) { setFocused(true) }
        val conflictForm = structure(CHROME, conflicting, root = node(domain = "other.org") {
            setAutofillType(View.AUTOFILL_TYPE_NONE)
        }).fillForm(OWN, manual = true)!!
        assertTrue(conflictForm.manual)
        assertNull(conflictForm.target)
        assertFalse(conflictForm.saveAllowed)
    }

    @Test fun schoolAndExplicitIdHeuristicsMatchWithoutFalsePositives() {
        val numericInput = InputType.TYPE_CLASS_NUMBER
        val numericPassword = InputType.TYPE_CLASS_NUMBER or InputType.TYPE_NUMBER_VARIATION_PASSWORD
        for (label in listOf(
            "student_id", "studentId", "Student Number", "student-no", "school_id",
            "id_number", "member_id", "employee_id", "account_id", "user_code", "user_number",
        )) {
            val textField = node { setHint(label) }
            assertEquals(label, Credential.Identifier, structure(NATIVE, textField).fillForm(OWN)!!.fields[textField.autofillId])
            val htmlNumber = node {
                setHtmlInfo(newHtmlInfoBuilder("input")!!.addAttribute("type", "number").addAttribute("name", label).build())
            }
            assertEquals(label, Credential.Identifier, structure(NATIVE, htmlNumber).fillForm(OWN)!!.fields[htmlNumber.autofillId])
            val androidNumber = node { setHint(label); setInputType(numericInput) }
            assertEquals(label, Credential.Identifier, structure(NATIVE, androidNumber).fillForm(OWN)!!.fields[androidNumber.autofillId])
        }
        val pinField = node { setInputType(numericPassword) }
        assertEquals(Credential.Password, structure(NATIVE, pinField).fillForm(OWN)!!.fields[pinField.autofillId])
        for (ignored in listOf(
            node { setHint("student_id_search") },
            node { setHint("filter") },
            node { setHint("grid_no"); setInputType(numericInput) },
            node { setHint("paid_number"); setInputType(numericInput) },
            node { setHint("card_number"); setInputType(numericInput) },
            node { setHint("postal_code"); setInputType(numericInput) },
            node { setHint("verification_code"); setInputType(numericInput) },
            node { setHint("quantity"); setHtmlInfo(newHtmlInfoBuilder("input")!!.addAttribute("type", "number").build()) },
            node { setHint("new_password") },
            node { setHint("confirm_password") },
        )) {
            assertNull(structure(NATIVE, ignored).fillForm(OWN))
        }
    }
}
