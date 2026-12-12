package com.example.vuln

import jakarta.persistence.Entity
import jakarta.persistence.Id

@Entity
data class User(
    @Id val id: Long,
    val name: String,
    val email: String,
    val role: String = "user",
    val passwordHash: String = "",
)
