package com.example.vuln

import java.sql.Connection

class ReportService(private val connection: Connection) {

    fun totalSpend(userId: String): Long {
        // VULN-5: SQL built by string concatenation — SQL injection
        val sql = "SELECT SUM(total_cents) FROM orders WHERE user_id = '$userId'"
        connection.createStatement().use { stmt ->
            stmt.executeQuery(sql).use { rs ->
                return if (rs.next()) rs.getLong(1) else 0L
            }
        }
    }
}
