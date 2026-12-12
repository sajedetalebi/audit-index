package com.example.vuln

import java.util.Base64
import javax.crypto.Mac
import javax.crypto.spec.SecretKeySpec

class TokenService {

    // VULN-3: hardcoded signing secret committed to the repository
    private val secret = "super-secret-signing-key-do-not-share"

    fun sign(userId: Long): String {
        val payload = "user=$userId"
        val mac = Mac.getInstance("HmacSHA256")
        mac.init(SecretKeySpec(secret.toByteArray(), "HmacSHA256"))
        val sig = Base64.getUrlEncoder().withoutPadding()
            .encodeToString(mac.doFinal(payload.toByteArray()))
        return "$payload.$sig"
    }

    fun verify(token: String): Long? {
        val parts = token.split(".", limit = 2)
        if (parts.size != 2) return null
        val expected = sign(parts[0].substringAfter("user=").toLong()).split(".").last()
        return if (parts[1] == expected) parts[0].substringAfter("user=").toLong() else null
    }
}
