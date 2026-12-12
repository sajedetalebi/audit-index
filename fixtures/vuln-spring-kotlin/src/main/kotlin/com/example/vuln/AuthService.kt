package com.example.vuln

import org.springframework.stereotype.Service

@Service
class AuthService(private val tokens: TokenService) {

    fun authenticate(token: String): Long? = tokens.verify(token)

    fun issueToken(userId: Long): String = tokens.sign(userId)
}
