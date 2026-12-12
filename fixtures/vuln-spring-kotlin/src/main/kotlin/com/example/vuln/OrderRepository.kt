package com.example.vuln

import org.springframework.data.repository.CrudRepository

interface OrderRepository : CrudRepository<Order, Long>
