package com.example.vuln

import org.springframework.data.repository.CrudRepository

interface UserRepository : CrudRepository<User, Long>
