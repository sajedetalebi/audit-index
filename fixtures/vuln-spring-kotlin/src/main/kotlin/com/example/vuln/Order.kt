package com.example.vuln

import jakarta.persistence.Entity
import jakarta.persistence.Id

@Entity
data class Order(
    @Id val id: Long,
    val userId: Long,
    val item: String,
    val totalCents: Long,
)
