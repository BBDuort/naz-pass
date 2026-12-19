package com.nazpass.engine

private const val APP_SCHEME = "androidapp"
private val defaultPorts = mapOf("http" to 80, "https" to 443)
private const val MAX_PORT = 65535
private const val MAX_HOST_LENGTH = 253
private const val MAX_LABEL_LENGTH = 63
private const val IPV4_PARTS = 4
private const val MAX_OCTET = 255
private const val IPV6_PARTS = 8
private const val GROUP_WIDTH = 4
private val packagePart = Regex("[A-Za-z][A-Za-z0-9_]*")
private val dnsLabel = Regex("[A-Za-z0-9-]+")
private val numericLabel = Regex("(?:[0-9]+|0x[0-9a-f]*)")
private val prefix = Regex("^([A-Za-z]+)://")
private val authority = Regex("""(\[[0-9A-Fa-f:]+]|[A-Za-z0-9.-]+)(?::([0-9]+))?""")
private val invalidInput = Regex("""[\x00-\x20\x7f-\x9f\\"<>^`{}|]|%(?![0-9A-Fa-f]{2})""")

data class AccountUri(val scheme: String, val host: String, val port: Int? = null)

private fun ipv6Host(address: String): String? {
    fun groups(part: String) = if (part.isEmpty()) emptyList() else part.split(':')
    val halves = address.split("::")
    val left = groups(halves.first())
    val right = groups(halves.getOrElse(1) { "" })
    val missing = IPV6_PARTS - left.size - right.size
    if (halves.size > 2 || (halves.size == 1 && missing != 0) || (halves.size == 2 && missing < 1)) return null
    val parts = left + List(missing) { "0" } + right
    if (parts.any { it.isEmpty() || it.length > GROUP_WIDTH }) return null
    return parts.joinToString(":", "[", "]") { it.lowercase().padStart(GROUP_WIDTH, '0') }
}

private fun webHost(value: String): String? {
    if (value.startsWith('[')) return ipv6Host(value.removeSurrounding("[", "]"))
    val host = value.removeSuffix(".").lowercase()
    if (host.length > MAX_HOST_LENGTH) return null
    val labels = host.split('.')
    if (numericLabel.matches(labels.last())) {
        return host.takeIf {
            labels.size == IPV4_PARTS && labels.all {
                val octet = it.toIntOrNull()
                octet != null && octet in 0..MAX_OCTET && it == octet.toString()
            }
        }
    }
    return host.takeIf {
        labels.all { it.length <= MAX_LABEL_LENGTH && dnsLabel.matches(it) && !it.startsWith('-') && !it.endsWith('-') }
    }
}

fun normalizeUri(value: String): AccountUri? {
    if (invalidInput.containsMatchIn(value) || value.any { it.isWhitespace() } ||
        value.count { it == '#' } > 1 || !Charsets.UTF_8.newEncoder().canEncode(value)) return null
    val start = prefix.find(value)
    val scheme = start?.groupValues?.get(1).orEmpty().lowercase()
    val target = value.drop(start?.value?.length ?: 0)
    if (scheme == APP_SCHEME) {
        return if (target.split('.').all(packagePart::matches)) AccountUri(scheme, target) else null
    }
    if (scheme.isNotEmpty() && scheme !in defaultPorts) return null
    val match = authority.matchEntire(target.takeWhile { it !in "/?#" }) ?: return null
    val (name, digits) = match.destructured
    val host = webHost(name) ?: return null
    val port = if (digits.isEmpty()) null else digits.toIntOrNull()?.takeIf { it in 1..MAX_PORT } ?: return null
    return AccountUri(scheme, host, port.takeUnless { it == defaultPorts[scheme] })
}

fun uriMatches(saved: String, target: String): Boolean {
    val entry = normalizeUri(saved) ?: return false
    val request = normalizeUri(target) ?: return false
    if (entry.port != request.port) return false
    if (entry.scheme != request.scheme && !(entry.scheme.isEmpty() && request.scheme == "https")) return false
    if (entry.host == request.host) return true
    return entry.scheme != APP_SCHEME && '.' in entry.host && !entry.host.substringAfterLast('.').all(Char::isDigit) &&
        request.host.endsWith("." + entry.host)
}
