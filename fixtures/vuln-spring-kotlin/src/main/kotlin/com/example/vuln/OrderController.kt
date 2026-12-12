package com.example.vuln

import org.springframework.web.bind.annotation.GetMapping
import org.springframework.web.bind.annotation.PathVariable
import org.springframework.web.bind.annotation.RestController

@RestController
class OrderController(private val orders: OrderRepository) {

    @GetMapping("/api/orders/{id}")
    fun getOrder(@PathVariable id: Long): Order {
        // VULN-1: no ownership check — any user can read any order by id
        return orders.findById(id).orElseThrow()
    }
}
