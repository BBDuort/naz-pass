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
}
